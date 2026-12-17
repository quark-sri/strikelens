"""Tests of the spec 002 fakes (tasks T005): time-out rule, background effect, lock window."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from strikelens.marketintel.ports import CancelToken
from tests.fakes import FakeClock
from tests.marketintel.fakes import (
    BusyError,
    FakeSleeper,
    FakeStepRunner,
    FakeStoreLockHolder,
    StepScript,
)

pytestmark = [pytest.mark.tc("support"), pytest.mark.unit]

T0 = datetime(2026, 3, 10, 21, 30, tzinfo=UTC)


def _sec(n: float) -> timedelta:
    return timedelta(seconds=n)


def test_duration_over_timeout_times_out_and_skips_effect() -> None:
    clock = FakeClock(T0)
    hits: list[str] = []
    runner = FakeStepRunner(clock, {"s": StepScript(11, lambda: hits.append("x"))})
    result = runner.run("s", lambda _t: 1, timeout_seconds=10)
    assert result.outcome == "timed_out"
    assert hits == []
    assert clock.now() == T0 + _sec(10)
    assert [(e.name, e.outcome, e.start, e.end) for e in runner.log] == [
        ("s", "timed_out", T0, T0 + _sec(10))
    ]


def test_duration_equal_to_timeout_applies_effect() -> None:
    clock = FakeClock(T0)
    hits: list[str] = []
    runner = FakeStepRunner(clock, {"s": StepScript(10, lambda: hits.append("x"), "failed")})
    result = runner.run("s", lambda _t: 1, timeout_seconds=10)
    assert result.outcome == "failed"
    assert hits == ["x"]
    assert clock.now() == T0 + _sec(10)


def test_background_effect_runs_when_sleeper_reaches_due_time() -> None:
    clock = FakeClock(T0)
    sleeper = FakeSleeper(clock)
    hits: list[datetime] = []
    scripts = {"a": StepScript(60, lambda: hits.append(clock.now()))}
    runner = FakeStepRunner(clock, scripts, timeline=sleeper.timeline)
    runner.start_background("a", lambda _t: None, timeout_seconds=120)
    sleeper.sleep(30)
    assert hits == []
    sleeper.sleep(30)
    assert hits == [T0 + _sec(60)]
    sleeper.sleep(30)
    assert len(hits) == 1
    assert sleeper.sleeps == [30, 30, 30]
    assert [(e.name, e.outcome) for e in runner.log] == [("a", "ok")]


def test_background_over_timeout_is_recorded_and_never_applied() -> None:
    clock = FakeClock(T0)
    sleeper = FakeSleeper(clock)
    hits: list[str] = []
    runner = FakeStepRunner(
        clock, {"a": StepScript(100, lambda: hits.append("x"))}, timeline=sleeper.timeline
    )
    runner.start_background("a", lambda _t: None, timeout_seconds=50)
    assert runner.log == []  # the clock has not reached start + time-out
    sleeper.sleep(49)
    assert runner.log == []
    sleeper.sleep(151)
    assert hits == []
    assert [(e.outcome, e.end) for e in runner.log] == [("timed_out", T0 + _sec(50))]


def test_runner_run_applies_due_background_items() -> None:
    clock = FakeClock(T0)
    hits: list[datetime] = []
    runner = FakeStepRunner(
        clock,
        {"a": StepScript(5, lambda: hits.append(clock.now())), "b": StepScript(10)},
    )
    runner.start_background("a", lambda _t: None, timeout_seconds=60)
    runner.run("b", lambda _t: None, timeout_seconds=60)
    assert hits == [T0 + _sec(10)]  # applied when run moved the clock
    assert [e.name for e in runner.log] == ["a", "b"]


def test_pass_through_runs_the_real_step_and_the_hook() -> None:
    clock = FakeClock(T0)
    seen: list[str] = []
    tokens: list[CancelToken] = []

    def step(token: CancelToken) -> int:
        tokens.append(token)
        return 7

    def boom(_token: CancelToken) -> int:
        raise ValueError("bad input")

    runner = FakeStepRunner(clock, after_step=seen.append)
    ok = runner.run("p", step, timeout_seconds=5)
    bad = runner.run("q", boom, timeout_seconds=5)
    assert (ok.outcome, ok.value) == ("ok", 7)
    assert not tokens[0].cancelled
    assert (bad.outcome, bad.error) == ("failed", "bad input")
    assert seen == ["p", "q"]
    assert clock.now() == T0


def test_lock_window_includes_start_and_excludes_end() -> None:
    clock = FakeClock(T0)
    holder = FakeStoreLockHolder(clock)
    holder.hold(T0 + _sec(10), 5)
    holder.check()  # before the window
    clock.set(T0 + _sec(10))
    with pytest.raises(BusyError):
        holder.check()
    clock.set(T0 + _sec(14))
    with pytest.raises(BusyError):
        holder.check()
    clock.set(T0 + _sec(15))
    holder.check()  # the end is outside
    assert holder.refused == 2


def test_lock_holder_uses_the_given_error_class() -> None:
    class Busy(Exception):
        pass

    clock = FakeClock(T0)
    holder = FakeStoreLockHolder(clock, error=Busy)
    holder.hold(T0, 1)
    with pytest.raises(Busy):
        holder.check()


def test_fake_reader_filters_as_of_and_counts_opens() -> None:
    from datetime import date
    from decimal import Decimal

    from strikelens.marketdata.api import Adjustment
    from tests.fakes import FakeCalendar
    from tests.marketintel.builders import members, uptrend_benchmark
    from tests.marketintel.fakes import FakeMarketReader, fake_reader_factory, reader_counter

    clock = FakeClock(T0)
    reader = FakeMarketReader(FakeCalendar.regular(date(2025, 1, 1), date(2026, 12, 31)), clock)
    days = uptrend_benchmark(reader, "SPY", sessions=5)
    members(reader, "SP500", ["AAA", "BBB"], date(2026, 1, 1))
    factory = fake_reader_factory(reader)
    with factory() as r:
        full = r.get_daily_bars(["SPY"], days[0], days[-1], adjustment=Adjustment.RAW)
        early = r.get_daily_bars(
            ["SPY"],
            days[0],
            days[-1],
            adjustment=Adjustment.RAW,
            as_of=reader.session_open_close(days[1])[1],
        )
        assert r.get_index_members("SP500", days[-1]).symbols == ("AAA", "BBB")
    assert len(full.bars) == 5 and full.bars[-1].close == Decimal("102.0")
    assert [b.session_date for b in early.bars] == days[:2]
    counter = reader_counter(factory)
    assert (counter.opens, counter.closes) == (1, 1)
