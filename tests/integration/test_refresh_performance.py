"""Refresh timing (tasks T068; features/refresh.feature TC-099). Runs on merge and each night."""

from __future__ import annotations

import time
from datetime import UTC, date, datetime

import pytest

from strikelens.config.marketdata import MarketDataConfig
from strikelens.marketdata.ingest.backfill import run_backfill
from strikelens.marketdata.ingest.refresh import run_refresh
from strikelens.marketdata.store.db import Store
from tests.fakes import FakeCalendar, FakeClock, FakeDailyBarSource
from tests.ingest_support import bar, make_ctx

CAL = FakeCalendar.regular(date(2026, 3, 2), date(2026, 3, 13))
TICKERS = [f"S{i:04d}" for i in range(1100)]


@pytest.mark.tc("TC-099")
@pytest.mark.slow
def test_refresh_of_1100_symbols_is_fast(store: Store, config: MarketDataConfig) -> None:
    clock = FakeClock(datetime(2026, 3, 9, 22, tzinfo=UTC))
    source = FakeDailyBarSource(
        "fake", [bar(t, date(2026, 3, 9)) for t in TICKERS], clock=clock, calendar=CAL
    )
    ctx = make_ctx(store, config, clock, CAL, source)
    run_backfill(ctx, symbols=TICKERS, start=date(2026, 3, 9), batch_size=500)
    source.add(*(bar(t, date(2026, 3, 10)) for t in TICKERS))
    clock.set(datetime(2026, 3, 10, 22, tzinfo=UTC))
    started = time.perf_counter()
    report = run_refresh(ctx)
    elapsed = time.perf_counter() - started
    assert report.counts["added"] == 1100
    assert elapsed < 300, f"the refresh took {elapsed:.1f} s"
