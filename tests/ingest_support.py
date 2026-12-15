"""Builders for ingest tests: fake bars and an ingest context on a test store."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, date, datetime
from decimal import Decimal

from strikelens.config.marketdata import MarketDataConfig, config_version
from strikelens.marketdata.domain import RawBar
from strikelens.marketdata.ingest.backfill import IngestContext
from strikelens.marketdata.ports import CorporateActionSource, DailyBarSource, TradingCalendar
from strikelens.marketdata.store.db import Store
from strikelens.marketdata.store.repositories import Repository
from tests.fakes import FakeClock

OLD = datetime(2000, 1, 1, tzinfo=UTC)


def bar(
    ticker: str,
    day: date,
    close: str = "10.0000",
    *,
    open_: str | None = None,
    high: str | None = None,
    low: str | None = None,
    volume: int = 1000,
) -> RawBar:
    c = Decimal(close)
    return RawBar(
        ticker,
        day,
        None,
        Decimal(open_) if open_ else c,
        Decimal(high) if high else c,
        Decimal(low) if low else c,
        c,
        volume,
        "fake",
        OLD,
    )


def bars_for(ticker: str, days: Iterable[date], close: str = "10.0000") -> list[RawBar]:
    return [bar(ticker, d, close) for d in days]


def make_ctx(
    store: Store,
    config: MarketDataConfig,
    clock: FakeClock,
    calendar: TradingCalendar,
    primary: DailyBarSource,
    *,
    fallback: DailyBarSource | None = None,
    actions: CorporateActionSource | None = None,
) -> IngestContext:
    store.clock = clock  # one clock for the store and the job, as in the CLI
    return IngestContext(
        repo=Repository(store),
        config=config,
        config_version=config_version(config),
        calendar=calendar,
        clock=clock,
        primary=primary,
        fallback=fallback,
        actions=actions,
    )
