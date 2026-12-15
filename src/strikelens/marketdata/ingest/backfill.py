"""Backfill of daily history (FR-004, FR-016, FR-023)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from strikelens.config.marketdata import MarketDataConfig
from strikelens.core.clock import Clock
from strikelens.core.timeutil import require_aware
from strikelens.marketdata.domain import (
    InvalidRequestError,
    RawAction,
    RawAsset,
    SourceUnavailable,
    TickerPeriod,
)
from strikelens.marketdata.ingest.fallback import FetchResult, fetch_daily
from strikelens.marketdata.ingest.run_checks import CheckScope, run_checks
from strikelens.marketdata.membership import resolve_universe
from strikelens.marketdata.ports import (
    AssetSource,
    CorporateActionSource,
    DailyBarSource,
    TradingCalendar,
)
from strikelens.marketdata.quality.checks import (
    Finding,
    action_review,
    bar_value_checks,
    finding,
)
from strikelens.marketdata.store.repositories import DailyBarRow, Repository, RunResult


def years_before(day: date, years: int) -> date:
    """The same calendar date ``years`` earlier. 29 February becomes 28 February."""
    try:
        return day.replace(year=day.year - years)
    except ValueError:
        return day.replace(year=day.year - years, day=28)


def last_closed_session(calendar: TradingCalendar, now: datetime) -> date:
    now = require_aware(now)
    today = now.date()
    for session in reversed(calendar.sessions(today - timedelta(days=14), today)):
        if session.close_utc <= now:
            return session.day
    raise InvalidRequestError(f"no closed session in the 14 days before {now.isoformat()}")


def plan_window(
    calendar: TradingCalendar,
    now: datetime,
    *,
    daily_years: int,
    listed_on: date | None = None,
    start: date | None = None,
) -> tuple[date, date]:
    """The first and last session of a backfill.

    The last is the last closed session. The first is the first session on or after the same
    date ``daily_years`` earlier, or after the listing date when it is later (FR-004, EC-1).
    ``start`` (the ``--from`` option) replaces the 10-year start.
    """
    last = last_closed_session(calendar, now)
    begin = start or years_before(last, daily_years)
    if listed_on is not None and listed_on > begin:
        begin = listed_on
    sessions = calendar.sessions(begin, last)
    if not sessions:
        raise InvalidRequestError(f"no session from {begin} to {last}")
    return sessions[0].day, last


# --- the backfill run (FR-016, FR-021b, FR-023, FR-024) ---------------------------------------


class ResumeConfigChangedError(InvalidRequestError):
    """``--resume`` with a configuration that is not the one of the stopped run (exit 3)."""


@dataclass
class IngestContext:
    """What an ingest job needs. Sources are ports, so tests use fakes (FR-034)."""

    repo: Repository
    config: MarketDataConfig
    config_version: str
    calendar: TradingCalendar
    clock: Clock
    primary: DailyBarSource
    fallback: DailyBarSource | None = None
    actions: CorporateActionSource | None = None
    fallback_actions: CorporateActionSource | None = None
    assets: AssetSource | None = None


@dataclass
class BackfillReport:
    run_id: str | None
    result: str
    counts: dict[str, int]
    data_date: date | None
    batches_fetched: list[int] = field(default_factory=list)
    error: str | None = None


COUNT_KEYS = ("added", "changed", "quarantined", "gaps", "fallback_used", "actions")


def default_universe(
    config: MarketDataConfig,
    repo: Repository | None = None,
    window: tuple[date, date] | None = None,
) -> list[str]:
    """FR-001: the members of the configured indexes at any time in ``window`` (so that old
    members keep their history, FR-008), then the ETFs and the watchlist."""
    members: dict[str, list[str]] = {}
    if repo is not None and window is not None:
        for index_code in config.universe.indexes:
            members[index_code] = [
                t
                for sid in repo.member_sids_between(index_code, *window)
                if (t := repo.ticker_of(sid, window[1]) or repo.ticker_of(sid)) is not None
            ]
    return resolve_universe(
        members, list(config.universe.indexes), config.universe.etfs, config.universe.watchlist
    )


def run_backfill(
    ctx: IngestContext,
    *,
    symbols: Sequence[str] | None = None,
    start: date | None = None,
    resume: bool = False,
    batch_size: int = 50,
) -> BackfillReport:
    repo = ctx.repo
    now = ctx.clock.now()
    checkpoint: dict[str, Any] | None = None
    if resume:
        last = repo.last_run("backfill")
        if last is None or last.result not in ("failed", "running") or not last.checkpoint:
            return BackfillReport(None, "nothing_to_resume", dict.fromkeys(COUNT_KEYS, 0), None)
        if last.config_version != ctx.config_version:
            raise ResumeConfigChangedError(
                "the configuration changed since the stopped run; run a new backfill instead"
            )
        checkpoint = last.checkpoint
    if checkpoint is not None:
        universe = list(checkpoint["symbols"])
        first, last_day = (
            date.fromisoformat(checkpoint["first"]),
            date.fromisoformat(checkpoint["last"]),
        )
        next_batch = int(checkpoint["next_batch"])
        batch_size = int(checkpoint["batch_size"])
    else:
        first, last_day = plan_window(
            ctx.calendar, now, daily_years=ctx.config.history.daily_years, start=start
        )
        universe = (
            [s.upper() for s in symbols]
            if symbols
            else default_universe(ctx.config, repo, (first, last_day))
        )
        next_batch = 0
    sessions = [s.day for s in ctx.calendar.sessions(first, last_day)]
    batches = [universe[i : i + batch_size] for i in range(0, len(universe), batch_size)]
    run_id = repo.start_run("backfill", ctx.config_version)
    counts = dict.fromkeys(COUNT_KEYS, 0)
    report = BackfillReport(run_id, "running", counts, last_day)
    assets = _asset_index(ctx)
    etfs = {t.upper() for t in ctx.config.universe.etfs}

    def save_checkpoint(done: int) -> None:
        repo.update_run(
            run_id,
            counts=counts,
            checkpoint={
                "symbols": universe,
                "first": first.isoformat(),
                "last": last_day.isoformat(),
                "batch_size": batch_size,
                "next_batch": done,
            },
        )

    save_checkpoint(next_batch)
    for index in range(next_batch, len(batches)):
        batch = batches[index]
        report.batches_fetched.append(index + 1)
        try:
            with repo.store.transaction():
                _load_batch(ctx, run_id, batch, first, last_day, sessions, counts, assets, etfs)
                save_checkpoint(index + 1)
        except SourceUnavailable as exc:
            save_checkpoint(index)
            repo.finish_run(run_id, "failed", counts=counts, data_date=None, error=str(exc))
            report.result, report.error, report.data_date = "failed", str(exc), None
            return report
    result: RunResult = "partial" if counts["quarantined"] or counts["gaps"] else "succeeded"
    repo.finish_run(run_id, result, counts=counts, data_date=last_day)
    report.result = result
    return report


def _asset_index(ctx: IngestContext) -> dict[str, RawAsset]:
    if ctx.assets is None:
        return {}
    return {a.ticker.upper(): a for a in ctx.assets.assets()}


def _security_for(
    ctx: IngestContext,
    ticker: str,
    first: date,
    assets: dict[str, RawAsset],
    etfs: set[str],
    source: str,
) -> int:
    asset = assets.get(ticker)
    now = ctx.clock.now()
    return ctx.repo.ensure_security(
        ticker,
        security_type="etf" if ticker in etfs else (asset.security_type if asset else "stock"),
        name=asset.name if asset else ticker,
        source=asset.source if asset else source,
        retrieved_at=asset.retrieved_at if asset else now,
        valid_from=first,
        external_ids={asset.source: asset.external_id} if asset else None,
        exchange=asset.exchange if asset else None,
    )


def fetch_actions(
    ctx: IngestContext, batch: Sequence[str], first: date, last_day: date
) -> list[RawAction]:
    for source in (ctx.actions, ctx.fallback_actions):
        if source is None:
            continue
        try:
            return list(source.actions(batch, first, last_day))
        except SourceUnavailable:
            continue
    if ctx.actions is None and ctx.fallback_actions is None:
        return []
    raise SourceUnavailable("actions", "no corporate action source answered")


def _load_batch(
    ctx: IngestContext,
    run_id: str,
    batch: Sequence[str],
    first: date,
    last_day: date,
    sessions: Sequence[date],
    counts: dict[str, int],
    assets: dict[str, RawAsset],
    etfs: set[str],
) -> None:
    repo = ctx.repo
    fetched = fetch_daily(ctx.primary, ctx.fallback, batch, sessions)
    if fetched.failed:
        # A backfill stops, so that --resume fetches the batch again (FR-016).
        raise SourceUnavailable(ctx.primary.name, f"no data for {', '.join(fetched.failed)}")
    actions = fetch_actions(ctx, batch, first, last_day)
    counts["fallback_used"] += fetched.fallback_used
    sids = {t: _security_for(ctx, t, first, assets, etfs, ctx.primary.name) for t in batch}
    vendor_reasons, new_split_ids = write_fetched(
        ctx, run_id, sids, fetched, actions, sessions, counts
    )
    run_checks(
        repo,
        ctx.config,
        CheckScope(
            run_id=run_id,
            sids=sids,
            sessions=sessions,
            vendor_reasons=vendor_reasons,
            new_split_ids=new_split_ids,
        ),
        counts,
        fallback=ctx.fallback,
        fallback_actions=ctx.fallback_actions,
    )


def write_fetched(
    ctx: IngestContext,
    run_id: str,
    sids: Mapping[str, int],
    fetched: FetchResult,
    actions: Sequence[RawAction],
    sessions: Sequence[date],
    counts: dict[str, int],
) -> tuple[dict[tuple[str, date], str], list[int]]:
    """Write fetched bars and actions with the bar checks. A bar that a vendor corrects to
    good values closes its open quarantine items ("a later run fixes it", TC-085).
    Return the vendor reasons for gaps and the IDs of new splits."""
    repo = ctx.repo
    session_set = set(sessions)

    rows: list[DailyBarRow] = []
    row_findings: list[list[Finding]] = []
    for bar in fetched.bars:
        sid = sids.get(bar.ticker.upper())
        if sid is None or bar.session_date is None:
            continue
        findings = bar_value_checks(bar.open, bar.high, bar.low, bar.close, bar.volume)
        if bar.session_date not in session_set:
            findings.append(
                finding(
                    "closed_day_bar", "quarantine", {"session_date": bar.session_date.isoformat()}
                )
            )
        rows.append(
            DailyBarRow(
                sid,
                bar.session_date,
                (bar.open, bar.high, bar.low, bar.close),
                bar.volume,
                bar.source,
                bar.retrieved_at,
                "quarantined" if findings else "clean",
                "; ".join(f.reason for f in findings) or None,
            )
        )
        row_findings.append(findings)
    outcomes = repo.write_daily_bars(rows, run_id)
    for row, findings, outcome in zip(rows, row_findings, outcomes, strict=True):
        for f in findings:
            repo.add_quality_item(
                sid=row.sid,
                target="daily_bar",
                target_key={"session_date": row.session_date.isoformat()},
                check_name=f.check_name,
                severity=f.severity,
                reason=f.reason,
                values=f.values,
                run_id=run_id,
            )
        if findings:
            counts["quarantined"] += 1
        elif outcome in ("added", "changed"):
            counts[outcome] += 1
            if outcome == "changed":
                _close_bar_items(repo, row.sid, row.session_date)

    vendor_reasons: dict[tuple[str, date], str] = {}
    for sf in fetched.findings:
        if sf.check_name == "halted":  # a vendor reason for a missing session (EC-2)
            day_text = sf.values.get("session_date")
            if day_text:
                vendor_reasons[(sf.ticker.upper(), date.fromisoformat(day_text))] = sf.reason
            continue
        repo.add_quality_item(
            sid=sids.get(sf.ticker.upper()),
            target="daily_bar",
            target_key=dict(sf.values),
            check_name=sf.check_name,
            severity="quarantine",
            reason=sf.reason,
            values=dict(sf.values) | {"source": sf.source},
            run_id=run_id,
        )

    new_split_ids: list[int] = []
    for action in actions:
        sid = sids.get(action.ticker.upper())
        if sid is not None:
            action_id = _store_action(ctx, run_id, sid, action, counts)
            if action_id is not None and action.action_type in ("split", "reverse_split"):
                new_split_ids.append(action_id)

    return vendor_reasons, new_split_ids


def _close_bar_items(repo: Repository, sid: int, day: date) -> None:
    for item in repo.open_items(sid):
        if (
            item["target"] == "daily_bar"
            and item["target_key"].get("session_date") == day.isoformat()
        ):
            repo.decide_item(int(item["item_id"]), "closed", decided_by=None, note=None)


def _store_action(
    ctx: IngestContext, run_id: str, sid: int, action: RawAction, counts: dict[str, int]
) -> int | None:
    """Store one action. Return its ID when it is new."""
    repo = ctx.repo
    needs_review, findings = action_review(
        action.action_type, action.split_from, action.split_to, action.cash_amount
    )
    related_sid = repo.resolve_latest(action.related_ticker) if action.related_ticker else None
    action_id, created = repo.upsert_action(
        sid,
        action_type=action.action_type,
        ex_date=action.ex_date,
        source=action.source,
        retrieved_at=action.retrieved_at,
        known_at=action.retrieved_at,
        split_from=action.split_from,
        split_to=action.split_to,
        cash_amount=action.cash_amount,
        announced_on=action.announced_on,
        related_sid=related_sid,
        needs_review=needs_review,
        run_id=run_id,
    )
    if created:
        counts["actions"] += 1
    for f in findings:
        repo.add_quality_item(
            sid=sid,
            target="corporate_action",
            target_key={"action_id": action_id, "ex_date": action.ex_date.isoformat()},
            check_name=f.check_name,
            severity=f.severity,
            reason=f.reason,
            values=f.values,
            run_id=run_id,
        )
    if action.action_type == "ticker_change" and action.related_ticker:
        new_ticker = action.related_ticker.upper()
        if repo.ticker_of(sid) != new_ticker:
            repo.close_ticker_period(sid, action.ex_date)
            repo.add_ticker_period(
                TickerPeriod(new_ticker, sid, action.ex_date, None),
                source=action.source,
                retrieved_at=action.retrieved_at,
            )
    elif action.action_type in ("delisting", "merger"):
        repo.update_security(sid, delisted_on=action.ex_date)
        if action.action_type == "delisting":
            repo.close_ticker_period(sid, action.ex_date + timedelta(days=1))
    return action_id if created else None
