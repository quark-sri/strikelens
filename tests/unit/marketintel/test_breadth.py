"""Breadth measures (tasks T029; features/breadth.feature, TC-020 to TC-022, TC-024 to TC-027,
TC-029). Closes are split-adjusted."""

from __future__ import annotations

from datetime import UTC, date, datetime

import numpy as np
import pytest

from strikelens.config.marketintel import BreadthConfig
from strikelens.marketdata.api import Notice as MarketdataNotice
from strikelens.marketdata.api import NoticeCode as MarketdataNoticeCode
from strikelens.marketintel.domain import BreadthResult, Notice, NoticeCode
from strikelens.marketintel.measures.breadth import (
    BreadthInputs,
    MemberInput,
    ad_line,
    breadth_measures,
    coverage_by_year,
    load_breadth_inputs,
)
from tests.fakes import FakeCalendar, FakeClock
from tests.marketintel.fakes import FakeMarketReader, fake_reader_factory

DAY = date(2026, 3, 10)
AS_OF = datetime(2026, 3, 10, 21, 30, tzinfo=UTC)
CONFIG = BreadthConfig()  # "Default limits"


def _inputs(members: list[MemberInput]) -> BreadthInputs:
    return BreadthInputs("SP500", DAY, tuple(members), (), AS_OF)


def _member(
    symbol: str,
    close: float | None,
    prev_close: float | None = 10.0,
    history: list[float] | None = None,
) -> MemberInput:
    return MemberInput(symbol, close, prev_close, np.array(history or [], dtype=np.float64))


def _run(members: list[MemberInput]) -> BreadthResult:
    return breadth_measures(_inputs(members), config=CONFIG, prev_ad_line=0)


@pytest.mark.tc("TC-020")
def test_members_are_counted_once_as_advancing_declining_or_unchanged() -> None:
    result = _run(
        [
            _member("AAA", 11.0, 10.0),
            _member("BBB", 9.0, 10.0),
            _member("CCC", 10.0, 10.0),
            _member("DDD", None, 10.0),
            _member("EEE", 12.0, None),
        ]
    )
    assert (result.advancing, result.declining, result.unchanged) == (1, 1, 1)
    assert result.left_out_no_prev == 1
    assert result.members - result.covered == 1  # no bar on the data date
    assert result.members == 5
    assert result.covered == 4


@pytest.mark.tc("TC-021")
def test_member_that_joined_later_is_not_counted(fake_reader: FakeMarketReader) -> None:
    for symbol in ("AAA", "BBB"):
        fake_reader.add_member("SP500", symbol, date(2020, 1, 1))
    fake_reader.add_member("SP500", "FFF", date(2026, 3, 11))
    closes = {"AAA": ("10.00", "11.00"), "BBB": ("10.00", "9.00"), "FFF": ("20.00", "22.00")}
    for symbol, (first, second) in closes.items():
        fake_reader.add_bar(symbol, date(2026, 3, 9), first)
        fake_reader.add_bar(symbol, DAY, second)
    inputs = load_breadth_inputs(
        fake_reader_factory(fake_reader), "SP500", DAY, sessions=[date(2026, 3, 9), DAY]
    )
    result = breadth_measures(inputs, config=CONFIG, prev_ad_line=0)
    assert result.members == 2
    assert (result.advancing, result.declining, result.unchanged) == (1, 1, 0)


@pytest.mark.tc("TC-022")
def test_advance_decline_line_is_the_running_sum() -> None:
    assert ad_line([3, -1, 2]) == [3, 2, 4]


@pytest.mark.tc("TC-024")
def test_member_with_too_little_history_is_left_out_of_that_average_only() -> None:
    long_history = [5.0] * 200
    # CCC closes exactly at its 20-session average and above its 50 and 200 averages.
    ccc_history = [5.0] * 181 + [10.0] * 19
    result = _run(
        [
            _member("AAA", 10.0, 9.0, long_history),
            _member("BBB", 10.0, 9.0, long_history),
            _member("CCC", 10.0, 9.0, ccc_history),
            _member("DDD", 10.0, 9.0, [5.0] * 150),
        ]
    )
    assert result.pct_above_20 == pytest.approx(75.0)
    assert result.left_out_20 == 0
    assert result.pct_above_50 == pytest.approx(100.0)
    assert result.left_out_50 == 0
    assert result.pct_above_200 == pytest.approx(100.0)
    assert result.left_out_200 == 1


@pytest.mark.tc("TC-025")
@pytest.mark.parametrize(
    ("history", "close", "result"),
    [
        (252, 50.01, "new high"),
        (252, 50.00, "neither"),
        (252, 29.99, "new low"),
        (252, 30.00, "neither"),
        (251, 50.01, "left out"),
    ],
)
def test_new_highs_and_lows_use_the_previous_252_closes(
    history: int, close: float, result: str
) -> None:
    values = [30.0, 50.0] + [40.0] * (history - 2)
    out = _run([_member("AAA", close, 40.0, values)])
    expected = {
        "new high": (1, 0, 0),
        "new low": (0, 1, 0),
        "neither": (0, 0, 0),
        "left out": (0, 0, 1),
    }[result]
    assert (out.new_highs, out.new_lows, out.left_out_52w) == expected


@pytest.mark.tc("TC-026")
@pytest.mark.parametrize(
    ("covered", "coverage", "incomplete"), [(950, 0.950, False), (949, 0.949, True)]
)
def test_breadth_is_incomplete_below_95_percent_coverage(
    covered: int, coverage: float, incomplete: bool
) -> None:
    members = [_member(f"S{i}", 10.0 if i < covered else None) for i in range(1000)]
    result = _run(members)
    assert result.members == 1000
    assert result.covered == covered
    assert result.coverage == pytest.approx(coverage)
    assert result.incomplete is incomplete


def _reader_2018(clock: FakeClock, n: int, *, with_bars: int) -> tuple[FakeMarketReader, date]:
    """A fake reader with ``n`` SP500 members on 2018-05-01. ``with_bars`` members have bars."""
    calendar = FakeCalendar.regular(date(2018, 1, 1), date(2018, 12, 31))
    reader = FakeMarketReader(calendar, clock)
    for i in range(n):
        symbol = f"S{i:03d}"
        reader.add_member("SP500", symbol, date(2010, 1, 1))
        if i < with_bars:
            reader.add_bar(symbol, date(2018, 4, 30), "10.00")
            reader.add_bar(symbol, date(2018, 5, 1), "11.00")
    return reader, date(2018, 5, 1)


@pytest.mark.tc("TC-027")
@pytest.mark.parametrize(
    ("full_history_from", "with_bars", "present", "coverage"),
    [
        (date(2018, 6, 1), 500, True, 1.0),
        (date(2010, 1, 1), 488, True, 0.976),
        (date(2010, 1, 1), 500, False, 1.0),
    ],
)
def test_survivorship_warning_only_when_history_is_not_complete(
    clock: FakeClock, full_history_from: date, with_bars: int, present: bool, coverage: float
) -> None:
    reader, day = _reader_2018(clock, 500, with_bars=with_bars)
    reader.set_coverage("SP500", full_history_from)
    inputs = load_breadth_inputs(
        fake_reader_factory(reader), "SP500", day, sessions=[date(2018, 4, 30), day]
    )
    result = breadth_measures(inputs, config=CONFIG, prev_ad_line=0)
    codes = {n.code for n in result.notices}
    assert (NoticeCode.SURVIVORSHIP_BIAS in codes) is present
    assert result.coverage == pytest.approx(coverage, abs=1e-3)


@pytest.mark.tc("TC-029")
def test_stale_vendor_feed_makes_breadth_incomplete(fake_reader: FakeMarketReader) -> None:
    symbols = tuple(f"S{i:03d}" for i in range(500))
    for symbol in symbols:
        fake_reader.add_member("SP500", symbol, date(2020, 1, 1))
        fake_reader.add_bar(symbol, date(2026, 3, 9), "10.00")
        fake_reader.add_bar(symbol, DAY, "11.00")
    # A notice with no dates names the data date (the last session of the read).
    fake_reader.notices.append(
        MarketdataNotice(MarketdataNoticeCode.STALE_DATA, "stale bars", symbols=symbols)
    )
    inputs = load_breadth_inputs(
        fake_reader_factory(fake_reader), "SP500", DAY, sessions=[date(2026, 3, 9), DAY]
    )
    result = breadth_measures(inputs, config=CONFIG, prev_ad_line=0)
    assert result.coverage == pytest.approx(0.0)
    assert result.incomplete is True
    assert (result.advancing, result.declining, result.unchanged) == (0, 0, 0)


@pytest.mark.tc("support")
def test_members_without_history_in_a_notice_count_for_the_survivorship_warning() -> None:
    members = [_member("AAA", 11.0), _member("BBB", 9.0), _member("CCC", 10.0)]
    notice = Notice(
        NoticeCode.HISTORY_NOT_AVAILABLE, "no source has history", symbols=("AAA", "BBB")
    )
    inputs = BreadthInputs("SP500", DAY, tuple(members), (notice,), AS_OF)
    result = breadth_measures(inputs, config=CONFIG, prev_ad_line=0)
    bias = [n for n in result.notices if n.code == NoticeCode.SURVIVORSHIP_BIAS]
    assert len(bias) == 1
    assert "2 members have no bars from any source" in bias[0].text


@pytest.mark.tc("support")
def test_coverage_by_year_leaves_out_a_year_without_a_closed_session(
    clock: FakeClock, fake_reader: FakeMarketReader
) -> None:
    clock.set(datetime(2027, 1, 4, 15, 0, tzinfo=UTC))  # Monday 10:00 ET, before the first close
    fake_reader.add_member("SP500", "AAA", date(2024, 1, 2))
    fake_reader.add_bar("AAA", date(2026, 12, 31), 10)  # type: ignore[arg-type]
    rows = coverage_by_year(fake_reader_factory(fake_reader), "SP500", [2026, 2027])
    assert [r.year for r in rows] == [2026]
    assert rows[0].on == date(2026, 12, 31)
