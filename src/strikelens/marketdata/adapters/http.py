"""Shared HTTP code of the vendor adapters: rate limit, retry and exact decimal parsing."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping
from decimal import Decimal
from typing import Any

import httpx

from strikelens.config.marketdata import HttpConfig
from strikelens.marketdata.adapters.ratelimit import RateLimiter, call_with_retry


class VendorHttp:
    """One vendor connection. Each request waits for the rate limiter and retries on 429/5xx."""

    def __init__(
        self,
        source: str,
        client: httpx.Client,
        limiter: RateLimiter,
        http: HttpConfig,
        *,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.source = source
        self.client = client
        self.limiter = limiter
        self.http = http
        self.sleep = sleep

    def get(self, url: str, params: Mapping[str, Any] | None = None) -> httpx.Response:
        def send() -> httpx.Response:
            self.limiter.acquire()
            return self.client.get(
                url, params=dict(params or {}), timeout=self.http.timeout_seconds
            )

        return call_with_retry(
            send,
            source=self.source,
            max_retries=self.http.max_retries,
            backoff_seconds=self.http.backoff_seconds,
            sleep=self.sleep,
        )

    def get_json(self, url: str, params: Mapping[str, Any] | None = None) -> Any:
        """Parse numbers as exact ``Decimal`` values from the vendor text (FR-006a)."""
        return json.loads(self.get(url, params).text, parse_float=Decimal)


def to_decimal(value: Any) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))
