"""Domain types of market intelligence (data-model.md, contracts/read-api.md).

Derived measures are ``float``. Values from an external source are ``Decimal``.
Each time is time-zone aware and in UTC. Each list is a tuple.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Literal

from strikelens.marketdata.api import Notice as MarketdataNotice

__all__ = [
    "BreadthResult",
    "ConfigVersionInfo",
    "CrossAssetSignal",
    "MacroEvent",
    "MacroItem",
    "MacroValue",
    "MarketSnapshot",
    "Notice",
    "NoticeCode",
    "Posture",
    "PostureResult",
    "PostureValue",
    "Quadrant",
    "Reason",
    "Regime",
    "RegimeChange",
    "RotationRank",
    "RunKind",
    "RunResult",
    "RunTrigger",
    "SectionStatus",
    "SentimentReading",
    "TermState",
    "TrendState",
    "VolState",
    "Vote",
]


class TrendState(StrEnum):
    UPTREND = "uptrend"
    SIDEWAYS = "sideways"
    DOWNTREND = "downtrend"


class VolState(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"


class Quadrant(StrEnum):
    LEADING = "leading"
    WEAKENING = "weakening"
    LAGGING = "lagging"
    IMPROVING = "improving"


class TermState(StrEnum):
    CONTANGO = "contango"
    BACKWARDATION = "backwardation"
    NOT_AVAILABLE = "not_available"


class PostureValue(StrEnum):
    RISK_ON = "risk_on"
    NEUTRAL = "neutral"
    RISK_OFF = "risk_off"
    NOT_AVAILABLE = "not_available"


Posture = PostureValue  # name used in contracts/read-api.md


class SectionStatus(StrEnum):
    OK = "ok"
    STALE = "stale"
    INCOMPLETE = "incomplete"
    NOT_AVAILABLE = "not_available"


class RunKind(StrEnum):
    MARKETDATA_REFRESH = "marketdata_refresh"
    SOURCES_REFRESH = "sources_refresh"
    ANALYSIS = "analysis"
    HISTORY_BUILD = "history_build"
    BRIEF = "brief"


class RunTrigger(StrEnum):
    SCHEDULE = "schedule"
    SCHEDULE_CATCH_UP = "schedule_catch_up"
    MANUAL = "manual"


class RunResult(StrEnum):
    OK = "ok"
    PARTIAL = "partial"
    FAILED = "failed"
    NO_CHANGE = "no_change"
    MARKET_CLOSED = "market_closed"
    TIMED_OUT = "timed_out"


class NoticeCode(StrEnum):
    # Codes of spec 001, passed through.
    STALE_DATA = "STALE_DATA"
    QUARANTINED_GAP = "QUARANTINED_GAP"
    HISTORY_NOT_AVAILABLE = "HISTORY_NOT_AVAILABLE"
    SURVIVORSHIP_BIAS = "SURVIVORSHIP_BIAS"
    QUARANTINED_ACTION = "QUARANTINED_ACTION"
    UNKNOWN_SYMBOL = "UNKNOWN_SYMBOL"
    # Codes of spec 002.
    VIX_NOT_AVAILABLE = "VIX_NOT_AVAILABLE"
    SHORT_HISTORY = "SHORT_HISTORY"
    MACRO_NOT_POINT_IN_TIME = "MACRO_NOT_POINT_IN_TIME"
    YIELD_CARRIED = "YIELD_CARRIED"
    PERIOD_LEFT_OUT = "PERIOD_LEFT_OUT"
    INPUT_MISSING = "INPUT_MISSING"
    LATE_INPUT = "LATE_INPUT"
    SOURCE_FAILED = "SOURCE_FAILED"
    STEP_TIMED_OUT = "STEP_TIMED_OUT"


@dataclass(frozen=True)
class Notice:
    code: NoticeCode
    text: str
    symbols: tuple[str, ...] = ()
    dates: tuple[date, ...] = ()

    @classmethod
    def from_marketdata(cls, n: MarketdataNotice) -> Notice:
        """Convert a spec 001 notice. The code keeps its name."""
        return cls(
            code=NoticeCode(str(n.code)),
            text=n.text,
            symbols=tuple(n.symbols),
            dates=tuple(n.dates),
        )

    def to_json(self) -> dict[str, Any]:
        """Return the JSON object of the store (data-model.md "Notice")."""
        return {
            "code": self.code.value,
            "text": self.text,
            "symbols": list(self.symbols),
            "dates": [d.isoformat() for d in self.dates],
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Notice:
        return cls(
            code=NoticeCode(data["code"]),
            text=str(data["text"]),
            symbols=tuple(str(s) for s in data.get("symbols", ())),
            dates=tuple(date.fromisoformat(str(d)) for d in data.get("dates", ())),
        )


@dataclass(frozen=True)
class Reason:
    rule: str
    value: float | str | None
    limit: float | str | None
    passed: bool


@dataclass(frozen=True)
class Regime:
    data_date: date
    trend: TrendState
    vol: VolState
    trend_pending: TrendState | None
    trend_pending_count: int
    vol_pending: VolState | None
    vol_pending_count: int
    start: date
    stale: bool
    reasons: tuple[Reason, ...] = ()
    notices: tuple[Notice, ...] = ()
    # Raw inputs of the classification: close, sma50, sma200, slope200, rv20, rv_pct, vix, vix_pct.
    inputs: Mapping[str, float | None] = field(default_factory=dict)


@dataclass(frozen=True)
class RegimeChange:
    data_date: date
    old: tuple[TrendState, VolState]
    new: tuple[TrendState, VolState]
    reasons: tuple[Reason, ...] = ()


@dataclass(frozen=True)
class BreadthResult:
    data_date: date
    index_code: Literal["SP500", "NDX", "R1000"]
    members: int
    covered: int
    coverage: float
    advancing: int
    declining: int
    unchanged: int
    left_out_no_prev: int
    net_advances: int
    ad_line: int | None
    pct_above_20: float | None
    pct_above_50: float | None
    pct_above_200: float | None
    left_out_20: int
    left_out_50: int
    left_out_200: int
    new_highs: int
    new_lows: int
    left_out_52w: int
    incomplete: bool
    notices: tuple[Notice, ...] = ()


@dataclass(frozen=True)
class RotationRank:
    data_date: date
    group_kind: Literal["sector", "industry"]
    symbol: str
    rs_by_period: Mapping[int, float]
    weights_used: Mapping[int, float]
    periods_left_out: tuple[int, ...]
    rs_score: float
    rs_momentum: float | None
    rank: int
    rank_change: int | None
    quadrant: Quadrant
    notices: tuple[Notice, ...] = ()


@dataclass(frozen=True)
class CrossAssetSignal:
    data_date: date
    asset: Literal["dollar", "bonds", "gold", "oil", "credit_stress"]
    instrument: str
    value: Decimal | None
    trend_state: TrendState | None
    change_by_period: Mapping[int, float | None]
    value_date: date | None
    notices: tuple[Notice, ...] = ()


@dataclass(frozen=True)
class MacroValue:
    series_id: str
    period_date: date
    value: Decimal | None
    release_date: date
    first_release: bool


@dataclass(frozen=True)
class MacroItem:
    """One row of data-model.md "macro_view"."""

    data_date: date
    item: str
    value: Decimal | None
    value_date: date | None
    release_date: date | None
    change: Decimal | None
    inverted: bool | None
    inverted_sessions: int
    below_zero_count: int
    notices: tuple[Notice, ...] = ()


@dataclass(frozen=True)
class MacroEvent:
    event_id: str
    kind: Literal["fed_meeting", "release"]
    series_id: str | None
    event_date: date
    event_time_utc: datetime | None
    scheduled: bool
    status: Literal["scheduled", "released", "delayed"]
    source: Literal["fred", "fed_calendar_file"]
    retrieved_at: datetime


@dataclass(frozen=True)
class SentimentReading:
    data_date: date
    vix_9d: Decimal | None
    vix_30d: Decimal | None
    vix_3m: Decimal | None
    vix_6m: Decimal | None
    term_state: TermState
    vix_ratio_30d_3m: float | None
    vix_pct: float | None
    pc_ratio: Decimal | None
    pc_ma10: float | None
    pc_pct: float | None
    flags: tuple[str, ...] = ()
    notices: tuple[Notice, ...] = ()


@dataclass(frozen=True)
class Vote:
    input: str
    value: float | str | None
    vote: int | None  # None = "no_vote"
    reason: str | None = None


@dataclass(frozen=True)
class PostureResult:
    data_date: date
    result: PostureValue
    total: int
    votes: tuple[Vote, ...] = ()
    missing_inputs: tuple[str, ...] = ()
    notices: tuple[Notice, ...] = ()


@dataclass(frozen=True)
class MarketSnapshot:
    data_date: date
    config_version: str
    revision: int
    run_id: str
    created_at: datetime
    usable_from: datetime
    source_as_of: datetime
    regime: Regime | None
    breadth: tuple[BreadthResult, ...]
    rotation: tuple[RotationRank, ...]
    cross_asset: tuple[CrossAssetSignal, ...]
    macro: tuple[MacroItem, ...]
    sentiment: SentimentReading | None
    posture: PostureResult | None
    sections: Mapping[str, SectionStatus]
    notices: tuple[Notice, ...] = ()
    section_reasons: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ConfigVersionInfo:
    version: str
    first_data_date: date | None
    last_data_date: date | None
    created_at: datetime
