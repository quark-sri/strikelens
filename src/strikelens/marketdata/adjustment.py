"""Price adjustment on read (research R4, FR-005, FR-005a, FR-033).

Raw bars never change. Adjusted values use backward cumulative factors:

- split factor for a bar on day t: the product of ``split_from / split_to`` over the splits
  with an ex-date after t; volume uses the inverse factor;
- dividend factor: the product of ``1 - D / C_prev`` over the cash and special dividends with an
  ex-date after t. ``C_prev`` is the raw close of the session before the ex-date.

Adjusted prices are exact decimals, rounded to 6 places, half to even.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, Decimal
from fractions import Fraction

from strikelens.marketdata.domain import Adjustment, InvalidRequestError

SIX = Decimal("0.000001")
SPLIT_TYPES = frozenset({"split", "reverse_split"})
DIVIDEND_TYPES = frozenset({"cash_dividend", "special_dividend"})


@dataclass(frozen=True)
class PriceBar:
    day: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int


@dataclass(frozen=True)
class AdjAction:
    action_type: str
    ex_date: date
    split_from: int | None = None
    split_to: int | None = None
    cash_amount: Decimal | None = None
    known_at: datetime | None = None
    ex_open_utc: datetime | None = None  # the open of the ex-date session (FR-033)

    def counts_at(self, as_of: datetime | None) -> bool:
        """The action counts when it is known and its ex-date session has opened (Q12)."""
        if as_of is None:
            return True
        if self.known_at is not None and self.known_at > as_of:
            return False
        return not (self.ex_open_utc is not None and self.ex_open_utc > as_of)


def to_adjustment(value: object) -> Adjustment:
    """Accept an ``Adjustment`` or its text value (Q25). Else raise ``InvalidRequestError``."""
    if isinstance(value, Adjustment):
        return value
    if isinstance(value, str):
        try:
            return Adjustment(value)
        except ValueError:
            pass
    allowed = ", ".join(f'"{a.value}"' for a in Adjustment)
    raise InvalidRequestError(f"adjustment must be one of {allowed}; got {value!r}")


def _round(value: Decimal) -> Decimal:
    return value.quantize(SIX, rounding=ROUND_HALF_EVEN)


def _dec(fr: Fraction) -> Decimal:
    return Decimal(fr.numerator) / Decimal(fr.denominator)


def adjust(
    bars: Sequence[PriceBar],
    actions: Sequence[AdjAction],
    adjustment: Adjustment | str,
    *,
    as_of: datetime | None = None,
    prev_close: Mapping[date, Decimal] | None = None,
) -> list[PriceBar]:
    """Return adjusted copies of ``bars``. The input does not change.

    ``prev_close`` gives ``C_prev`` for a dividend ex-date when the bars do not hold the
    session before it.
    """
    adj = to_adjustment(adjustment)
    if adj is Adjustment.RAW:
        return list(bars)
    ordered = sorted(bars, key=lambda b: b.day)
    used = [a for a in actions if a.counts_at(as_of)]
    split_events: list[tuple[date, Fraction]] = []
    dividend_events: list[tuple[date, Fraction]] = []
    for a in used:
        if a.action_type in SPLIT_TYPES and a.split_from and a.split_to:
            split_events.append((a.ex_date, Fraction(a.split_from, a.split_to)))
        elif (
            adj is Adjustment.SPLITS_AND_DIVIDENDS
            and a.action_type in DIVIDEND_TYPES
            and a.cash_amount is not None
        ):
            c_prev = (prev_close or {}).get(a.ex_date)
            if c_prev is None:
                before = [b.close for b in ordered if b.day < a.ex_date]
                c_prev = before[-1] if before else None
            if c_prev is None or c_prev <= 0:
                continue  # no base: the factor is not known, the dividend is not applied
            dividend_events.append((a.ex_date, 1 - Fraction(a.cash_amount) / Fraction(c_prev)))

    out: list[PriceBar] = []
    for b in bars:
        price_f = Fraction(1)
        volume_f = Fraction(1)
        for ex, ratio in split_events:
            if ex > b.day:
                price_f *= ratio
                volume_f /= ratio
        for ex, factor in dividend_events:
            if ex > b.day:
                price_f *= factor
        out.append(
            PriceBar(
                b.day,
                _round(_dec(Fraction(b.open) * price_f)),
                _round(_dec(Fraction(b.high) * price_f)),
                _round(_dec(Fraction(b.low) * price_f)),
                _round(_dec(Fraction(b.close) * price_f)),
                round(b.volume * volume_f),
            )
        )
    return out
