"""Quality checks (FR-024 to FR-026, research R11). One function for each check name.

Each check returns findings. A finding has the check name, the severity, the reason text of
research R11, and the values that failed. The limits come from configuration.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Literal

Severity = Literal["quarantine", "gap", "warning"]

# One list of reason texts (research R11, Q26).
REASONS: dict[str, str] = {
    "gap": "missing session",
    "stale_price": "stale price",
    "non_positive_price": "non-positive price",
    "invalid_ohlc": "invalid OHLC values",
    "negative_volume": "negative volume",
    "closed_day_bar": "bar on a closed day",
    "missing_timezone": "time stamp has no time zone",
    "too_many_decimals": "price has more than 4 decimals",
    "large_move": "unexplained large move",
    "split_mismatch": "split ratio mismatch",
    "split_unconfirmed": "split not confirmed by fallback source",
    "action_review": "corporate action needs review",
    "cross_check": "sources differ",
}


@dataclass(frozen=True)
class Finding:
    check_name: str
    severity: Severity
    reason: str
    values: dict[str, Any] = field(default_factory=dict)
    target: str = "daily_bar"
    target_key: dict[str, Any] = field(default_factory=dict)


def finding(
    check_name: str,
    severity: Severity,
    values: dict[str, Any] | None = None,
    *,
    reason: str | None = None,
    target: str = "daily_bar",
    target_key: dict[str, Any] | None = None,
) -> Finding:
    return Finding(
        check_name,
        severity,
        reason or REASONS[check_name],
        dict(values or {}),
        target,
        dict(target_key or {}),
    )


# --- corporate actions ----------------------------------------------------------------------


def action_review(
    action_type: str,
    split_from: int | None,
    split_to: int | None,
    cash_amount: Decimal | None,
) -> tuple[bool, list[Finding]]:
    """An action with no adjustment factor needs review (spec edge case, FR-007, EC-5)."""
    if action_type in ("split", "reverse_split", "spin_off"):
        has_factor = bool(split_from and split_to)
    elif action_type in ("cash_dividend", "special_dividend"):
        has_factor = cash_amount is not None and cash_amount > 0
    else:
        return False, []  # ticker changes, mergers and delistings do not change prices
    if has_factor:
        return False, []
    values = {"action_type": action_type, "split_from": split_from, "split_to": split_to}
    return True, [finding("action_review", "warning", values, target="corporate_action")]


# --- bar values (FR-024, FR-006a) -------------------------------------------------------------


def _prices(open_: Decimal, high: Decimal, low: Decimal, close: Decimal) -> dict[str, Decimal]:
    return {"open": open_, "high": high, "low": low, "close": close}


def bar_value_checks(
    open_: Decimal, high: Decimal, low: Decimal, close: Decimal, volume: int
) -> list[Finding]:
    """Quarantine checks on the values of one bar. Each failed check gives one finding."""
    prices = _prices(open_, high, low, close)
    values: dict[str, Any] = {k: str(v) for k, v in prices.items()} | {"volume": volume}
    found: list[Finding] = []
    if any(p <= 0 for p in prices.values()):
        found.append(finding("non_positive_price", "quarantine", values))
    elif high < max(open_, close, low) or low > min(open_, close):
        found.append(finding("invalid_ohlc", "quarantine", values))
    if volume < 0:
        found.append(finding("negative_volume", "quarantine", values))
    if any(_decimals(p) > 4 for p in prices.values()):
        found.append(finding("too_many_decimals", "quarantine", values))
    return found


def _decimals(value: Decimal) -> int:
    exponent = value.normalize().as_tuple().exponent
    return -exponent if isinstance(exponent, int) and exponent < 0 else 0


# --- gaps and history status (FR-004, FR-008, EC-1) -------------------------------------------


def expected_sessions(
    sessions: Sequence[date], listed_on: date | None, delisted_on: date | None
) -> list[date]:
    """The sessions where a bar must exist: not before the listing, not after the delisting."""
    return [
        d
        for d in sessions
        if (listed_on is None or d >= listed_on) and (delisted_on is None or d <= delisted_on)
    ]


def gap_check(
    sessions: Sequence[date],
    bar_days: Iterable[date],
    *,
    listed_on: date | None = None,
    delisted_on: date | None = None,
) -> list[Finding]:
    """One ``gap`` finding for each expected session that has no bar."""
    have = set(bar_days)
    return [
        finding(
            "gap",
            "gap",
            {"session_date": d.isoformat()},
            target_key={"session_date": d.isoformat()},
        )
        for d in expected_sessions(sessions, listed_on, delisted_on)
        if d not in have
    ]


def history_status(expected: Sequence[date], bar_days: Iterable[date]) -> str:
    """data-model.md ``security.history_status`` (Q34)."""
    have = set(bar_days)
    if not have:
        return "not_available"
    return "complete" if all(d in have for d in expected) else "partial"
