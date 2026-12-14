"""Market data configuration (contracts/config.md, constitution III).

The system checks the configuration at start-up. When a value is not valid, it stops. The
error names the file, the field and the reason. Secrets come from the environment only.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

IndexCode = Literal["SP500", "NDX", "R1000"]
Percent = Annotated[float, Field(gt=0)]


class ConfigError(Exception):
    """A configuration value is not valid. The CLI exits with code 3."""

    def __init__(self, source: Path | str, field: str, reason: str) -> None:
        self.source = str(source)
        self.field = field
        self.reason = reason
        super().__init__(f"{self.source}: {field}: {reason}")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class StoreConfig(_Model):
    path: str = "data/marketdata.duckdb"


class HistoryConfig(_Model):
    daily_years: int = Field(10, ge=1, le=20)
    intraday_days: int = Field(90, ge=1)
    intraday_intervals: tuple[Literal["5m", "1h"], ...] = ("5m", "1h")


class RefreshConfig(_Model):
    recheck_sessions: int = Field(5, ge=0)


class UniverseConfig(_Model):
    indexes: tuple[IndexCode, ...] = ("SP500", "NDX", "R1000")
    etfs: tuple[str, ...] = ()
    watchlist: tuple[str, ...] = ()
    watchlist_max: int = Field(50, ge=0)

    @model_validator(mode="after")
    def _watchlist_size(self) -> UniverseConfig:
        if len(self.watchlist) > self.watchlist_max:
            raise _FieldError(
                "watchlist",
                f"has {len(self.watchlist)} symbols; the limit watchlist_max is "
                f"{self.watchlist_max}",
            )
        return self


class AlpacaConfig(_Model):
    base_url: str = "https://data.alpaca.markets"
    feed: Literal["sip", "iex"] = "sip"
    min_delay_minutes: int = Field(15, ge=0)
    rate_limit_per_minute: int = Field(180, gt=0)


class TiingoConfig(_Model):
    base_url: str = "https://api.tiingo.com"
    rate_limit_per_hour: int = Field(50, gt=0)
    rate_limit_per_day: int = Field(1000, gt=0)


class SourcesConfig(_Model):
    primary: Literal["alpaca", "tiingo"] = "alpaca"
    fallback: Literal["alpaca", "tiingo"] = "tiingo"
    alpaca: AlpacaConfig | None = None
    tiingo: TiingoConfig | None = None

    @model_validator(mode="after")
    def _distinct_sources(self) -> SourcesConfig:
        if self.primary == self.fallback:
            raise _FieldError("fallback", "must differ from sources.primary")
        for name in (self.primary, self.fallback):
            if getattr(self, name) is None:
                raise _FieldError(name, "the section is missing for a configured source")
        return self


class MembershipSourceConfig(_Model):
    method: Literal["change_list", "snapshots"]
    source: str
    parser: Literal["sp500_changes", "ndx_changes", "etf_holdings_csv"]
    refresh_every_days: int | None = Field(None, ge=1)
    min_members: int | None = Field(None, ge=1)
    max_members: int | None = Field(None, ge=1)


class CrossCheckConfig(_Model):
    sample: tuple[str, ...] = ()
    tolerance_pct: Percent = 0.5


class QualityConfig(_Model):
    stale_price_sessions: int = Field(5, ge=2)
    large_move_pct: Percent = 25
    large_move_confirm_tolerance_pct: Percent = 1.0
    cross_check: CrossCheckConfig = CrossCheckConfig()


class HttpConfig(_Model):
    timeout_seconds: float = Field(30, gt=0)
    max_retries: int = Field(4, ge=0)
    backoff_seconds: float = Field(2, ge=0)


class MarketDataConfig(_Model):
    version: Literal[1] = 1
    store: StoreConfig = StoreConfig()
    history: HistoryConfig = HistoryConfig()
    refresh: RefreshConfig = RefreshConfig()
    universe: UniverseConfig = UniverseConfig()
    sources: SourcesConfig = SourcesConfig(alpaca=AlpacaConfig(), tiingo=TiingoConfig())
    membership: dict[IndexCode, MembershipSourceConfig] = {}
    quality: QualityConfig = QualityConfig()
    http: HttpConfig = HttpConfig()
    extra_closures: tuple[date, ...] = ()

    @model_validator(mode="after")
    def _sample_fits_fallback_limit(self) -> MarketDataConfig:
        if self.sources.fallback == "tiingo" and self.sources.tiingo is not None:
            limit = self.sources.tiingo.rate_limit_per_day
            if len(self.quality.cross_check.sample) > limit:
                raise _FieldError(
                    "quality.cross_check.sample",
                    f"has {len(self.quality.cross_check.sample)} symbols; the fallback daily "
                    f"limit is {limit}",
                    absolute=True,
                )
        return self


class _FieldError(ValueError):
    """A rule failure that names its field (relative to the model, or absolute)."""

    def __init__(self, field: str, reason: str, *, absolute: bool = False) -> None:
        self.field = field
        self.reason = reason
        self.absolute = absolute
        super().__init__(reason)


def _first_error(exc: ValidationError) -> tuple[str, str]:
    err = exc.errors()[0]
    loc = ".".join(str(p) for p in err["loc"])
    ctx = err.get("ctx") or {}
    inner = ctx.get("error")
    if isinstance(inner, _FieldError):
        field = inner.field if inner.absolute or not loc else f"{loc}.{inner.field}"
        return field, inner.reason
    if err["type"] == "extra_forbidden":
        return loc, "the key is not allowed (unknown key)"
    if err["type"] == "greater_than":
        return loc, f"must be greater than {ctx.get('gt')}"
    return loc, err["msg"]


def parse_config(data: Mapping[str, Any], *, source: Path | str) -> MarketDataConfig:
    """Validate configuration data. ``source`` names the file in the error message."""
    try:
        return MarketDataConfig.model_validate(dict(data))
    except ValidationError as exc:
        field, reason = _first_error(exc)
        raise ConfigError(source, field, reason) from None


def load_config(path: Path) -> MarketDataConfig:
    """Read and validate the YAML configuration file. The file is only read."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(path, "(file)", f"cannot read the file: {exc.strerror}") from None
    except yaml.YAMLError as exc:
        raise ConfigError(path, "(file)", f"not valid YAML: {exc}") from None
    if not isinstance(data, Mapping):
        raise ConfigError(path, "(file)", "the file must hold a mapping")
    return parse_config(data, source=path)


def config_version(config: MarketDataConfig) -> str:
    """The SHA-256 hash of the validated configuration (FR-023). No time stamp."""
    text = json.dumps(config.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Secrets(_Model):
    alpaca_key_id: str
    alpaca_secret_key: str
    tiingo_token: str

    def __repr__(self) -> str:  # never show a secret value
        return "Secrets(***)"

    __str__ = __repr__


SECRET_VARS = {
    "alpaca_key_id": "ALPACA_API_KEY_ID",
    "alpaca_secret_key": "ALPACA_API_SECRET_KEY",
    "tiingo_token": "TIINGO_API_TOKEN",
}


def load_secrets(env: Mapping[str, str]) -> Secrets:
    """Read the secrets from the environment. The error names only the variable."""
    missing = [var for var in SECRET_VARS.values() if not env.get(var)]
    if missing:
        raise ConfigError("environment", ", ".join(missing), "the variable is not set")
    return Secrets(**{key: env[var] for key, var in SECRET_VARS.items()})
