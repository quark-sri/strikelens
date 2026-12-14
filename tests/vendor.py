"""Build the real adapters for tests. All HTTP goes to the respx router of the test."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx

from strikelens.config.marketdata import AlpacaConfig, HttpConfig, TiingoConfig
from strikelens.marketdata.adapters.alpaca import AlpacaAdapter
from strikelens.marketdata.adapters.http import VendorHttp
from strikelens.marketdata.adapters.ratelimit import RateLimiter
from strikelens.marketdata.adapters.tiingo import TiingoAdapter
from strikelens.marketdata.ports import TradingCalendar
from tests.fakes import FakeClock

FIXTURES = Path(__file__).parent / "fixtures"
ALPACA_DATA = "https://data.alpaca.markets"
ALPACA_TRADING = "https://paper-api.alpaca.markets"
TIINGO = "https://api.tiingo.com"


def fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _http(source: str, clock: FakeClock, limits: list[tuple[int, timedelta]]) -> VendorHttp:
    limiter = RateLimiter(limits, clock=clock, sleep=lambda s: clock.advance(timedelta(seconds=s)))
    return VendorHttp(
        source,
        httpx.Client(),
        limiter,
        HttpConfig(timeout_seconds=5, max_retries=2, backoff_seconds=0),
        sleep=lambda s: None,
    )


def alpaca(clock: FakeClock, calendar: TradingCalendar) -> AlpacaAdapter:
    return AlpacaAdapter(
        _http("alpaca", clock, [(180, timedelta(minutes=1))]),
        AlpacaConfig(),
        clock=clock,
        calendar=calendar,
    )


def tiingo(clock: FakeClock, calendar: TradingCalendar) -> TiingoAdapter:
    limits = [(50, timedelta(hours=1)), (1000, timedelta(days=1))]
    return TiingoAdapter(
        _http("tiingo", clock, limits), TiingoConfig(), clock=clock, calendar=calendar
    )
