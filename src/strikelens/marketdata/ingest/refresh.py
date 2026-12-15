"""Daily refresh (FR-017 to FR-021d, FR-023, FR-024): only new sessions and new actions."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from strikelens.config.marketdata import MarketDataConfig
from strikelens.core.timeutil import require_aware, to_eastern
from strikelens.marketdata.domain import SourceUnavailable
from strikelens.marketdata.ingest.backfill import (
    COUNT_KEYS,
    IngestContext,
    default_universe,
    fetch_actions,
    write_fetched,
)
from strikelens.marketdata.ingest.fallback import FetchResult, fetch_daily
from strikelens.marketdata.ingest.run_checks import CheckScope, run_checks
from strikelens.marketdata.ports import TradingCalendar
from strikelens.marketdata.quality.checks import close_cross_check
from strikelens.marketdata.store.repositories import Repository, RunResult


@dataclass(frozen=True)
class RefreshPlan:
    new_sessions: tuple[date, ...]
    recheck_sessions: tuple[date, ...]
    closed_day: bool  # today (ET) is not a session

    @property
    def empty_result(self) -> str | None:
        """The result when nothing is new: ``market_closed`` or ``no_new_data``."""
        if self.new_sessions:
            return None
        return "market_closed" if self.closed_day else "no_new_data"

    @property
    def sessions(self) -> tuple[date, ...]:
        return tuple(sorted({*self.recheck_sessions, *self.new_sessions}))


def plan_refresh(
    calendar: TradingCalendar,
    now: datetime,
    *,
    last_stored: date,
    recheck_sessions: int,
    min_delay_minutes: int,
) -> RefreshPlan:
    """New sessions: after ``last_stored``, each with close + delay at or before ``now``
    (FR-019a). Recheck sessions: ``recheck_sessions`` sessions counted back from
    ``last_stored``, inclusive (FR-020a, Q36). On a closed day there is no recheck (FR-017a)."""
    now = require_aware(now)
    delay = timedelta(minutes=min_delay_minutes)
    today = to_eastern(now).date()
    new = tuple(
        s.day
        for s in calendar.sessions(last_stored + timedelta(days=1), today)
        if s.close_utc + delay <= now
    )
    closed_day = not calendar.is_session(today)
    if closed_day and not new:
        return RefreshPlan((), (), True)
    back = calendar.sessions(
        last_stored - timedelta(days=max(14, recheck_sessions * 3)), last_stored
    )
    recheck = tuple(s.day for s in back[-recheck_sessions:]) if recheck_sessions > 0 else ()
    return RefreshPlan(new, recheck, closed_day)


def refresh_result(
    *, planned: int, closed_day: bool, changed: int, quarantined: int, gaps: int, error: bool
) -> str:
    """The run result from the counts (FR-023, TC-159)."""
    if error:
        return "failed"
    if planned == 0 and changed == 0 and quarantined == 0 and gaps == 0:
        return "market_closed" if closed_day else "no_new_data"
    if quarantined or gaps:
        return "partial"
    return "succeeded"


__all__ = ["RefreshPlan", "plan_refresh", "refresh_result"]


# --- the refresh run ------------------------------------------------------------------------------


@dataclass
class RefreshReport:
    run_id: str
    result: str
    counts: dict[str, int]
    data_date: date | None
    plan: RefreshPlan | None = None
    error: str | None = None


def tracked_tickers(
    repo: Repository, config: MarketDataConfig, on: date, recent_from: date
) -> dict[str, int]:
    """The tickers that the refresh follows on ``on`` (FR-001): the universe of that day, and
    each listed security with a bar since ``recent_from``. An old index member with no recent
    bar is not asked for again each day."""
    out: dict[str, int] = {}
    recent = {
        int(r[0])
        for r in repo.store.query(
            "SELECT DISTINCT sid FROM daily_bar WHERE session_date >= ?", [recent_from]
        )
    }
    for sid in sorted(recent):
        security = repo.get_security(sid)
        if security is None or (security.delisted_on is not None and security.delisted_on < on):
            continue
        ticker = repo.ticker_of(sid, on) or repo.ticker_of(sid)
        if ticker is not None:
            out[ticker] = sid
    for ticker in default_universe(config, repo, (on, on)):
        found = repo.resolve(ticker, on) or repo.resolve_latest(ticker)
        if found is not None:
            out.setdefault(ticker, found)
    return out


def run_refresh(ctx: IngestContext, *, batch_size: int = 200) -> RefreshReport:
    repo = ctx.repo
    config = ctx.config
    now = ctx.clock.now()
    run_id = repo.start_run("refresh", ctx.config_version)
    counts = dict.fromkeys(COUNT_KEYS, 0)
    row = repo.store.one("SELECT max(session_date) FROM daily_bar")
    last_stored = row[0] if row and row[0] is not None else None
    if last_stored is None:
        repo.finish_run(run_id, "failed", counts=counts, error="the store is empty; run a backfill")
        return RefreshReport(run_id, "failed", counts, None, error="the store is empty")
    delay = config.sources.alpaca.min_delay_minutes if config.sources.alpaca else 15
    plan = plan_refresh(
        ctx.calendar,
        now,
        last_stored=last_stored,
        recheck_sessions=config.refresh.recheck_sessions,
        min_delay_minutes=delay,
    )
    report = RefreshReport(run_id, "running", counts, None, plan)
    if not plan.sessions:  # a closed day: no vendor request (FR-017a)
        result = refresh_result(
            planned=0, closed_day=plan.closed_day, changed=0, quarantined=0, gaps=0, error=False
        )
        repo.finish_run(run_id, _as_run_result(result), counts=counts, data_date=last_stored)
        report.result, report.data_date = result, last_stored
        return report
    sessions = list(plan.sessions)
    data_date = plan.new_sessions[-1] if plan.new_sessions else last_stored
    tickers = tracked_tickers(repo, config, sessions[-1], last_stored - timedelta(days=14))
    names = list(tickers)
    try:
        with repo.store.transaction():
            for i in range(0, len(names), batch_size):
                batch = names[i : i + batch_size]
                sids = {t: tickers[t] for t in batch}
                fetched = fetch_daily(ctx.primary, ctx.fallback, batch, sessions)
                counts["fallback_used"] += fetched.fallback_used
                actions = fetch_actions(ctx, batch, sessions[0], data_date)
                vendor_reasons, new_splits = write_fetched(
                    ctx, run_id, sids, fetched, actions, sessions, counts
                )
                run_checks(
                    repo,
                    config,
                    CheckScope(run_id, sids, sessions, vendor_reasons, new_split_ids=new_splits),
                    counts,
                    fallback=ctx.fallback,
                    fallback_actions=ctx.fallback_actions,
                )
                _cross_check_closes(ctx, run_id, sids, fetched, plan.new_sessions)
    except SourceUnavailable as exc:
        failed = dict.fromkeys(COUNT_KEYS, 0)
        repo.finish_run(run_id, "failed", counts=failed, error=str(exc))
        report.result, report.counts, report.error = "failed", failed, str(exc)
        return report
    result = refresh_result(
        planned=len(plan.new_sessions),
        closed_day=plan.closed_day,
        changed=counts["changed"],
        quarantined=counts["quarantined"],
        gaps=counts["gaps"],
        error=False,
    )
    repo.finish_run(run_id, _as_run_result(result), counts=counts, data_date=data_date)
    report.result, report.data_date = result, data_date
    return report


def _as_run_result(result: str) -> RunResult:
    assert result in ("succeeded", "partial", "failed", "no_new_data", "market_closed")
    return result  # type: ignore[return-value]


def _cross_check_closes(
    ctx: IngestContext,
    run_id: str,
    sids: Mapping[str, int],
    fetched: FetchResult,
    new_sessions: Sequence[date],
) -> None:
    """Compare the new primary closes of the sample symbols with the fallback (FR-021c)."""
    if ctx.fallback is None or not new_sessions:
        return
    sample = {s.upper() for s in ctx.config.quality.cross_check.sample} & set(sids)
    if not sample:
        return
    primary = {
        (b.ticker, b.session_date): b.close
        for b in fetched.bars
        if b.ticker in sample and b.source == ctx.primary.name and b.session_date in new_sessions
    }
    if not primary:
        return
    try:
        theirs = {
            (b.ticker, b.session_date): b.close
            for b in ctx.fallback.daily_bars(sorted(sample), min(new_sessions), max(new_sessions))
        }
    except SourceUnavailable:
        return  # the cross-check is a sample; a failure does not fail the refresh
    tolerance = ctx.config.quality.cross_check.tolerance_pct
    for (ticker, day), close in primary.items():
        for f in close_cross_check(close, theirs.get((ticker, day)), tolerance_pct=tolerance):
            assert day is not None
            ctx.repo.add_quality_item(
                sid=sids[ticker],
                target="daily_bar",
                target_key={"session_date": day.isoformat()},
                check_name=f.check_name,
                severity=f.severity,
                reason=f.reason,
                values=f.values | {"ticker": ticker},
                run_id=run_id,
            )
