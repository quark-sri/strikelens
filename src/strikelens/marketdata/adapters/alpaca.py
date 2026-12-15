"""Alpaca adapter (contracts/vendor-ports.md): raw daily and intraday bars, assets, actions.

Vendor field names stay in this file (constitution VII).
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from strikelens.config.marketdata import AlpacaConfig
from strikelens.core.clock import Clock
from strikelens.core.timeutil import EASTERN
from strikelens.marketdata.adapters.http import VendorHttp, to_decimal
from strikelens.marketdata.domain import RawAction, RawAsset, RawBar, SourceFinding
from strikelens.marketdata.ports import TradingCalendar
from strikelens.marketdata.quality.checks import REASONS

SOURCE = "alpaca"
TRADING_BASE_URL = "https://paper-api.alpaca.markets"  # the assets list is on the trading API
ACTION_TYPES = (
    "forward_split,reverse_split,cash_dividend,spin_off,name_change,cash_merger,stock_merger"
)
BATCH = 100  # symbols in one request


def _rfc3339(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_time(text: str) -> datetime | None:
    """Return an aware UTC time, or None when the text has no time zone (adapter rule 3)."""
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        return None
    return moment.astimezone(UTC)


def _int_ratio(value: Any) -> int | None:
    number = to_decimal(value)
    return int(number) if number > 0 and number == number.to_integral_value() else None


class AlpacaAdapter:
    name = SOURCE

    def __init__(
        self,
        http: VendorHttp,
        config: AlpacaConfig,
        *,
        clock: Clock,
        calendar: TradingCalendar,
        trading_base_url: str = TRADING_BASE_URL,
    ) -> None:
        self._http = http
        self._config = config
        self._clock = clock
        self._calendar = calendar
        self._trading_base_url = trading_base_url.rstrip("/")
        self._findings: list[SourceFinding] = []

    # --- bars ---------------------------------------------------------------------------------

    def _end_param(self, end: date, now: datetime) -> datetime:
        """The request end: the end day, and never later than ``now - min_delay`` (FR-019a)."""
        end_of_day = datetime.combine(end + timedelta(days=1), time(0), EASTERN).astimezone(UTC)
        return min(end_of_day, now - timedelta(minutes=self._config.min_delay_minutes))

    def _pages(self, url: str, params: dict[str, Any], key: str) -> Iterator[dict[str, Any]]:
        token: str | None = None
        while True:
            page = dict(params)
            if token:
                page["page_token"] = token
            body = self._http.get_json(url, page)
            yield body.get(key) or {}
            token = body.get("next_page_token")
            if not token:
                return

    def _bars(
        self, tickers: Sequence[str], start: datetime, end: datetime, timeframe: str
    ) -> Iterator[tuple[str, dict[str, Any], datetime]]:
        url = f"{self._config.base_url.rstrip('/')}/v2/stocks/bars"
        for i in range(0, len(tickers), BATCH):
            params = {
                "symbols": ",".join(t.upper() for t in tickers[i : i + BATCH]),
                "timeframe": timeframe,
                "start": _rfc3339(start),
                "end": _rfc3339(end),
                "adjustment": "raw",
                "feed": self._config.feed,
                "limit": 10000,
            }
            for page in self._pages(url, params, "bars"):
                retrieved_at = self._clock.now()
                for ticker, rows in sorted(page.items()):
                    for row in rows:
                        yield ticker, row, retrieved_at

    def _finding_naive(self, ticker: str, row: dict[str, Any], at: datetime) -> None:
        self._findings.append(
            SourceFinding(
                ticker=ticker,
                check_name="missing_timezone",
                reason=REASONS["missing_timezone"],
                values={"t": str(row.get("t"))},
                source=SOURCE,
                retrieved_at=at,
            )
        )

    def _raw_bar(
        self,
        ticker: str,
        row: dict[str, Any],
        at: datetime,
        day: date | None,
        start: datetime | None,
    ) -> RawBar:
        return RawBar(
            ticker=ticker,
            session_date=day,
            start_utc=start,
            open=to_decimal(row["o"]),
            high=to_decimal(row["h"]),
            low=to_decimal(row["l"]),
            close=to_decimal(row["c"]),
            volume=int(row["v"]),
            source=SOURCE,
            retrieved_at=at,
        )

    def daily_bars(self, tickers: Sequence[str], start: date, end: date) -> Iterator[RawBar]:
        if not tickers:
            return
        now = self._clock.now()
        start_utc = datetime.combine(start, time(0), EASTERN).astimezone(UTC)
        for ticker, row, at in self._bars(tickers, start_utc, self._end_param(end, now), "1Day"):
            moment = _parse_time(str(row["t"]))
            if moment is None:
                self._finding_naive(ticker, row, at)
                continue
            day = moment.astimezone(EASTERN).date()
            if not start <= day <= end:
                continue
            if self._calendar.is_session(day) and self._calendar.open_close_utc(day)[1] > now:
                continue  # the session is not complete (adapter rule 4)
            yield self._raw_bar(ticker, row, at, day, None)

    def intraday_bars(
        self, tickers: Sequence[str], start_utc: datetime, end_utc: datetime, interval: str
    ) -> Iterator[RawBar]:
        timeframe = {"5m": "5Min", "1h": "1Hour"}[interval]
        now = self._clock.now()
        end = min(end_utc, now - timedelta(minutes=self._config.min_delay_minutes))
        length = timedelta(minutes=5) if interval == "5m" else timedelta(hours=1)
        for ticker, row, at in self._bars(tickers, start_utc, end, timeframe):
            moment = _parse_time(str(row["t"]))
            if moment is None:
                self._finding_naive(ticker, row, at)
                continue
            if moment + length > now:
                continue  # the bar is not complete
            yield self._raw_bar(ticker, row, at, None, moment)

    def take_findings(self) -> list[SourceFinding]:
        out, self._findings = self._findings, []
        return out

    # --- assets -------------------------------------------------------------------------------

    def assets(self) -> Iterator[RawAsset]:
        url = f"{self._trading_base_url}/v2/assets"
        rows = self._http.get_json(url, {"asset_class": "us_equity"})
        at = self._clock.now()
        for row in rows:
            if row.get("class") not in (None, "us_equity"):
                continue
            name = str(row.get("name") or row["symbol"])
            is_etf = "ETF" in name.upper()  # the backfill also marks each configured ETF
            yield RawAsset(
                ticker=str(row["symbol"]).upper(),
                name=name,
                security_type="etf" if is_etf else "stock",
                exchange=str(row.get("exchange") or ""),
                external_id=str(row["id"]),
                active=row.get("status") == "active",
                source=SOURCE,
                retrieved_at=at,
            )

    # --- corporate actions --------------------------------------------------------------------

    def actions(self, tickers: Sequence[str], start: date, end: date) -> Iterator[RawAction]:
        if not tickers:
            return
        url = f"{self._config.base_url.rstrip('/')}/v1/corporate-actions"
        for i in range(0, len(tickers), BATCH):
            params = {
                "symbols": ",".join(t.upper() for t in tickers[i : i + BATCH]),
                "types": ACTION_TYPES,
                "start": start.isoformat(),
                "end": end.isoformat(),
                "limit": 1000,
            }
            for page in self._pages(url, params, "corporate_actions"):
                at = self._clock.now()
                for group, rows in sorted(page.items()):
                    for row in rows:
                        action = self._action(group, row, at)
                        if action is not None and start <= action.ex_date <= end:
                            yield action

    def _action(self, group: str, row: dict[str, Any], at: datetime) -> RawAction | None:
        def day(key: str) -> date | None:
            value = row.get(key)
            return date.fromisoformat(str(value)) if value else None

        announced = day("declaration_date")
        if group in ("forward_splits", "reverse_splits"):
            ex = day("ex_date")
            if ex is None:
                return None
            return RawAction(
                ticker=str(row["symbol"]).upper(),
                action_type="split" if group == "forward_splits" else "reverse_split",
                ex_date=ex,
                source=SOURCE,
                retrieved_at=at,
                split_from=_int_ratio(row["old_rate"]),
                split_to=_int_ratio(row["new_rate"]),
                announced_on=announced,
            )
        if group == "cash_dividends":
            ex = day("ex_date")
            if ex is None:
                return None
            amount = to_decimal(row["rate"])
            return RawAction(
                ticker=str(row["symbol"]).upper(),
                action_type="special_dividend" if row.get("special") else "cash_dividend",
                ex_date=ex,
                source=SOURCE,
                retrieved_at=at,
                cash_amount=amount if amount > 0 else None,
                announced_on=announced,
            )
        if group == "spin_offs":
            ex = day("ex_date")
            if ex is None:
                return None
            return RawAction(
                ticker=str(row["source_symbol"]).upper(),
                action_type="spin_off",
                ex_date=ex,
                source=SOURCE,
                retrieved_at=at,
                split_from=_int_ratio(row["source_rate"]) if row.get("source_rate") else None,
                split_to=_int_ratio(row["new_rate"]) if row.get("new_rate") else None,
                related_ticker=str(row.get("new_symbol") or "").upper() or None,
            )
        if group == "name_changes":
            ex = day("process_date")
            if ex is None:
                return None
            return RawAction(
                ticker=str(row["old_symbol"]).upper(),
                action_type="ticker_change",
                ex_date=ex,
                source=SOURCE,
                retrieved_at=at,
                related_ticker=str(row["new_symbol"]).upper(),
            )
        if group in ("cash_mergers", "stock_mergers"):
            ex = day("effective_date")
            if ex is None:
                return None
            return RawAction(
                ticker=str(row["acquiree_symbol"]).upper(),
                action_type="merger",
                ex_date=ex,
                source=SOURCE,
                retrieved_at=at,
                related_ticker=str(row.get("acquirer_symbol") or "").upper() or None,
            )
        return None
