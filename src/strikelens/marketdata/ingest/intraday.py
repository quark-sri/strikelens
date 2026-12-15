"""Intraday bars for the watchlist (FR-009, FR-009a, FR-019, FR-020): the rules and the refresh."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from strikelens.core.timeutil import require_aware, to_eastern
from strikelens.marketdata.domain import RawBar, SourceUnavailable
from strikelens.marketdata.ports import IntradayBarSource, TradingCalendar
from strikelens.marketdata.quality.checks import Finding, bar_value_checks
from strikelens.marketdata.store.repositories import IntradayBarRow, Repository

FIVE = timedelta(minutes=5)
HOUR = timedelta(hours=1)
LENGTH = {"5m": FIVE, "1h": HOUR}
READABLE = ("clean", "confirmed_large_move", "accepted_by_owner")


# --- pure rules ---------------------------------------------------------------------------------


def in_session(start: datetime, open_utc: datetime, close_utc: datetime, length: timedelta) -> bool:
    """FR-009, US7-AS2: the bar starts at or after the open and ends at or before the close of
    its own day. An early close uses its real close time."""
    return open_utc <= start and start + length <= close_utc


def is_complete(start: datetime, length: timedelta, now: datetime) -> bool:
    """FR-019: a bar whose interval has not ended is not stored."""
    return start + length <= now


def intraday_start(calendar: TradingCalendar, now: datetime, days: int) -> date:
    """The first session on or after ``days`` calendar days before today (ET) (TC-134)."""
    first = to_eastern(require_aware(now)).date() - timedelta(days=days)
    sessions = calendar.sessions(first, first + timedelta(days=14))
    return sessions[0].day if sessions else first


@dataclass(frozen=True)
class FiveMinute:
    """One stored 5-minute bar with its quality status."""

    start: datetime
    open: object
    high: object
    low: object
    close: object
    volume: int
    quality_status: str = "clean"


@dataclass(frozen=True)
class HourBar:
    start: datetime
    open: object
    high: object
    low: object
    close: object
    volume: int


def build_hour_bars(
    bars: Mapping[datetime, FiveMinute], open_utc: datetime, close_utc: datetime
) -> list[HourBar]:
    """FR-009a: hours counted from the session open; the last hour ends at the close. An hour
    with a missing or unreadable 5-minute bar gives no hour bar."""
    out: list[HourBar] = []
    start = open_utc
    while start < close_utc:
        end = min(start + HOUR, close_utc)
        slots = []
        t = start
        while t < end:
            slots.append(bars.get(t))
            t += FIVE
        if all(b is not None and b.quality_status in READABLE for b in slots):
            parts = [b for b in slots if b is not None]
            out.append(
                HourBar(
                    start=start,
                    open=parts[0].open,
                    high=max(b.high for b in parts),  # type: ignore[type-var]
                    low=min(b.low for b in parts),  # type: ignore[type-var]
                    close=parts[-1].close,
                    volume=sum(b.volume for b in parts),
                )
            )
        start = end
    return out


# --- the refresh --------------------------------------------------------------------------------


@dataclass
class IntradayReport:
    run_id: str
    result: str
    counts: dict[str, int]
    error: str | None = None
    tickers: list[str] = field(default_factory=list)


def _sessions_back(calendar: TradingCalendar, last: date, count: int) -> list[date]:
    back = calendar.sessions(last - timedelta(days=max(14, count * 3)), last)
    return [s.day for s in back[-count:]] if count > 0 else []


def run_intraday_refresh(
    repo: Repository,
    source: IntradayBarSource,
    calendar: TradingCalendar,
    now: datetime,
    *,
    watchlist: Sequence[str],
    intraday_days: int,
    recheck_sessions: int,
    config_version: str,
) -> IntradayReport:
    """Fetch 5-minute bars of the watchlist symbols only, check and store them, then build the
    1-hour bars of the sessions that were fetched (FR-009, FR-009a)."""
    run_id = repo.start_run("intraday_refresh", config_version)
    counts = dict.fromkeys(("added", "changed", "quarantined", "gaps", "fallback_used"), 0)
    report = IntradayReport(run_id, "running", counts, tickers=[t.upper() for t in watchlist])
    today = to_eastern(now).date()
    try:
        with repo.store.transaction():
            for ticker in report.tickers:
                _refresh_one(
                    repo,
                    source,
                    calendar,
                    now,
                    ticker,
                    today=today,
                    intraday_days=intraday_days,
                    recheck_sessions=recheck_sessions,
                    run_id=run_id,
                    counts=counts,
                )
    except SourceUnavailable as exc:
        failed = dict.fromkeys(counts, 0)
        repo.finish_run(run_id, "failed", counts=failed, error=str(exc))
        report.result, report.counts, report.error = "failed", failed, str(exc)
        return report
    if counts["quarantined"]:
        result = "partial"
    elif counts["added"] or counts["changed"]:
        result = "succeeded"
    else:
        result = "no_new_data"
    repo.finish_run(run_id, result, counts=counts, data_date=today)  # type: ignore[arg-type]
    report.result = result
    return report


def _refresh_one(
    repo: Repository,
    source: IntradayBarSource,
    calendar: TradingCalendar,
    now: datetime,
    ticker: str,
    *,
    today: date,
    intraday_days: int,
    recheck_sessions: int,
    run_id: str,
    counts: dict[str, int],
) -> None:
    sid = repo.resolve(ticker, today) or repo.resolve_latest(ticker)
    if sid is None:
        sid = repo.ensure_security(
            ticker,
            security_type="stock",
            name=ticker,
            source=source.name,
            retrieved_at=now,
            valid_from=today,
        )
    last = repo.last_intraday_day(sid, "5m")
    if last is None:
        first = intraday_start(calendar, now, intraday_days)
    else:
        recheck = _sessions_back(calendar, last, recheck_sessions)
        first = recheck[0] if recheck else last + timedelta(days=1)
    sessions = list(calendar.sessions(first, today))
    if not sessions:
        return
    windows = {s.day: (s.open_utc, s.close_utc) for s in sessions}
    raw = list(source.intraday_bars([ticker], sessions[0].open_utc, now, "5m"))
    rows: list[IntradayBarRow] = []
    findings_of: list[list[Finding]] = []
    for bar in raw:
        if bar.start_utc is None or bar.ticker.upper() != ticker:
            continue
        day = to_eastern(bar.start_utc).date()
        window = windows.get(day)
        if window is None or not in_session(bar.start_utc, *window, FIVE):
            continue
        if not is_complete(bar.start_utc, FIVE, now):
            continue
        found = bar_value_checks(bar.open, bar.high, bar.low, bar.close, bar.volume)
        rows.append(_row(sid, "5m", bar, "quarantined" if found else "clean", found))
        findings_of.append(list(found))
    outcomes = repo.write_intraday_bars(rows, run_id)
    for row, found, outcome in zip(rows, findings_of, outcomes, strict=True):
        for f in found:
            repo.add_quality_item(
                sid=sid,
                target="intraday_bar",
                target_key={"interval": "5m", "start_utc": row.start_utc.isoformat()},
                check_name=f.check_name,
                severity=f.severity,
                reason=f.reason,
                values=f.values,
                run_id=run_id,
            )
        if found:
            counts["quarantined"] += 1
        elif outcome in ("added", "changed"):
            counts[outcome] += 1
    for s in sessions:
        _write_hours(repo, sid, s.open_utc, s.close_utc, now, source.name, run_id)


def _row(
    sid: int, interval: str, bar: RawBar, status: str, found: Sequence[Finding]
) -> IntradayBarRow:
    assert bar.start_utc is not None
    return IntradayBarRow(
        sid,
        interval,
        bar.start_utc,
        (bar.open, bar.high, bar.low, bar.close),
        bar.volume,
        bar.source,
        bar.retrieved_at,
        status,
        "; ".join(f.reason for f in found) or None,
    )


def _write_hours(
    repo: Repository,
    sid: int,
    open_utc: datetime,
    close_utc: datetime,
    now: datetime,
    source: str,
    run_id: str,
) -> None:
    fives = {
        r[0]: FiveMinute(r[0], r[1], r[2], r[3], r[4], int(r[5]), str(r[6]))
        for r in repo.intraday_rows(sid, "5m", open_utc, close_utc)
    }
    hours = [
        IntradayBarRow(
            sid,
            "1h",
            h.start,
            (h.open, h.high, h.low, h.close),  # type: ignore[arg-type]
            h.volume,
            source,
            now,
        )
        for h in build_hour_bars(fives, open_utc, close_utc)
    ]
    repo.write_intraday_bars(hours, run_id)
