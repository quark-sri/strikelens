"""Quality checks (FR-024 to FR-026, research R11). One function for each check name.

Each check returns findings. A finding has the check name, the severity, the reason text of
research R11, and the values that failed (the original vendor values). The limits come from
configuration (FR-026). The checks are pure: they read no store and call no vendor.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from strikelens.marketdata.ports import TradingCalendar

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
CONFIRMED_NOTE = "large move confirmed by fallback source"
SPLIT_TYPES = frozenset({"split", "reverse_split"})
DIVIDEND_TYPES = frozenset({"cash_dividend", "special_dividend"})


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


@dataclass(frozen=True)
class BarValues:
    """The values of one bar, as the vendor gave them."""

    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int

    def as_values(self) -> dict[str, Any]:
        return {
            "open": str(self.open),
            "high": str(self.high),
            "low": str(self.low),
            "close": str(self.close),
            "volume": self.volume,
        }

    @property
    def prices(self) -> tuple[Decimal, Decimal, Decimal, Decimal]:
        return (self.open, self.high, self.low, self.close)


# --- checks on one bar ------------------------------------------------------------------------


def non_positive_price(bar: BarValues) -> list[Finding]:
    """Any of open, high, low, close is 0 or less."""
    if any(p <= 0 for p in bar.prices):
        return [finding("non_positive_price", "quarantine", bar.as_values())]
    return []


def invalid_ohlc(bar: BarValues) -> list[Finding]:
    """High below max(open, close), low above min(open, close), or high below low."""
    o, h, lo, c = bar.prices
    if h < max(o, c) or lo > min(o, c) or h < lo:
        return [finding("invalid_ohlc", "quarantine", bar.as_values())]
    return []


def negative_volume(bar: BarValues) -> list[Finding]:
    if bar.volume < 0:
        return [finding("negative_volume", "quarantine", bar.as_values())]
    return []


def _decimals(value: Decimal) -> int:
    exponent = value.normalize().as_tuple().exponent
    return -exponent if isinstance(exponent, int) and exponent < 0 else 0


def too_many_decimals(bar: BarValues) -> list[Finding]:
    """A vendor price with more than 4 decimal places (FR-006a). The values keep the text."""
    if any(_decimals(p) > 4 for p in bar.prices):
        return [finding("too_many_decimals", "quarantine", bar.as_values())]
    return []


def closed_day_bar(day: date, calendar: TradingCalendar) -> list[Finding]:
    if not calendar.is_session(day):
        return [finding("closed_day_bar", "quarantine", {"session_date": day.isoformat()})]
    return []


def missing_timezone(moment: datetime | str) -> list[Finding]:
    """A time stamp with no offset (EC-12). It is never guessed as UTC."""
    parsed = datetime.fromisoformat(moment) if isinstance(moment, str) else moment
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return [finding("missing_timezone", "quarantine", {"t": str(moment)})]
    return []


BAR_CHECKS = (non_positive_price, invalid_ohlc, negative_volume, too_many_decimals)


def bar_value_checks(
    open_: Decimal, high: Decimal, low: Decimal, close: Decimal, volume: int
) -> list[Finding]:
    """All checks on the values of one bar. Each failed check gives one finding."""
    bar = BarValues(open_, high, low, close, volume)
    found: list[Finding] = []
    for check in BAR_CHECKS:
        found.extend(check(bar))
    if any(f.check_name == "non_positive_price" for f in found):
        # A zero or negative price makes the OHLC order meaningless: report one reason.
        found = [f for f in found if f.check_name != "invalid_ohlc"]
    return found


# --- checks on a series -------------------------------------------------------------------------


def stale_price(series: Sequence[tuple[date, Decimal, int]], *, limit: int) -> list[Finding]:
    """``limit`` or more sessions in a row with the same close and volume 0 (R11).

    One warning for each streak, on the session where the streak reaches the limit.
    """
    found: list[Finding] = []
    run = 0
    previous: Decimal | None = None
    for day, close, volume in series:
        if volume != 0:
            run = 0
        elif run > 0 and close == previous:
            run += 1
        else:
            run = 1
        previous = close
        if run == limit:
            found.append(
                finding(
                    "stale_price",
                    "warning",
                    {"close": str(close), "sessions": limit},
                    target_key={"session_date": day.isoformat()},
                )
            )
    return found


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
    vendor_reasons: Mapping[date, str] | None = None,
) -> list[Finding]:
    """One ``gap`` finding for each expected session with no bar. A vendor reason, for
    example "halted", replaces the default reason (EC-2)."""
    have = set(bar_days)
    reasons = vendor_reasons or {}
    return [
        finding(
            "gap",
            "gap",
            {"session_date": d.isoformat()},
            reason=reasons.get(d),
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


# --- large moves (FR-025a to FR-025c) ----------------------------------------------------------


@dataclass(frozen=True)
class DayAction:
    """A corporate action with its ex-date on the day of the bar."""

    action_type: str
    split_from: int | None = None
    split_to: int | None = None
    cash_amount: Decimal | None = None


def large_move_base(
    previous_close: Decimal | None, day_actions: Sequence[DayAction]
) -> Decimal | None:
    """The previous close adjusted for the actions of that day: the split ratio, then the
    dividend (the same factors as the adjustment, research R4)."""
    if previous_close is None:
        return None
    base = previous_close
    for a in day_actions:
        if a.action_type in SPLIT_TYPES and a.split_from and a.split_to:
            base = base * Decimal(a.split_from) / Decimal(a.split_to)
    for a in day_actions:
        if a.action_type in DIVIDEND_TYPES and a.cash_amount is not None and previous_close > 0:
            base = base * (1 - a.cash_amount / previous_close)
    return base


def last_readable_close(history: Sequence[tuple[date, Decimal, str]], day: date) -> Decimal | None:
    """The last close before ``day`` that is not quarantined (Q15)."""
    readable = [(d, c) for d, c, status in history if d < day and status != "quarantined"]
    return max(readable)[1] if readable else None


def large_move(base: Decimal | None, close: Decimal, *, limit_pct: float) -> list[Finding]:
    """A change from the base larger than ``limit_pct``. A change equal to it is not flagged."""
    if base is None or base <= 0:
        return []
    change = abs(close - base) / base * 100
    if change > Decimal(str(limit_pct)):
        values = {"base": str(base), "close": str(close), "change_pct": str(round(change, 4))}
        return [finding("large_move", "quarantine", values)]
    return []


def _within(value: Decimal, reference: Decimal, tolerance_pct: float) -> bool:
    if reference == 0:
        return value == 0
    return abs(value - reference) / abs(reference) * 100 <= Decimal(str(tolerance_pct))


def confirm_large_move(
    primary_close: Decimal,
    primary_previous: Decimal,
    fallback: tuple[Decimal, Decimal] | None,
    *,
    tolerance_pct: float,
) -> tuple[str, list[Finding]]:
    """Return ("confirmed_large_move", []) when the fallback close and previous close are each
    within the tolerance of the primary values (equal is inside). Else return
    ("quarantined", [finding]). No fallback bar is not agreement (FR-025b, FR-025c)."""
    values: dict[str, Any] = {
        "primary_close": str(primary_close),
        "primary_previous_close": str(primary_previous),
    }
    if fallback is not None:
        fb_close, fb_previous = fallback
        values |= {"fallback_close": str(fb_close), "fallback_previous_close": str(fb_previous)}
        if _within(fb_close, primary_close, tolerance_pct) and _within(
            fb_previous, primary_previous, tolerance_pct
        ):
            return "confirmed_large_move", []
    else:
        values["fallback"] = "no bar"
    return "quarantined", [finding("large_move", "quarantine", values)]


# --- corporate actions (FR-007, FR-025d, research R3) ------------------------------------------


def action_review(
    action_type: str,
    split_from: int | None,
    split_to: int | None,
    cash_amount: Decimal | None,
) -> tuple[bool, list[Finding]]:
    """An action with no adjustment factor needs review (spec edge case, FR-007, EC-5)."""
    if action_type in ("split", "reverse_split", "spin_off"):
        has_factor = bool(split_from and split_to)
    elif action_type in DIVIDEND_TYPES:
        has_factor = cash_amount is not None and cash_amount > 0
    else:
        return False, []  # ticker changes, mergers and delistings do not change prices
    if has_factor:
        return False, []
    values = {"action_type": action_type, "split_from": split_from, "split_to": split_to}
    return True, [finding("action_review", "warning", values, target="corporate_action")]


def split_cross_check(
    split_from: int, split_to: int, fallback_factor: Decimal | None
) -> list[Finding]:
    """Compare a primary split with the fallback ``splitFactor`` (new shares for one old).

    A different ratio is quarantined. No record at the fallback is a warning (FR-025d, Q5).
    """
    values: dict[str, Any] = {"split_from": split_from, "split_to": split_to}
    if fallback_factor is None:
        return [finding("split_unconfirmed", "warning", values, target="corporate_action")]
    expected = Decimal(split_to) / Decimal(split_from)
    if abs(fallback_factor - expected) > Decimal("0.0001") * expected:
        values["fallback_factor"] = str(fallback_factor)
        return [finding("split_mismatch", "quarantine", values, target="corporate_action")]
    return []


def dividend_cross_check(
    amount: Decimal, fallback_amount: Decimal | None, *, tolerance_pct: float
) -> list[Finding]:
    """Compare a dividend amount with the fallback ``divCash`` (cross-check sample, R2)."""
    if fallback_amount is None or _within(fallback_amount, amount, tolerance_pct):
        return []
    values = {"cash_amount": str(amount), "fallback_amount": str(fallback_amount)}
    return [finding("cross_check", "quarantine", values, target="corporate_action")]


def close_cross_check(
    primary_close: Decimal, fallback_close: Decimal | None, *, tolerance_pct: float
) -> list[Finding]:
    """The cross-check sample (FR-021c, FR-021d, Q37): the difference as a percentage of the
    primary close. Equal to the tolerance is inside. A larger difference is a warning with
    both values; the stored value does not change."""
    if fallback_close is None or _within(fallback_close, primary_close, tolerance_pct):
        return []
    values = {"primary_close": str(primary_close), "fallback_close": str(fallback_close)}
    return [finding("cross_check", "warning", values)]
