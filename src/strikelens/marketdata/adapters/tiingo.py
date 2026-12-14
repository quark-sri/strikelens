"""Tiingo adapter (research R2, R3): raw daily bars, and dividends and splits as actions.

Tiingo is the fallback source and the cross-check source. Vendor field names stay here.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from strikelens.config.marketdata import TiingoConfig
from strikelens.core.clock import Clock
from strikelens.marketdata.adapters.http import VendorHttp, to_decimal
from strikelens.marketdata.domain import RawAction, RawBar, SourceFinding, SourceUnavailable
from strikelens.marketdata.ports import TradingCalendar

SOURCE = "tiingo"


def _split(factor: Decimal) -> tuple[int, int] | None:
    """``splitFactor`` 4 is a 4-for-1 split (1/4); 0.1 is a 1-for-10 reverse split (10/1)."""
    if factor <= 0 or factor == 1:
        return None
    if factor > 1 and factor == factor.to_integral_value():
        return 1, int(factor)
    inverse = 1 / factor
    if inverse == inverse.to_integral_value():
        return int(inverse), 1
    ratio = factor.as_integer_ratio()
    return ratio[1], ratio[0]


class TiingoAdapter:
    name = SOURCE

    def __init__(
        self, http: VendorHttp, config: TiingoConfig, *, clock: Clock, calendar: TradingCalendar
    ) -> None:
        self._http = http
        self._config = config
        self._clock = clock
        self._calendar = calendar
        self._findings: list[SourceFinding] = []

    def _rows(self, ticker: str, start: date, end: date) -> tuple[list[dict[str, Any]], datetime]:
        url = f"{self._config.base_url.rstrip('/')}/tiingo/daily/{ticker.lower()}/prices"
        try:
            rows = self._http.get_json(
                url, {"startDate": start.isoformat(), "endDate": end.isoformat()}
            )
        except SourceUnavailable as exc:
            if exc.reason == "HTTP 404":
                return [], self._clock.now()  # an unknown ticker gives no bar and no error
            raise
        return list(rows or []), self._clock.now()

    @staticmethod
    def _day(row: dict[str, Any]) -> date:
        return datetime.fromisoformat(str(row["date"]).replace("Z", "+00:00")).date()

    def daily_bars(self, tickers: Sequence[str], start: date, end: date) -> Iterator[RawBar]:
        now = self._clock.now()
        for ticker in tickers:
            rows, at = self._rows(ticker, start, end)
            for row in rows:
                day = self._day(row)
                if not start <= day <= end:
                    continue
                if self._calendar.is_session(day) and self._calendar.open_close_utc(day)[1] > now:
                    continue
                yield RawBar(
                    ticker=ticker.upper(),
                    session_date=day,
                    start_utc=None,
                    open=to_decimal(row["open"]),
                    high=to_decimal(row["high"]),
                    low=to_decimal(row["low"]),
                    close=to_decimal(row["close"]),
                    volume=int(row["volume"]),
                    source=SOURCE,
                    retrieved_at=at.astimezone(UTC),
                )

    def actions(self, tickers: Sequence[str], start: date, end: date) -> Iterator[RawAction]:
        for ticker in tickers:
            rows, at = self._rows(ticker, start, end)
            for row in rows:
                day = self._day(row)
                cash = to_decimal(row.get("divCash") or 0)
                if cash > 0:
                    yield RawAction(
                        ticker.upper(), "cash_dividend", day, SOURCE, at, cash_amount=cash
                    )
                ratio = _split(to_decimal(row.get("splitFactor") or 1))
                if ratio is not None:
                    kind = "split" if ratio[1] > ratio[0] else "reverse_split"
                    yield RawAction(
                        ticker.upper(),
                        kind,
                        day,
                        SOURCE,
                        at,
                        split_from=ratio[0],
                        split_to=ratio[1],
                    )

    def take_findings(self) -> list[SourceFinding]:
        out, self._findings = self._findings, []
        return out


__all__ = ["SOURCE", "TiingoAdapter"]
