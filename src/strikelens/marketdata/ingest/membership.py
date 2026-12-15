"""Load index membership into the store (FR-013 to FR-013f, research R6)."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from strikelens.config.marketdata import MarketDataConfig
from strikelens.core.clock import Clock
from strikelens.marketdata.domain import MembershipData, RawAsset
from strikelens.marketdata.membership import (
    COUNT_LIMITS,
    MembershipBuildError,
    build_periods,
    merge_snapshot,
    next_session,
)
from strikelens.marketdata.ports import MembershipSource, TradingCalendar
from strikelens.marketdata.store.repositories import Repository


@dataclass
class MembershipReport:
    run_id: str
    result: str
    changed: dict[str, bool] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    error: str | None = None


def count_limits(config: MarketDataConfig, index_code: str) -> tuple[int, int] | None:
    """The member-count range: the configured values, else research R6."""
    default = COUNT_LIMITS.get(index_code)
    source = config.membership.get(index_code)  # type: ignore[call-overload]
    low = source.min_members if source and source.min_members else None
    high = source.max_members if source and source.max_members else None
    if low is None and high is None:
        return default
    return (low or (default[0] if default else 1), high or (default[1] if default else 10**6))


def _sid_for(
    repo: Repository,
    ticker: str,
    day: date,
    *,
    source: str,
    retrieved_at: object,
    assets: Mapping[str, RawAsset],
) -> int:
    """The security that used ``ticker`` on ``day``. A ticker of a change list that the store
    does not know gets a new security, so that a removed member keeps its identity (FR-008)."""
    sid = repo.resolve(ticker, day) or repo.resolve_latest(ticker)
    if sid is not None:
        return sid
    asset = assets.get(ticker)
    return repo.ensure_security(
        ticker,
        security_type=asset.security_type if asset else "stock",
        name=asset.name if asset else ticker,
        source=asset.source if asset else source,
        retrieved_at=asset.retrieved_at if asset else retrieved_at,  # type: ignore[arg-type]
        valid_from=day,
        external_ids={asset.source: asset.external_id} if asset else None,
        exchange=asset.exchange if asset else None,
    )


def load_change_list(
    repo: Repository,
    data: MembershipData,
    calendar: TradingCalendar,
    *,
    history_from: date,
    limits: tuple[int, int] | None,
    assets: Mapping[str, RawAsset] | None = None,
) -> bool:
    """Build the periods, then store them in one transaction. A build error stores nothing
    (FR-013d). Return True when the stored periods changed."""
    periods = build_periods(
        data.index_code,
        data.current,
        data.changes,
        calendar,
        history_from=history_from,
        limits=limits,
    )
    source = f"{data.source}@{data.version}"
    first_change = min(
        (next_session(calendar, c.effective) for c in data.changes), default=history_from
    )
    full_from = data.covers_from or min(first_change, history_from)
    with repo.store.transaction():
        rows = [
            (
                _sid_for(
                    repo,
                    p.ticker,
                    p.start,
                    source=source,
                    retrieved_at=data.retrieved_at,
                    assets=assets or {},
                ),
                p.start,
                p.end,
            )
            for p in periods
        ]
        changed = repo.replace_membership(
            data.index_code, rows, source=source, retrieved_at=data.retrieved_at
        )
        repo.set_coverage(data.index_code, max(full_from, history_from), "change_list")
    return changed


def load_snapshot(
    repo: Repository,
    data: MembershipData,
    *,
    run_id: str | None,
    known_assets: Mapping[str, RawAsset] | None = None,
) -> tuple[bool, list[str]]:
    """Merge one dated snapshot into the open periods (FR-013b). The same snapshot again
    changes nothing. An unknown ticker is left out with a warning (FR-013f).
    Return (changed, unknown tickers)."""
    assert data.snapshot_date is not None
    day = data.snapshot_date
    assets = known_assets or {}
    source = f"{data.source}@{data.version}"
    with repo.store.transaction():
        if not repo.add_snapshot(
            data.index_code,
            day,
            data.current,
            source=data.source,
            retrieved_at=data.retrieved_at,
            run_id=run_id,
        ):
            return False, []
        open_sids = repo.open_members(data.index_code)
        by_ticker = {repo.ticker_of(sid, day) or repo.ticker_of(sid): sid for sid in open_sids}

        def known(ticker: str) -> bool:
            return (
                repo.resolve(ticker, day) is not None
                or repo.resolve_latest(ticker) is not None
                or ticker in assets
            )

        merge = merge_snapshot([t for t in by_ticker if t], data.current, known)
        for ticker in merge.close:
            repo.close_member(data.index_code, by_ticker[ticker], day)
        for ticker in merge.open:
            sid = _sid_for(
                repo, ticker, day, source=source, retrieved_at=data.retrieved_at, assets=assets
            )
            repo.open_member(
                data.index_code, sid, day, source=source, retrieved_at=data.retrieved_at
            )
        for ticker in merge.unknown:
            repo.add_quality_item(
                sid=None,
                target="membership",
                target_key={"index_code": data.index_code, "snapshot_date": day.isoformat()},
                check_name="unknown_ticker",
                severity="warning",
                reason=f"snapshot ticker {ticker} is not known; it is left out",
                values={"ticker": ticker},
                run_id=run_id,
            )
        if data.index_code not in repo.coverage():
            repo.set_coverage(data.index_code, day, "snapshots")
    return not merge.changes_nothing, list(merge.unknown)


def run_membership_refresh(
    repo: Repository,
    config: MarketDataConfig,
    config_version: str,
    calendar: TradingCalendar,
    clock: Clock,
    sources: Sequence[MembershipSource],
    assets: Callable[[], Mapping[str, RawAsset]] | None = None,
) -> MembershipReport:
    """Load each configured membership source. One run record of type "membership"."""
    run_id = repo.start_run("membership", config_version)
    report = MembershipReport(run_id, "running")
    today = clock.now().date()
    history_from = today - timedelta(days=round(365.25 * config.history.daily_years))
    known = assets() if assets is not None else {}
    try:
        for source in sources:
            data = source.load()
            if data.kind == "snapshot":
                changed, unknown = load_snapshot(repo, data, run_id=run_id, known_assets=known)
                report.warnings += [f"{data.index_code}: unknown ticker {t}" for t in unknown]
            else:
                changed = load_change_list(
                    repo,
                    data,
                    calendar,
                    history_from=next_session(calendar, history_from),
                    limits=count_limits(config, data.index_code),
                    assets=known,
                )
            report.changed[data.index_code] = changed
    except MembershipBuildError as exc:
        report.result, report.error = "failed", str(exc)
        repo.finish_run(run_id, "failed", counts=_counts(report), error=str(exc))
        return report
    # Unknown snapshot tickers are warnings in the quality items; the run still succeeds.
    report.result = "succeeded"
    repo.finish_run(run_id, "succeeded", counts=_counts(report))
    return report


def _counts(report: MembershipReport) -> dict[str, int]:
    return {
        "changed": sum(report.changed.values()),
        "added": 0,
        "quarantined": 0,
        "gaps": 0,
        "fallback_used": 0,
    }
