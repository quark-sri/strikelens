"""Intraday refresh (tasks T092; features/intraday.feature)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any

import httpx
import pytest
import respx

from strikelens.calendar.xnys import XnysCalendar
from strikelens.marketdata.api import MarketDataReader
from strikelens.marketdata.domain import RawBar
from strikelens.marketdata.ingest.intraday import IntradayReport, run_intraday_refresh
from strikelens.marketdata.ports import IntradayBarSource
from strikelens.marketdata.store.db import Store
from strikelens.marketdata.store.repositories import IntradayBarRow, Repository
from tests.fakes import FakeClock, FakeIntradayBarSource
from tests.vendor import ALPACA_DATA, FIXTURES, alpaca

CAL = XnysCalendar()
N = Decimal


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def serve(http: respx.MockRouter, *files: str) -> list[list[str]]:
    """Serve recorded 5-minute bars; answer only the symbols and the times asked for."""
    rows: dict[str, list[dict[str, Any]]] = {}
    for name in files:
        for ticker, bars in json.loads((FIXTURES / "alpaca" / "intraday" / name).read_text())[
            "bars"
        ].items():
            rows.setdefault(ticker, []).extend(bars)
    asked: list[list[str]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        symbols = params["symbols"].split(",")
        asked.append(symbols)
        start, end = utc(params["start"]), utc(params["end"])
        body = {t: [b for b in rows.get(t, []) if start <= utc(b["t"]) < end] for t in symbols}
        return httpx.Response(
            200, json={"bars": {t: b for t, b in body.items() if b}, "next_page_token": None}
        )

    http.get(f"{ALPACA_DATA}/v2/stocks/bars").mock(side_effect=answer)
    return asked


def refresh(
    store: Store, source: IntradayBarSource, clock: FakeClock, watchlist: Sequence[str]
) -> IntradayReport:
    return run_intraday_refresh(
        Repository(store),
        source,
        CAL,
        clock.now(),
        watchlist=watchlist,
        intraday_days=10,
        recheck_sessions=5,
        config_version="v",
    )


def starts(store: Store, ticker: str, interval: str) -> list[datetime]:
    sid = Repository(store).resolve_latest(ticker)
    if sid is None:
        return []
    rows = store.query(
        "SELECT start_utc FROM intraday_bar WHERE sid = ? AND interval = ? ORDER BY start_utc",
        [sid, interval],
    )
    return [r[0] for r in rows]


@pytest.mark.tc("TC-130")
def test_intraday_only_for_watchlist(
    store: Store, clock: FakeClock, http: respx.MockRouter
) -> None:
    clock.set(utc("2025-11-26T22:00:00Z"))
    asked = serve(http, "bars_5m_2025-11-26.json")
    Repository(store).ensure_security(
        "SPY",
        security_type="etf",
        name="SPY",
        source="test",
        retrieved_at=clock.now(),
        valid_from=clock.now().date(),
    )
    refresh(store, alpaca(clock, CAL), clock, ["AAA", "NVDA"])
    assert all("SPY" not in s for s in asked)
    assert starts(store, "SPY", "5m") == []
    for ticker in ("AAA", "NVDA"):
        five = starts(store, ticker, "5m")
        assert (len(five), five[0], five[-1]) == (
            78,
            utc("2025-11-26T14:30:00Z"),
            utc("2025-11-26T20:55:00Z"),
        )
        hours = starts(store, ticker, "1h")
        assert (len(hours), hours[0]) == (7, utc("2025-11-26T14:30:00Z"))


@pytest.mark.tc("TC-132")
def test_early_close_day_has_42_bars(
    store: Store, clock: FakeClock, http: respx.MockRouter
) -> None:
    clock.set(utc("2025-11-28T22:00:00Z"))
    serve(http, "bars_5m_2025-11-28_early_close.json")
    refresh(store, alpaca(clock, CAL), clock, ["AAA"])
    five = [t for t in starts(store, "AAA", "5m") if t.date().isoformat() == "2025-11-28"]
    assert (len(five), five[-1]) == (42, utc("2025-11-28T17:55:00Z"))


@pytest.mark.tc("TC-133")
def test_removed_symbol_keeps_its_bars(
    store: Store, clock: FakeClock, http: respx.MockRouter
) -> None:
    clock.set(utc("2025-11-28T22:00:00Z"))
    serve(http, "bars_5m_2025-11-28_early_close.json")
    repo = Repository(store)
    sid = repo.ensure_security(
        "NVDA",
        security_type="stock",
        name="NVDA",
        source="test",
        retrieved_at=clock.now(),
        valid_from=clock.now().date(),
    )
    p = (N("180.0000"), N("180.5000"), N("179.5000"), N("180.2000"))
    repo.write_intraday_bars(
        [IntradayBarRow(sid, "5m", utc("2025-11-28T15:00:00Z"), p, 1000, "alpaca", clock.now())],
        None,
    )
    before = store.query("SELECT * FROM intraday_bar WHERE sid = ?", [sid])
    clock.set(utc("2025-12-01T22:00:00Z"))
    asked = serve(http, "bars_5m_2025-11-28_early_close.json")
    refresh(store, alpaca(clock, CAL), clock, ["AAA"])
    assert all("NVDA" not in s for s in asked)
    assert store.query("SELECT * FROM intraday_bar WHERE sid = ?", [sid]) == before


@pytest.mark.tc("TC-164")
def test_bad_intraday_bar_is_quarantined_and_hidden(
    store: Store, clock: FakeClock, http: respx.MockRouter
) -> None:
    clock.set(utc("2025-11-26T22:00:00Z"))
    serve(http, "bars_5m_2025-11-26_bad_bar.json")
    refresh(store, alpaca(clock, CAL), clock, ["AAA"])
    items = Repository(store).items(open_only=True)
    assert [i["check_name"] for i in items] == ["invalid_ohlc"]
    result = MarketDataReader(store, CAL, clock).get_intraday_bars(
        ["AAA"],
        utc("2025-11-26T14:30:00Z"),
        utc("2025-11-26T21:00:00Z"),
        interval="5m",
        adjustment="raw",
    )
    assert len(result.bars) == 77
    assert "QUARANTINED_GAP" in [n.code for n in result.notices]


@pytest.mark.tc("TC-175")
def test_intraday_correction_keeps_old_value(store: Store, clock: FakeClock) -> None:
    clock.set(utc("2025-11-26T22:00:00Z"))
    repo = Repository(store)
    sid = repo.ensure_security(
        "AAA",
        security_type="stock",
        name="AAA",
        source="test",
        retrieved_at=clock.now(),
        valid_from=clock.now().date(),
    )
    start = utc("2025-11-26T15:00:00Z")
    old = (N("10.0000"), N("10.1000"), N("9.9000"), N("10.0000"))
    repo.write_intraday_bars(
        [IntradayBarRow(sid, "5m", start, old, 1000, "alpaca", clock.now())], None
    )
    clock.set(utc("2025-11-28T22:00:00Z"))
    corrected = RawBar(
        "AAA",
        None,
        start,
        N("10.0000"),
        N("10.1000"),
        N("9.9000"),
        N("10.0500"),
        1000,
        "alpaca",
        clock.now(),
    )
    refresh(store, FakeIntradayBarSource("alpaca", [corrected], clock=clock), clock, ["AAA"])
    assert store.one(
        "SELECT close FROM intraday_bar WHERE sid = ? AND start_utc = ?", [sid, start]
    ) == (N("10.0500"),)
    revisions = store.query(
        "SELECT old_values, new_values, changed_at FROM bar_revision WHERE start_utc = ?", [start]
    )
    assert len(revisions) == 1
    old_v, new_v, changed_at = revisions[0]
    assert (json.loads(old_v)["close"], json.loads(new_v)["close"]) == ("10.0000", "10.0500")
    assert changed_at == utc("2025-11-28T22:00:00Z")
