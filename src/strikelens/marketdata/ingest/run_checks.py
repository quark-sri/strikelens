"""Run the quality checks on stored data at the end of a run (FR-024 to FR-026, FR-025d).

The backfill, the refresh and ``strikelens data check`` use this module. The check functions
are in ``quality/checks.py``; this module reads the store, asks the fallback source when a rule
needs it, and writes the quality items.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from strikelens.config.marketdata import MarketDataConfig
from strikelens.marketdata.domain import RawAction, SourceUnavailable
from strikelens.marketdata.ports import CorporateActionSource, DailyBarSource
from strikelens.marketdata.quality.checks import (
    CONFIRMED_NOTE,
    DayAction,
    Finding,
    confirm_large_move,
    dividend_cross_check,
    expected_sessions,
    gap_check,
    history_status,
    large_move,
    large_move_base,
    split_cross_check,
    stale_price,
)
from strikelens.marketdata.store.repositories import Repository

READABLE = ("clean", "confirmed_large_move", "accepted_by_owner")


@dataclass
class CheckScope:
    """What one run checks."""

    run_id: str
    sids: Mapping[str, int]  # ticker -> sid
    sessions: Sequence[date]  # the sessions of the run window
    vendor_reasons: Mapping[tuple[str, date], str] = field(default_factory=dict)
    large_moves: bool = True  # False for ``data check``: it does not call a vendor
    new_split_ids: Sequence[int] = ()


def _add(repo: Repository, sid: int | None, f: Finding, run_id: str, extra: dict[str, Any]) -> bool:
    item = repo.add_quality_item(
        sid=sid,
        target=f.target,
        target_key=f.target_key,
        check_name=f.check_name,
        severity=f.severity,
        reason=f.reason,
        values=f.values | extra,
        run_id=run_id,
    )
    return item is not None


def run_checks(
    repo: Repository,
    config: MarketDataConfig,
    scope: CheckScope,
    counts: dict[str, int],
    *,
    fallback: DailyBarSource | None = None,
    fallback_actions: CorporateActionSource | None = None,
) -> None:
    if not scope.sessions:
        return
    first, last = scope.sessions[0], scope.sessions[-1]
    for ticker, sid in scope.sids.items():
        security = repo.get_security(sid)
        if security is None:
            continue
        # Gaps (FR-025, EC-1, EC-2) and the history status (Q34).
        bar_days = repo.bar_days(sid, first, last)
        reasons = {d: r for (t, d), r in scope.vendor_reasons.items() if t == ticker}
        gaps = gap_check(
            scope.sessions,
            bar_days,
            listed_on=security.listed_on,
            delisted_on=security.delisted_on,
            vendor_reasons=reasons,
        )
        counts["gaps"] += sum(_add(repo, sid, g, scope.run_id, {"ticker": ticker}) for g in gaps)
        have = {d.isoformat() for d in bar_days}
        for item in repo.open_items(sid):
            if item["check_name"] == "gap" and item["target_key"].get("session_date") in have:
                repo.decide_item(int(item["item_id"]), "closed", decided_by=None, note=None)
        expected = expected_sessions(scope.sessions, security.listed_on, security.delisted_on)
        repo.update_security(sid, history_status=history_status(expected, bar_days))

        history = repo.store.query(
            "SELECT session_date, close, volume, quality_status, run_id FROM daily_bar "
            "WHERE sid = ? AND session_date <= ? ORDER BY session_date",
            [sid, last],
        )
        # Stale price (R11): readable bars only.
        series = [(d, Decimal(c), int(v)) for d, c, v, s, _ in history if s in READABLE]
        for f in stale_price(series, limit=config.quality.stale_price_sessions):
            _add(repo, sid, f, scope.run_id, {"ticker": ticker})
        if scope.large_moves:
            _large_moves(repo, config, scope, ticker, sid, history, counts, fallback)
        _cross_check_actions(repo, config, scope, ticker, sid, first, last, fallback_actions)


def _day_actions(repo: Repository, sid: int, day: date) -> list[DayAction]:
    return [
        DayAction(kind, s_from, s_to, Decimal(cash) if cash is not None else None)
        for kind, s_from, s_to, cash in repo.store.query(
            "SELECT action_type, split_from, split_to, cash_amount FROM corporate_action "
            "WHERE sid = ? AND ex_date = ?",
            [sid, day],
        )
    ]


def _fallback_closes(
    fallback: DailyBarSource | None, ticker: str, previous_day: date, day: date
) -> tuple[Decimal, Decimal] | None:
    if fallback is None:
        return None
    try:
        bars = {b.session_date: b.close for b in fallback.daily_bars([ticker], previous_day, day)}
    except SourceUnavailable:
        return None  # an unavailable source is not agreement (FR-025c)
    if day not in bars or previous_day not in bars:
        return None
    return bars[day], bars[previous_day]


def _large_moves(
    repo: Repository,
    config: MarketDataConfig,
    scope: CheckScope,
    ticker: str,
    sid: int,
    history: Sequence[tuple[Any, ...]],
    counts: dict[str, int],
    fallback: DailyBarSource | None,
) -> None:
    """Large one-day moves (FR-025a to FR-025c). The base is the last readable close,
    adjusted for the actions of the day (Q15)."""
    last_readable: tuple[date, Decimal] | None = None
    for day, close_value, _volume, status, run_id in history:
        close = Decimal(close_value)
        if status not in ("clean",) or run_id != scope.run_id:
            if status in READABLE:
                last_readable = (day, close)
            continue
        base = large_move_base(
            last_readable[1] if last_readable else None, _day_actions(repo, sid, day)
        )
        flagged = large_move(base, close, limit_pct=config.quality.large_move_pct)
        if not flagged or last_readable is None:
            last_readable = (day, close)
            continue
        previous_day, previous_close = last_readable
        result, found = confirm_large_move(
            close,
            previous_close,
            _fallback_closes(fallback, ticker, previous_day, day),
            tolerance_pct=config.quality.large_move_confirm_tolerance_pct,
        )
        if result == "confirmed_large_move":
            repo.set_bar_status(sid, day, "confirmed_large_move", CONFIRMED_NOTE)
            last_readable = (day, close)
            continue
        repo.set_bar_status(sid, day, "quarantined", found[0].reason)
        for f in found:
            key = {"session_date": day.isoformat()}
            _add(
                repo,
                sid,
                Finding(f.check_name, f.severity, f.reason, f.values, f.target, key),
                scope.run_id,
                {"ticker": ticker},
            )
        counts["quarantined"] += 1
        counts["added"] = max(0, counts["added"] - 1)


def _cross_check_actions(
    repo: Repository,
    config: MarketDataConfig,
    scope: CheckScope,
    ticker: str,
    sid: int,
    first: date,
    last: date,
    fallback_actions: CorporateActionSource | None,
) -> None:
    """Split ratios for each new split (FR-025d); dividends for the sample symbols (R2)."""
    if fallback_actions is None:
        return
    splits = repo.store.query(
        "SELECT action_id, ex_date, split_from, split_to FROM corporate_action "
        "WHERE sid = ? AND action_type IN ('split', 'reverse_split') AND split_from IS NOT NULL",
        [sid],
    )
    new_splits = [r for r in splits if int(r[0]) in set(scope.new_split_ids)]
    in_sample = ticker in {s.upper() for s in config.quality.cross_check.sample}
    if not new_splits and not in_sample:
        return
    try:
        theirs: list[RawAction] | None = list(
            fallback_actions.actions([ticker], first - timedelta(days=7), last)
        )
    except SourceUnavailable:
        theirs = None
    for action_id, ex, s_from, s_to in new_splits:
        factor: Decimal | None = None
        for a in theirs or []:
            if a.ex_date == ex and a.split_from and a.split_to:
                factor = Decimal(a.split_to) / Decimal(a.split_from)
        key = {"action_id": int(action_id), "ex_date": ex.isoformat()}
        for f in split_cross_check(int(s_from), int(s_to), factor):
            _add(
                repo,
                sid,
                Finding(f.check_name, f.severity, f.reason, f.values, f.target, key),
                scope.run_id,
                {"ticker": ticker},
            )
    if not in_sample or theirs is None:
        return
    fallback_cash = {a.ex_date: a.cash_amount for a in theirs if a.cash_amount is not None}
    for action_id, ex, cash in repo.store.query(
        "SELECT action_id, ex_date, cash_amount FROM corporate_action WHERE sid = ? "
        "AND action_type IN ('cash_dividend', 'special_dividend') AND cash_amount IS NOT NULL "
        "AND ex_date BETWEEN ? AND ?",
        [sid, first, last],
    ):
        key = {"action_id": int(action_id), "ex_date": ex.isoformat()}
        tolerance = config.quality.cross_check.tolerance_pct
        for f in dividend_cross_check(
            Decimal(cash), fallback_cash.get(ex), tolerance_pct=tolerance
        ):
            _add(
                repo,
                sid,
                Finding(f.check_name, f.severity, f.reason, f.values, f.target, key),
                scope.run_id,
                {"ticker": ticker},
            )
