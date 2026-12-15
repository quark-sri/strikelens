"""Build the real vendor adapters from configuration and secrets (only place with clients)."""

from __future__ import annotations

from datetime import timedelta

import httpx

from strikelens.config.marketdata import MarketDataConfig, Secrets
from strikelens.core.clock import Clock
from strikelens.marketdata.adapters.alpaca import AlpacaAdapter
from strikelens.marketdata.adapters.http import VendorHttp
from strikelens.marketdata.adapters.membership_change_list import ChangeListMembership
from strikelens.marketdata.adapters.membership_etf_holdings import EtfHoldingsMembership
from strikelens.marketdata.adapters.ratelimit import RateLimiter
from strikelens.marketdata.adapters.tiingo import TiingoAdapter
from strikelens.marketdata.ports import MembershipSource, TradingCalendar


def make_alpaca(
    config: MarketDataConfig, secrets: Secrets, clock: Clock, cal: TradingCalendar
) -> AlpacaAdapter:
    assert config.sources.alpaca is not None
    client = httpx.Client(
        headers={
            "APCA-API-KEY-ID": secrets.alpaca_key_id,
            "APCA-API-SECRET-KEY": secrets.alpaca_secret_key,
        }
    )
    limiter = RateLimiter(
        [(config.sources.alpaca.rate_limit_per_minute, timedelta(minutes=1))], clock=clock
    )
    return AlpacaAdapter(
        VendorHttp("alpaca", client, limiter, config.http),
        config.sources.alpaca,
        clock=clock,
        calendar=cal,
    )


def make_tiingo(
    config: MarketDataConfig, secrets: Secrets, clock: Clock, cal: TradingCalendar
) -> TiingoAdapter:
    assert config.sources.tiingo is not None
    t = config.sources.tiingo
    client = httpx.Client(headers={"Authorization": f"Token {secrets.tiingo_token}"})
    limiter = RateLimiter(
        [(t.rate_limit_per_hour, timedelta(hours=1)), (t.rate_limit_per_day, timedelta(days=1))],
        clock=clock,
    )
    return TiingoAdapter(
        VendorHttp("tiingo", client, limiter, config.http), t, clock=clock, calendar=cal
    )


def make_membership_sources(config: MarketDataConfig, clock: Clock) -> list[MembershipSource]:
    """One source for each configured index, with the parser from configuration (R6)."""
    out: list[MembershipSource] = []
    for index_code, item in config.membership.items():
        if item.parser == "etf_holdings_csv":
            out.append(EtfHoldingsMembership(index_code, item.source, clock=clock))
        else:
            out.append(ChangeListMembership(index_code, item.source, item.parser, clock=clock))
    return out
