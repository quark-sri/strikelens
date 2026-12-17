"""TC-184: a page does not wait for a job, and a job can write while the view is open."""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from functools import partial
from pathlib import Path

import pytest

from strikelens.marketdata.api import open_reader
from strikelens.marketdata.store.db import Store
from strikelens.marketintel import api
from strikelens.marketintel.store.db import IntelStore
from strikelens.view.data import BUSY, MARKET_BUSY, Message, ViewSources, read_page
from tests.fakes import FakeClock
from tests.marketintel.builders import IntelStoreBuilder, spec001_store

DAY = date(2026, 3, 10)
LIMIT_SECONDS = 2.0


def _timed(call: Callable[[], object]) -> tuple[object, float]:
    start = time.monotonic()
    result = call()
    return result, time.monotonic() - start


@pytest.mark.tc("TC-184")
def test_page_does_not_wait_for_a_writer(
    tmp_path: Path,
    clock: FakeClock,
    intel_store_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = Path(__file__).resolve().parents[3] / "config" / "marketdata.example.yaml"
    monkeypatch.setenv("STRIKELENS_CONFIG", str(config))
    with IntelStore.open(intel_store_path, writer=True, clock=clock) as store:
        IntelStoreBuilder(store, clock).snapshot(DAY, "cfg1", 1, regime=True)
    sessions = [date(2026, 3, d) for d in (4, 5, 6, 9, 10)]
    bars = {"SPY": [(day, Decimal(400 + n)) for n, day in enumerate(sessions)]}
    market_path = spec001_store(tmp_path, clock, bars)
    sources = ViewSources(
        intel=api,
        intel_store_path=intel_store_path,
        marketdata_reader=partial(open_reader, market_path, clock=clock),
        marketdata_store_path=market_path,
        clock=clock,
    )

    with api.use_store(intel_store_path, config_version="cfg1", clock=clock):
        with IntelStore.open(intel_store_path, writer=True, clock=clock):
            page, seconds = _timed(lambda: read_page(sources, "Regime", DAY))
        assert page == Message((BUSY,))
        assert seconds < LIMIT_SECONDS

        writer = Store.open(market_path, writer=True, clock=clock)
        try:
            page, seconds = _timed(lambda: read_page(sources, "Market data", DAY))
        finally:
            writer.close()
        assert page == Message((MARKET_BUSY,))
        assert seconds < LIMIT_SECONDS

        assert not isinstance(read_page(sources, "Regime", DAY), Message)
        assert not isinstance(read_page(sources, "Market data", DAY), Message)

    # The view holds no connection: a job and a refresh can open their store as writers.
    IntelStore.open(intel_store_path, writer=True, clock=clock).close()
    Store.open(market_path, writer=True, clock=clock).close()
