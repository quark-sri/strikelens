"""Rate limit and retry (tasks T013; features/adapters.feature)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from strikelens.marketdata.adapters.ratelimit import RateLimiter, call_with_retry
from strikelens.marketdata.domain import SourceUnavailable
from tests.fakes import FakeClock

START = datetime(2026, 3, 10, 0, 0, tzinfo=UTC)


def make_limiter(limits: list[tuple[int, timedelta]]) -> tuple[RateLimiter, FakeClock]:
    clock = FakeClock(START)
    return RateLimiter(
        limits, clock=clock, sleep=lambda s: clock.advance(timedelta(seconds=s))
    ), clock


def max_in_window(grants: list[datetime], window: timedelta) -> int:
    return max(sum(1 for g in grants if t - window < g <= t) for t in grants)


@pytest.mark.tc("TC-053")
@pytest.mark.parametrize(
    ("statuses", "requests", "ok"),
    [([429] * 10, 5, False), ([429, 503, 200], 3, True)],
)
def test_retries_stop_after_the_limit(statuses: list[int], requests: int, ok: bool) -> None:
    sent: list[int] = []
    waits: list[float] = []

    def send() -> httpx.Response:
        status = statuses[len(sent)]
        sent.append(status)
        return httpx.Response(status, json={"ok": status == 200})

    call: Callable[[], httpx.Response] = lambda: call_with_retry(  # noqa: E731
        send, source="alpaca", max_retries=4, backoff_seconds=2, sleep=waits.append
    )
    if ok:
        assert call().json() == {"ok": True}
    else:
        with pytest.raises(SourceUnavailable):
            call()
        assert waits == [2, 4, 8, 16]
    assert len(sent) == requests


@pytest.mark.tc("TC-054")
def test_limiter_keeps_per_minute_limit() -> None:
    limiter, _ = make_limiter([(3, timedelta(minutes=1))])
    grants = [limiter.acquire() for _ in range(10)]
    assert grants[:3] == [START] * 3
    assert grants[3] >= START + timedelta(minutes=1)
    assert max_in_window(grants, timedelta(minutes=1)) <= 3


@pytest.mark.tc("TC-154")
def test_limiter_keeps_hourly_and_daily_limits() -> None:
    limiter, _ = make_limiter([(50, timedelta(hours=1)), (1000, timedelta(days=1))])
    grants = [limiter.acquire() for _ in range(1001)]
    assert grants[50] >= START + timedelta(hours=1)
    assert max_in_window(grants, timedelta(hours=1)) <= 50
    assert max_in_window(grants, timedelta(days=1)) <= 1000
    assert grants[1000] >= START + timedelta(days=1)
