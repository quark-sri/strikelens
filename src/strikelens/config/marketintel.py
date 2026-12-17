"""Market intelligence configuration (specs/002 contracts/config.md, constitution III).

The system checks both files at start-up. When a value is not valid, it stops. The error names
the file, the field and the reason: ``<file>: <field>: <reason>``. The CLI exits with code 3.
The defaults are the spec table "Default limits".
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
from collections.abc import Collection, Mapping
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from pydantic import field_validator as _field_validator

from strikelens.core.errors import ConfigError

INTEL_CONFIG_ENV = "STRIKELENS_INTEL_CONFIG"
DEFAULT_INTEL_CONFIG = Path("config/marketintel.yaml")
FED_CALENDAR_NAME = "fed_calendar.yaml"

IndexCode = Literal["SP500", "NDX", "R1000"]
Window = Annotated[int, Field(ge=1)]
Percent = Annotated[float, Field(ge=0, le=100)]
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_WEIGHT_TOLERANCE = 1e-9

# The fields that change a result. Other fields do not change the configuration version.
_RESULT_FIELDS = (
    "benchmark",
    "breadth_indexes",
    "sectors",
    "industries",
    "cross_asset",
    "regime",
    "breadth",
    "rotation",
    "cross_asset_periods",
    "posture",
    "sentiment",
)


class _FieldError(ValueError):
    """A rule failure that names its field (relative to the model, or absolute)."""

    def __init__(self, field: str, reason: str, *, absolute: bool = False) -> None:
        self.field = field
        self.reason = reason
        self.absolute = absolute
        super().__init__(reason)


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _clock_time(value: str, field: str) -> str:
    if not _TIME_RE.match(value):
        raise _FieldError(field, "must be a time as HH:MM")
    return value


class StoreConfig(_Model):
    path: str = "data/marketintel.duckdb"


class AssetRef(_Model):
    """A cross-asset item: exactly one of an ETF or a macro series."""

    etf: str | None = None
    series: str | None = None

    @model_validator(mode="after")
    def _one_source(self) -> AssetRef:
        if (self.etf is None) == (self.series is None):
            raise ValueError("must have exactly one of etf or series")
        return self


class CreditStressConfig(_Model):
    numerator: str = "HYG"
    denominator: str = "IEF"


class CrossAssetConfig(_Model):
    dollar: AssetRef = AssetRef(series="DTWEXBGS")
    bonds: AssetRef = AssetRef(etf="TLT")
    gold: AssetRef = AssetRef(etf="GLD")
    oil: AssetRef = AssetRef(series="DCOILWTICO")
    credit_stress: CreditStressConfig = CreditStressConfig()


class RegimeConfig(_Model):
    sma_short: Window = 50
    sma_long: Window = 200
    slope_sessions: Window = 20
    rv_sessions: Window = 20
    vol_percentile_window: Window = 756
    vol_low_pct: Percent = 25
    vol_high_pct: Percent = 75
    use_vix: bool = True
    confirm_sessions: Window = 3

    @model_validator(mode="after")
    def _limits_order(self) -> RegimeConfig:
        if not self.vol_low_pct < self.vol_high_pct:
            raise _FieldError("vol_low_pct", "must be below vol_high_pct")
        return self


class BreadthConfig(_Model):
    sma: tuple[Window, ...] = (20, 50, 200)
    high_low_window: Window = 252
    coverage_min_pct: Percent = 95


class RotationConfig(_Model):
    periods: dict[Window, float] = {21: 0.40, 63: 0.20, 126: 0.20, 252: 0.20}
    momentum_sessions: Window = 10
    rank_change_sessions: Window = 5

    @model_validator(mode="after")
    def _weights(self) -> RotationConfig:
        if any(weight <= 0 for weight in self.periods.values()):
            raise _FieldError("periods", "each weight must be above 0")
        if abs(sum(self.periods.values()) - 1.0) > _WEIGHT_TOLERANCE:
            raise _FieldError("periods", "the weights must sum to 1.0")
        return self


class PostureConfig(_Model):
    breadth_index: IndexCode = "SP500"
    breadth_on_pct: Percent = 60
    breadth_off_pct: Percent = 40
    risk_on_total: int = 2
    risk_off_total: int = -2
    min_inputs: int = 3

    @_field_validator("risk_on_total")
    @classmethod
    def _on_positive(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("must be above 0")
        return value

    @_field_validator("risk_off_total")
    @classmethod
    def _off_negative(cls, value: int) -> int:
        if value >= 0:
            raise ValueError("must be below 0")
        return value

    @_field_validator("min_inputs")
    @classmethod
    def _inputs_range(cls, value: int) -> int:
        if not 1 <= value <= 5:
            raise ValueError("must be from 1 to 5")
        return value


class SentimentConfig(_Model):
    percentile_window: Window = 252
    pc_ma: Window = 10
    fear_pct: Percent = 90
    greed_pct: Percent = 10
    min_history: Window = 126

    @model_validator(mode="after")
    def _limits_order(self) -> SentimentConfig:
        if not self.greed_pct < self.fear_pct:
            raise _FieldError("greed_pct", "must be below fear_pct")
        return self


class MacroSeriesConfig(_Model):
    id: str
    release_time: str | None = None

    @_field_validator("release_time")
    @classmethod
    def _time(cls, value: str | None) -> str | None:
        if value is not None and not _TIME_RE.match(value):
            raise ValueError("must be a time as HH:MM (Eastern time) or null")
        return value


def _default_series() -> tuple[MacroSeriesConfig, ...]:
    times = {"CPIAUCSL": "08:30", "CPILFESL": "08:30", "PCEPILFE": "08:30"}
    ids = [*("DGS3MO", "DGS2", "DGS10", "DFF", "CPIAUCSL", "CPILFESL", "PCEPILFE")]
    ids += ["DCOILWTICO", "DTWEXBGS", "VIXCLS"]
    return tuple(MacroSeriesConfig(id=i, release_time=times.get(i)) for i in ids)


class MacroConfig(_Model):
    series: tuple[MacroSeriesConfig, ...] = _default_series()
    spreads: tuple[tuple[str, str], ...] = (("DGS10", "DGS2"), ("DGS10", "DGS3MO"))
    inversion_confirm_sessions: Window = 5


class BriefConfig(_Model):
    minutes_before_open: Window = 90
    wait_minutes: Annotated[int, Field(ge=0)] = 30
    events_sessions: Window = 5
    max_words: Window = 800
    max_section_lines: Window = 10
    output_dir: str = "reports/briefs"


class TimeoutConfig(_Model):
    marketdata_refresh: Window = 30
    sources_refresh: Window = 10
    analysis: Window = 60
    brief: Window = 5


class ScheduleConfig(_Model):
    check_seconds: Window = 60
    timeout_minutes: TimeoutConfig = TimeoutConfig()
    busy_retry_seconds: tuple[Annotated[float, Field(ge=0)], ...] = (1, 2, 4, 8)


class FredConfig(_Model):
    base_url: str = "https://api.stlouisfed.org/fred"
    requests_per_minute: Window = 100


class CboeVixConfig(_Model):
    base_url: str = "https://cdn.cboe.com/api/global/us_indices/daily_prices"


class SourcesConfig(_Model):
    fred: FredConfig = FredConfig()
    cboe_vix: CboeVixConfig = CboeVixConfig()


class ViewConfig(_Model):
    """The local view (FR-067, decision Q31). It does not change the configuration version."""

    host: str = "127.0.0.1"
    port: int = 8502

    @_field_validator("host")
    @classmethod
    def _host(cls, value: str) -> str:
        if value != "localhost":
            try:
                ipaddress.ip_address(value)
            except ValueError:
                raise ValueError("must be an IPv4 address, an IPv6 address or localhost") from None
        return value

    @_field_validator("port")
    @classmethod
    def _port(cls, value: int) -> int:
        if not 1 <= value <= 65535:
            raise ValueError("must be from 1 to 65535")
        return value


class MarketIntelConfig(_Model):
    version: Literal[1] = 1
    store: StoreConfig = StoreConfig()
    benchmark: str = "SPY"
    breadth_indexes: tuple[IndexCode, ...] = ("SP500", "NDX")
    sectors: tuple[str, ...] = (
        *("XLB", "XLC", "XLE", "XLF", "XLI", "XLK"),
        *("XLP", "XLRE", "XLU", "XLV", "XLY"),
    )
    industries: tuple[str, ...] = ("SMH", "XBI", "KRE", "XHB", "XOP", "ITB", "IYT")
    cross_asset: CrossAssetConfig = CrossAssetConfig()
    regime: RegimeConfig = RegimeConfig()
    breadth: BreadthConfig = BreadthConfig()
    rotation: RotationConfig = RotationConfig()
    cross_asset_periods: tuple[Window, ...] = (21, 63)
    posture: PostureConfig = PostureConfig()
    sentiment: SentimentConfig = SentimentConfig()
    macro: MacroConfig = MacroConfig()
    brief: BriefConfig = BriefConfig()
    schedule: ScheduleConfig = ScheduleConfig()
    sources: SourcesConfig = SourcesConfig()
    view: ViewConfig = ViewConfig()

    @model_validator(mode="after")
    def _series_known(self) -> MarketIntelConfig:
        known = {item.id for item in self.macro.series}
        for name in ("dollar", "bonds", "gold", "oil"):
            series = getattr(self.cross_asset, name).series
            if series is not None and series not in known:
                raise _FieldError(
                    f"cross_asset.{name}.series",
                    f"{series} is not in macro.series",
                    absolute=True,
                )
        return self


class FedMeeting(_Model):
    start: date
    end: date
    statement_time: str = "14:00"
    scheduled: bool = True

    @_field_validator("statement_time")
    @classmethod
    def _time(cls, value: str) -> str:
        if not _TIME_RE.match(value):
            raise ValueError("must be a time as HH:MM (Eastern time)")
        return value

    @model_validator(mode="after")
    def _order(self) -> FedMeeting:
        if self.end < self.start:
            raise _FieldError("end", "must be on or after start")
        return self


class FedCalendar(_Model):
    meetings: tuple[FedMeeting, ...] = ()


def _first_error(exc: ValidationError) -> tuple[str, str]:
    err = exc.errors()[0]
    loc = ".".join(str(p) for p in err["loc"])
    ctx = err.get("ctx") or {}
    inner = ctx.get("error")
    if isinstance(inner, _FieldError):
        field = inner.field if inner.absolute or not loc else f"{loc}.{inner.field}"
        return field, inner.reason
    if isinstance(inner, ValueError):
        return loc, str(inner)
    if err["type"] == "extra_forbidden":
        return loc, "the key is not allowed (unknown key)"
    if err["type"] == "greater_than_equal":
        return loc, f"must be at least {ctx.get('ge')}"
    if err["type"] == "less_than_equal":
        return loc, f"must be at most {ctx.get('le')}"
    return loc, err["msg"]


def _check_universe(
    config: MarketIntelConfig, universe: Collection[str], source: Path | str
) -> None:
    """Each ticker must be in the spec 001 universe."""
    known = set(universe)
    checks: list[tuple[str, str | None]] = [("benchmark", config.benchmark)]
    checks += [("sectors", t) for t in config.sectors]
    checks += [("industries", t) for t in config.industries]
    for name in ("dollar", "bonds", "gold", "oil"):
        checks.append((f"cross_asset.{name}.etf", getattr(config.cross_asset, name).etf))
    checks.append(
        ("cross_asset.credit_stress.numerator", config.cross_asset.credit_stress.numerator)
    )
    checks.append(
        ("cross_asset.credit_stress.denominator", config.cross_asset.credit_stress.denominator)
    )
    for field, ticker in checks:
        if ticker is not None and ticker not in known:
            raise ConfigError(source, field, f"{ticker} is not in the universe")


def parse_config(
    data: Mapping[str, Any],
    *,
    source: Path | str,
    universe: Collection[str] | None = None,
) -> MarketIntelConfig:
    """Validate configuration data. ``source`` names the file in the error message.

    When ``universe`` is given, each ticker must be in it (the spec 001 universe).
    """
    try:
        config = MarketIntelConfig.model_validate(dict(data))
    except ValidationError as exc:
        field, reason = _first_error(exc)
        raise ConfigError(source, field, reason) from None
    if universe is not None:
        _check_universe(config, universe, source)
    return config


def _read_mapping(path: Path) -> Mapping[str, Any]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(path, "(file)", f"cannot read the file: {exc.strerror}") from None
    except yaml.YAMLError as exc:
        raise ConfigError(path, "(file)", f"not valid YAML: {exc}") from None
    if not isinstance(data, Mapping):
        raise ConfigError(path, "(file)", "the file must hold a mapping")
    return data


def intel_config_path(env: Mapping[str, str]) -> Path:
    """The path of ``marketintel.yaml``: the variable STRIKELENS_INTEL_CONFIG or the default."""
    value = env.get(INTEL_CONFIG_ENV)
    return Path(value) if value else DEFAULT_INTEL_CONFIG


def fed_calendar_path(config_path: Path) -> Path:
    """The Fed calendar file lies next to the configuration file."""
    return config_path.with_name(FED_CALENDAR_NAME)


def load_config(path: Path, *, universe: Collection[str] | None = None) -> MarketIntelConfig:
    """Read and validate ``marketintel.yaml``. The file is only read."""
    return parse_config(_read_mapping(path), source=path, universe=universe)


def parse_fed_calendar(data: Mapping[str, Any], *, source: Path | str) -> FedCalendar:
    """Validate the Fed calendar data. A date in the past is allowed."""
    try:
        return FedCalendar.model_validate(dict(data))
    except ValidationError as exc:
        field, reason = _first_error(exc)
        raise ConfigError(source, field, reason) from None


def load_fed_calendar(path: Path) -> FedCalendar:
    """Read and validate ``fed_calendar.yaml``. The file is only read."""
    return parse_fed_calendar(_read_mapping(path), source=path)


def config_version(config: MarketIntelConfig) -> str:
    """The SHA-256 hash of the result fields only (contracts/config.md). No time stamp.

    The store, brief, schedule and sources sections, the release times and the Fed calendar
    do not change it.
    """
    full = config.model_dump(mode="json")
    result: dict[str, Any] = {name: full[name] for name in _RESULT_FIELDS}
    # The order of these lists does not change a result: sort them.
    for name in ("breadth_indexes", "sectors", "industries", "cross_asset_periods"):
        result[name] = sorted(result[name])
    result["breadth"] = {**result["breadth"], "sma": sorted(result["breadth"]["sma"])}
    macro = full["macro"]
    result["macro"] = {
        "series": sorted(item["id"] for item in macro["series"]),
        "spreads": sorted(macro["spreads"]),
        "inversion_confirm_sessions": macro["inversion_confirm_sessions"],
    }
    text = json.dumps(result, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
