"""Adapters with recorded responses (tasks T033; features/adapters.feature)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from urllib.parse import parse_qs

import httpx
import pytest
import respx

from strikelens.calendar.xnys import XnysCalendar
from strikelens.config.marketdata import MarketDataConfig
from strikelens.marketdata.ingest.backfill import run_backfill
from strikelens.marketdata.store.db import Store
from tests.fakes import FakeCalendar, FakeClock, FakeCorporateActionSource, FakeDailyBarSource
from tests.ingest_support import bar, make_ctx
from tests.vendor import ALPACA_DATA, TIINGO, alpaca, fixture_text, tiingo

BARS = f"{ALPACA_DATA}/v2/stocks/bars"


@pytest.mark.tc("TC-051")
def test_alpaca_request_pages_and_provenance(http: respx.MockRouter) -> None:
    clock = FakeClock(datetime(2026, 3, 10, 22, 0, tzinfo=UTC))
    route = http.get(BARS).mock(
        side_effect=[
            httpx.Response(200, text=fixture_text("alpaca/bars_daily_page1.json")),
            httpx.Response(200, text=fixture_text("alpaca/bars_daily_page2.json")),
        ]
    )
    bars = list(
        alpaca(clock, XnysCalendar()).daily_bars(
            ["AAA", "BBB"], date(2026, 3, 2), date(2026, 3, 10)
        )
    )
    assert route.call_count == 2
    for call in route.calls:
        q = parse_qs(call.request.url.query.decode())
        assert q["adjustment"] == ["raw"]
        assert q["feed"] == ["sip"]
        assert q["end"] == ["2026-03-10T21:45:00Z"]
    assert parse_qs(route.calls[1].request.url.query.decode())["page_token"] == [
        "QkJCfDIwMjYtMDMtMDQ="
    ]
    assert sorted((b.ticker, b.session_date) for b in bars) == sorted(
        (t, d) for t in ("AAA", "BBB") for d in [date(2026, 3, n) for n in (2, 3, 4, 5, 6, 9, 10)]
    )
    assert all(isinstance(b.close, Decimal) and isinstance(b.open, Decimal) for b in bars)
    assert {b.source for b in bars} == {"alpaca"}
    assert {b.retrieved_at for b in bars} == {datetime(2026, 3, 10, 22, 0, tzinfo=UTC)}


@pytest.mark.tc("TC-052")
@pytest.mark.parametrize(
    ("now", "fixture_name", "start", "end", "returned", "naive"),
    [
        (
            datetime(2026, 3, 10, 19, 0, tzinfo=UTC),
            "alpaca/bars_daily_open_session.json",
            date(2026, 3, 6),
            date(2026, 3, 10),
            date(2026, 3, 9),
            ["2026-03-06T04:00:00"],
        ),
        (
            datetime(2025, 11, 28, 17, 59, tzinfo=UTC),
            "alpaca/bars_daily_early_close.json",
            date(2025, 11, 26),
            date(2025, 11, 28),
            date(2025, 11, 26),
            [],
        ),
    ],
)
def test_no_open_session_and_no_naive_time(
    http: respx.MockRouter,
    now: datetime,
    fixture_name: str,
    start: date,
    end: date,
    returned: date,
    naive: list[str],
) -> None:
    http.get(BARS).mock(return_value=httpx.Response(200, text=fixture_text(fixture_name)))
    adapter = alpaca(FakeClock(now), XnysCalendar())
    bars = list(adapter.daily_bars(["AAA"], start, end))
    assert [b.session_date for b in bars] == [returned]
    findings = adapter.take_findings()
    assert [f.values["t"] for f in findings] == naive
    assert all(f.check_name == "missing_timezone" for f in findings)


@pytest.mark.tc("support")
def test_alpaca_actions_and_tiingo_mapping(http: respx.MockRouter) -> None:
    """Support: the vendor fields map to the split notation split_from/split_to."""
    clock = FakeClock(datetime(2026, 3, 10, 22, 0, tzinfo=UTC))
    http.get(f"{ALPACA_DATA}/v1/corporate-actions").mock(
        return_value=httpx.Response(200, text=fixture_text("alpaca/corporate_actions.json"))
    )
    actions = list(
        alpaca(clock, XnysCalendar()).actions(["NVDA", "GE"], date(2020, 1, 1), date(2026, 3, 10))
    )
    got = {(a.ticker, a.action_type, a.ex_date): a for a in actions}
    assert (
        got["NVDA", "split", date(2024, 6, 10)].split_from,
        got["NVDA", "split", date(2024, 6, 10)].split_to,
    ) == (1, 10)
    assert got["NVDA", "split", date(2021, 7, 20)].split_to == 4
    assert got["NVDA", "cash_dividend", date(2024, 3, 5)].cash_amount == Decimal("0.04")
    spin = got["GE", "spin_off", date(2023, 1, 4)]
    assert (spin.split_from, spin.split_to, spin.related_ticker) == (1, None, "GEHC")

    http.get(f"{TIINGO}/tiingo/daily/aaa/prices").mock(
        return_value=httpx.Response(200, text=fixture_text("tiingo/daily_aaa.json"))
    )
    t_actions = list(
        tiingo(clock, XnysCalendar()).actions(["AAA"], date(2024, 3, 1), date(2024, 3, 5))
    )
    assert [
        (a.action_type, a.ex_date, a.cash_amount, a.split_from, a.split_to) for a in t_actions
    ] == [
        ("cash_dividend", date(2024, 3, 4), Decimal("1.0"), None, None),
        ("split", date(2024, 3, 5), None, 1, 4),
    ]


@pytest.mark.tc("TC-056")
def test_ingest_service_works_with_fakes_only(store: Store, config: MarketDataConfig) -> None:
    clock = FakeClock(datetime(2026, 3, 10, 22, 0, tzinfo=UTC))
    cal = FakeCalendar.regular(date(2026, 3, 9), date(2026, 3, 10))
    source = FakeDailyBarSource(
        "fake",
        [bar("AAA", date(2026, 3, 9), "10.5000", open_="10.0000", high="11.0000", low="9.5000")],
        clock=clock,
        calendar=cal,
    )
    ctx = make_ctx(
        store,
        config,
        clock,
        cal,
        source,
        actions=FakeCorporateActionSource("fake", [], clock=clock),
    )
    run_backfill(ctx, symbols=["AAA"], start=date(2026, 3, 9))
    rows = store.query(
        "SELECT h.ticker, b.session_date, b.open, b.high, b.low, b.close, b.volume, b.source "
        "FROM daily_bar b JOIN ticker_history h USING (sid)"
    )
    assert rows == [
        (
            "AAA",
            date(2026, 3, 9),
            Decimal("10.0000"),
            Decimal("11.0000"),
            Decimal("9.5000"),
            Decimal("10.5000"),
            1000,
            "fake",
        )
    ]
