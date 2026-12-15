"""Rate limits and retries for vendor HTTP calls (FR-021, research R10).

The limiter keeps a log of grants. A grant is allowed only when each limit has room in its
sliding window, so no window of the vendor's length gets more requests than it allows.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta

import httpx

from strikelens.core.clock import Clock
from strikelens.marketdata.domain import SourceUnavailable

RETRY_STATUS = {429, 500, 502, 503, 504}


class RateLimiter:
    def __init__(
        self,
        limits: Sequence[tuple[int, timedelta]],
        *,
        clock: Clock,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not limits or any(n <= 0 for n, _ in limits):
            raise ValueError("each rate limit needs a count greater than 0")
        self._limits = list(limits)
        self._clock = clock
        self._sleep = sleep
        longest = max(period for _, period in self._limits)
        self._longest = longest
        self._grants: deque[datetime] = deque()

    def _wait_needed(self, now: datetime) -> timedelta:
        wait = timedelta(0)
        for count, period in self._limits:
            in_window = [g for g in self._grants if g > now - period]
            if len(in_window) >= count:
                # The window has room when the oldest grant that blocks it leaves the window.
                blocking = in_window[len(in_window) - count]
                wait = max(wait, blocking + period - now)
        return wait

    def acquire(self) -> datetime:
        """Wait until a request is allowed. Return the time of the grant."""
        while True:
            now = self._clock.now()
            while self._grants and self._grants[0] <= now - self._longest:
                self._grants.popleft()
            wait = self._wait_needed(now)
            if wait <= timedelta(0):
                self._grants.append(now)
                return now
            self._sleep(wait.total_seconds())


def call_with_retry(
    send: Callable[[], httpx.Response],
    *,
    source: str,
    max_retries: int,
    backoff_seconds: float,
    sleep: Callable[[float], None] = time.sleep,
) -> httpx.Response:
    """Send a request. Retry HTTP 429, 5xx and transport errors with back-off.

    After ``max_retries`` retries, raise ``SourceUnavailable`` (vendor-ports rule 5).
    """
    attempt = 0
    while True:
        reason: str
        try:
            response = send()
        except httpx.TransportError as exc:
            reason = f"transport error: {type(exc).__name__}"
        else:
            if response.status_code not in RETRY_STATUS:
                if response.is_error:
                    raise SourceUnavailable(source, f"HTTP {response.status_code}")
                return response
            reason = f"HTTP {response.status_code}"
        if attempt >= max_retries:
            raise SourceUnavailable(source, f"{reason} after {max_retries} retries")
        sleep(backoff_seconds * (2**attempt))
        attempt += 1
