"""Close series loader (tasks T011, T018; features/breadth.feature)."""

from __future__ import annotations

from datetime import date

import numpy as np
import pytest

from strikelens.marketdata.api import Adjustment
from strikelens.marketintel.series import load_closes
from tests.marketintel.fakes import FakeMarketReader, fake_reader_factory, reader_counter


@pytest.mark.tc("TC-028")
@pytest.mark.unit
def test_all_price_reads_ask_for_split_adjusted_bars(fake_reader: FakeMarketReader) -> None:
    # Given a fake spec 001 reader that records each request
    days = [date(2026, 3, 5), date(2026, 3, 6), date(2026, 3, 9)]
    for i, day in enumerate(days):
        fake_reader.add_bar("SPY", day, f"{100 + i}")
        fake_reader.add_bar("XLK", day, f"{50 + i}")
    factory = fake_reader_factory(fake_reader)
    # When the daily analysis runs (two price reads, one with a member read)
    load_closes(["SPY"], days, factory=factory)
    load_closes(["XLK"], days, factory=factory, members_of=("SP500", days[-1]))
    # Then each daily bar request has the adjustment "splits"
    assert len(fake_reader.bar_requests) == 2
    assert all(request[3] is Adjustment.SPLITS for request in fake_reader.bar_requests)


@pytest.mark.tc("support")
@pytest.mark.unit
def test_closes_align_to_sessions_and_notices_are_kept(fake_reader: FakeMarketReader) -> None:
    days = [date(2026, 3, 5), date(2026, 3, 6), date(2026, 3, 9)]
    fake_reader.add_bar("SPY", days[0], "100")
    fake_reader.add_bar("SPY", days[2], "102.5")
    fake_reader.add_member("SP500", "SPY", date(2026, 1, 2))
    factory = fake_reader_factory(fake_reader)
    series = load_closes(["spy", "NOPE"], days, factory=factory, members_of=("SP500", days[-1]))
    assert reader_counter(factory).opens == 1
    assert reader_counter(factory).closes == 1
    assert series.sessions == tuple(days)
    assert series.closes["SPY"][0] == 100.0
    assert np.isnan(series.closes["SPY"][1])
    assert series.closes["SPY"][2] == 102.5
    assert np.isnan(series.closes["NOPE"]).all()
    assert [n.code.value for n in series.notices] == ["UNKNOWN_SYMBOL"]
    assert series.members == ("SPY",)
