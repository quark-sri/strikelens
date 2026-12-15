"""Build the store, the calendar and the vendor sources for one CLI call."""

from __future__ import annotations

from dataclasses import dataclass

from strikelens.calendar.xnys import XnysCalendar
from strikelens.config.marketdata import MarketDataConfig, load_secrets
from strikelens.core.clock import Clock
from strikelens.marketdata.adapters.alpaca import AlpacaAdapter
from strikelens.marketdata.adapters.factory import make_alpaca, make_tiingo
from strikelens.marketdata.adapters.tiingo import TiingoAdapter
from strikelens.marketdata.ports import (
    AssetSource,
    CorporateActionSource,
    DailyBarSource,
    IntradayBarSource,
    TradingCalendar,
)


@dataclass
class Sources:
    primary: DailyBarSource
    fallback: DailyBarSource | None
    actions: CorporateActionSource | None
    fallback_actions: CorporateActionSource | None
    assets: AssetSource | None
    intraday: IntradayBarSource | None


def real_sources(
    config: MarketDataConfig, env: dict[str, str], clock: Clock, calendar: TradingCalendar
) -> Sources:
    """The configured vendors. A missing secret raises ``ConfigError`` (exit 3)."""
    secrets = load_secrets(env)
    alpaca = make_alpaca(config, secrets, clock, calendar)
    tiingo = make_tiingo(config, secrets, clock, calendar)
    made: dict[str, AlpacaAdapter | TiingoAdapter] = {"alpaca": alpaca, "tiingo": tiingo}
    primary = made[config.sources.primary]
    fallback = made[config.sources.fallback]
    return Sources(
        primary=primary,
        fallback=fallback,
        actions=primary,
        fallback_actions=fallback,
        assets=alpaca,
        intraday=alpaca,
    )


def calendar_for(config: MarketDataConfig) -> TradingCalendar:
    return XnysCalendar(config.extra_closures)


__all__ = ["Sources", "calendar_for", "real_sources"]
