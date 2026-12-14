"""Adjustment math (tasks T031; features/adjustment.feature)."""

from __future__ import annotations

import copy
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from strikelens.marketdata.adjustment import AdjAction, PriceBar, adjust
from strikelens.marketdata.domain import Adjustment
from strikelens.marketdata.quality.checks import action_review

D = Decimal
T0 = datetime(2020, 1, 1, tzinfo=UTC)


def bar(
    day: str, c: str, v: int = 0, o: str | None = None, h: str | None = None, lo: str | None = None
) -> PriceBar:
    return PriceBar(date.fromisoformat(day), D(o or c), D(h or c), D(lo or c), D(c), v)


def split(ex: str, frm: int, to: int, known: datetime = T0) -> AdjAction:
    t = "split" if to > frm else "reverse_split"
    return AdjAction(t, date.fromisoformat(ex), split_from=frm, split_to=to, known_at=known)


def dividend(ex: str, amount: str, kind: str = "cash_dividend", known: datetime = T0) -> AdjAction:
    return AdjAction(kind, date.fromisoformat(ex), cash_amount=D(amount), known_at=known)


def by_day(bars: list[PriceBar]) -> dict[str, PriceBar]:
    return {b.day.isoformat(): b for b in bars}


@pytest.mark.tc("TC-030")
def test_four_for_one_split() -> None:
    raw = [
        bar("2024-06-07", "400.0000", 1_000_000, "400.0000", "404.0000", "396.0000"),
        bar("2024-06-10", "100.5000", 3_000_000),
    ]
    before = copy.deepcopy(raw)
    out = by_day(adjust(raw, [split("2024-06-10", 1, 4)], Adjustment.SPLITS))
    b = out["2024-06-07"]
    assert (b.open, b.high, b.low, b.close, b.volume) == (
        D("100.000000"),
        D("101.000000"),
        D("99.000000"),
        D("100.000000"),
        4_000_000,
    )
    assert (out["2024-06-10"].close, out["2024-06-10"].volume) == (D("100.500000"), 3_000_000)
    assert all(isinstance(x, Decimal) for x in (b.open, b.high, b.low, b.close))
    assert raw == before


@pytest.mark.tc("TC-031")
def test_one_for_ten_reverse_split() -> None:
    out = adjust([bar("2025-01-31", "2.0000", 5_000_000)], [split("2025-02-03", 10, 1)], "splits")
    assert (out[0].close, out[0].volume) == (D("20.000000"), 500_000)


@pytest.mark.tc("TC-032")
@pytest.mark.parametrize(
    ("adj", "close_28", "close_01"),
    [
        ("splits_and_dividends", "99.000000", "98.000000"),
        ("splits", "100.000000", "98.000000"),
        ("raw", "100.0000", "98.0000"),
    ],
)
def test_cash_dividend_factor(adj: str, close_28: str, close_01: str) -> None:
    raw = [
        bar("2024-02-28", "100.0000", 1_000_000),
        bar("2024-02-29", "100.0000"),
        bar("2024-03-01", "98.0000"),
    ]
    out = by_day(adjust(raw, [dividend("2024-03-01", "1.000000")], adj))
    assert str(out["2024-02-28"].close) == close_28
    assert str(out["2024-03-01"].close) == close_01
    assert out["2024-02-28"].volume == 1_000_000


@pytest.mark.tc("TC-033")
def test_special_dividend_uses_same_factor() -> None:
    action = dividend("2024-05-01", "15.000000", "special_dividend")
    out = adjust([bar("2024-04-30", "100.0000")], [action], "splits_and_dividends")
    assert out[0].close == D("85.000000")


@pytest.mark.tc("TC-034")
@pytest.mark.parametrize(
    ("known_at", "as_of", "close"),
    [
        ("2024-02-29T23:00:00", "2024-02-29T22:59:59", "100.000000"),
        ("2024-02-29T23:00:00", "2024-02-29T23:00:00", "100.000000"),
        ("2024-02-29T23:00:00", "2024-03-01T14:29:59", "100.000000"),
        ("2024-02-29T23:00:00", "2024-03-01T14:30:00", "99.000000"),
        ("2024-03-04T21:00:00", "2024-03-04T20:59:59", "100.000000"),
        ("2024-03-04T21:00:00", "2024-03-04T21:00:00", "99.000000"),
    ],
)
def test_action_counts_when_known_and_ex_date_opened(known_at: str, as_of: str, close: str) -> None:
    known = datetime.fromisoformat(known_at).replace(tzinfo=UTC)
    action = dividend("2024-03-01", "1.000000", known=known)
    action = AdjAction(
        **{**action.__dict__, "ex_open_utc": datetime(2024, 3, 1, 14, 30, tzinfo=UTC)}
    )
    raw = [bar("2024-02-28", "100.0000"), bar("2024-02-29", "100.0000")]
    as_of_dt = datetime.fromisoformat(as_of).replace(tzinfo=UTC)
    out = by_day(adjust(raw, [action], "splits_and_dividends", as_of=as_of_dt))
    assert out["2024-02-28"].close == D(close)


@pytest.mark.tc("TC-035")
@pytest.mark.parametrize(
    ("adj", "closes"),
    [
        ("splits_and_dividends", ["24.750000", "30.000000", "31.000000"]),
        ("splits", ["25.000000", "30.000000", "31.000000"]),
    ],
)
def test_split_and_dividend_combine(adj: str, closes: list[str]) -> None:
    raw = [bar("2024-02-28", "50.0000"), bar("2024-04-01", "60.0000"), bar("2024-06-03", "31.0000")]
    actions = [dividend("2024-03-01", "0.500000"), split("2024-06-03", 1, 2)]
    assert [str(b.close) for b in adjust(raw, actions, adj)] == closes


@pytest.mark.tc("TC-036")
@pytest.mark.parametrize(
    ("to", "raw_close", "adjusted"),
    [(3, "10.0000", "3.333333"), (3, "10.0001", "3.333367"), (8, "10.0001", "1.250012")],
)
def test_round_six_decimals_half_even(to: int, raw_close: str, adjusted: str) -> None:
    out = adjust([bar("2024-01-02", raw_close)], [split("2024-01-03", 1, to)], "splits")
    assert str(out[0].close) == adjusted


prices = st.decimals(min_value=D("0.0001"), max_value=D("10000"), places=4)


@st.composite
def series(draw: st.DrawFn) -> tuple[list[PriceBar], list[AdjAction]]:
    n = draw(st.integers(2, 25))
    start = date(2020, 1, 1)
    bars = [
        PriceBar(start + timedelta(days=i), p, p, p, p, draw(st.integers(0, 10**9)))
        for i, p in enumerate(draw(st.lists(prices, min_size=n, max_size=n)))
    ]
    actions: list[AdjAction] = []
    for _ in range(draw(st.integers(0, 5))):
        ex = start + timedelta(days=draw(st.integers(1, n - 1)))
        if draw(st.booleans()):
            frm, to = draw(st.sampled_from([(1, 2), (1, 4), (2, 3), (10, 1), (1, 10)]))
            actions.append(split(ex.isoformat(), frm, to))
        else:
            prev = [b.close for b in bars if b.day < ex][-1]
            amount = draw(st.decimals(min_value=D("0.000001"), max_value=prev * D("0.5"), places=6))
            actions.append(dividend(ex.isoformat(), str(amount)))
    unique = {(a.action_type in ("split", "reverse_split"), a.ex_date): a for a in actions}
    return bars, list(unique.values())


@pytest.mark.tc("TC-037")
@settings(max_examples=200, derandomize=True, deadline=None)
@given(series())
def test_adjustment_properties(data: tuple[list[PriceBar], list[AdjAction]]) -> None:
    bars, actions = data
    before = copy.deepcopy(bars)
    last_ex = max((a.ex_date for a in actions), default=date.min)
    splits_only = [a for a in actions if a.split_from is not None]
    for adj in Adjustment:
        out = adjust(bars, actions, adj)
        assert bars == before
        for raw, got in zip(bars, out, strict=True):
            if raw.day >= last_ex:
                assert got.close == raw.close
            factor = Decimal(1)
            for a in actions:
                if a.ex_date <= raw.day or adj is Adjustment.RAW:
                    continue
                if a.split_from is not None and a.split_to is not None:
                    factor *= Decimal(a.split_from) / Decimal(a.split_to)
                elif adj is Adjustment.SPLITS_AND_DIVIDENDS and a.cash_amount is not None:
                    prev = [b.close for b in bars if b.day < a.ex_date][-1]
                    factor *= 1 - a.cash_amount / prev
            assert abs(got.close - raw.close * factor) <= D("0.0000005")
    assert adjust(bars, splits_only, "splits") == adjust(bars, actions, "splits")


@pytest.mark.tc("TC-038")
def test_spin_off_with_no_factor_changes_nothing() -> None:
    action = AdjAction("spin_off", date(2024, 7, 1), known_at=T0)
    out = adjust([bar("2024-06-28", "80.0000")], [action], "splits_and_dividends")
    assert out[0].close == D("80.000000")


@pytest.mark.tc("TC-152")
@pytest.mark.parametrize(
    ("action", "review", "findings"),
    [
        (
            AdjAction("spin_off", date(2024, 7, 1), known_at=T0),
            True,
            ["corporate action needs review"],
        ),
        (AdjAction("spin_off", date(2024, 7, 1), split_from=1, split_to=2, known_at=T0), False, []),
        (AdjAction("cash_dividend", date(2024, 7, 1), cash_amount=D("1"), known_at=T0), False, []),
    ],
)
def test_spin_off_with_no_factor_needs_review(
    action: AdjAction, review: bool, findings: list[str]
) -> None:
    needs_review, found = action_review(
        action.action_type, action.split_from, action.split_to, action.cash_amount
    )
    assert needs_review is review
    assert [f.reason for f in found] == findings
    assert all(f.severity == "warning" for f in found)
