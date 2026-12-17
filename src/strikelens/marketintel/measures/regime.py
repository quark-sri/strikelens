"""Market regime: the trend rule, the volatility rule and the confirmation replay.

Spec FR-005, FR-008 to FR-012 and "Default limits"; research R4; data-model.md ``regime`` and
``regime_change``. All limits come from ``RegimeConfig``. The functions are pure.

Layers:
1. ``trend_rule`` and ``vol_rule`` classify ONE session from its measure values (raw state).
2. ``classify_vol`` takes the value series up to the data date and makes the percentiles.
3. ``replay`` applies the confirmation rule to the raw states of all sessions from the end of
   the warm-up (FR-010a). It never reads a stored earlier state.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date

from strikelens.config.marketintel import RegimeConfig
from strikelens.marketintel.domain import (
    Notice,
    NoticeCode,
    Reason,
    Regime,
    RegimeChange,
    TrendState,
    VolState,
)

__all__ = [
    "RawSession",
    "ReplayResult",
    "TrendResult",
    "VolResult",
    "classify_vol",
    "replay",
    "trend_rule",
    "vol_rule",
    "vol_state",
]

from strikelens.marketintel.measures.stats import percentile

_VOL_ORDER = [VolState.LOW, VolState.NORMAL, VolState.HIGH]


def _step[T](
    confirmed: T, pending: T | None, count: int, raw: T, confirm_sessions: int
) -> tuple[T, T | None, int]:
    """Apply one raw state to one part. Return the confirmed state, pending state and count."""
    if raw == confirmed:
        return confirmed, None, 0
    count = count + 1 if raw == pending else 1
    if count >= confirm_sessions:
        return raw, None, 0
    return confirmed, raw, count


@dataclass(frozen=True)
class TrendResult:
    state: TrendState
    reasons: tuple[Reason, ...]


@dataclass(frozen=True)
class VolResult:
    state: VolState
    rv_pct: float
    vix_pct: float | None  # None when the VIX is not used or not available
    reasons: tuple[Reason, ...]
    notices: tuple[Notice, ...] = ()


def trend_rule(
    close: float, sma_short: float, sma_long: float, sma_long_prev: float
) -> TrendResult:
    """Raw trend state of one session (FR-008, "Default limits").

    ``sma_long_prev`` is the long average ``slope_sessions`` sessions before the data date.
    The slope is ``sma_long - sma_long_prev``; above 0 is rising, below 0 is falling (strict).

    Reasons (FR-005), in this order, each with its value, its limit and ``passed``:
    - When the state is ``downtrend``: ``close_below_sma200`` (close vs sma_long),
      ``sma50_below_sma200`` (sma_short vs sma_long), ``sma200_falling`` (slope vs 0).
    - Else: ``close_above_sma200`` (close vs sma_long), ``sma50_above_sma200``
      (sma_short vs sma_long), ``sma200_rising`` (slope vs 0).
    The rule names keep "50" and "200" also when the configured windows differ.
    """
    slope = sma_long - sma_long_prev
    above = (close > sma_long, sma_short > sma_long, slope > 0)
    below = (close < sma_long, sma_short < sma_long, slope < 0)
    if all(above):
        state = TrendState.UPTREND
    elif all(below):
        state = TrendState.DOWNTREND
    else:
        state = TrendState.SIDEWAYS
    if state is TrendState.DOWNTREND:
        reasons = (
            Reason(rule="close_below_sma200", value=close, limit=sma_long, passed=below[0]),
            Reason(rule="sma50_below_sma200", value=sma_short, limit=sma_long, passed=below[1]),
            Reason(rule="sma200_falling", value=slope, limit=0, passed=below[2]),
        )
    else:
        reasons = (
            Reason(rule="close_above_sma200", value=close, limit=sma_long, passed=above[0]),
            Reason(rule="sma50_above_sma200", value=sma_short, limit=sma_long, passed=above[1]),
            Reason(rule="sma200_rising", value=slope, limit=0, passed=above[2]),
        )
    return TrendResult(state=state, reasons=reasons)


def vol_state(pct: float, *, low_pct: float, high_pct: float) -> VolState:
    """``low`` below ``low_pct``, ``high`` above ``high_pct``, else ``normal`` (limits included)."""
    if pct < low_pct:
        return VolState.LOW
    if pct > high_pct:
        return VolState.HIGH
    return VolState.NORMAL


def vol_rule(
    rv_pct: float,
    vix_pct: float | None,
    *,
    config: RegimeConfig,
    vix_missing: bool = False,
) -> VolResult:
    """Raw volatility state of one session from the percentiles (FR-009, FR-009a, FR-009b).

    - ``config.use_vix`` false: the state of ``rv_pct`` only. ``vix_pct`` is ignored and the
      result has ``vix_pct`` None. No VIX notice.
    - ``config.use_vix`` true and ``vix_pct`` given: the higher state of the two
      (low < normal < high), with the same limits.
    - ``config.use_vix`` true and ``vix_missing`` true: the state of ``rv_pct`` only and the
      notice ``VIX_NOT_AVAILABLE``.
    Reasons (one for each part: ``rv_pct``, and ``vix_pct`` when the VIX is used). Each has the
    percentile as ``value`` and the text "<low>-<high> -> <state>" as ``limit``: the limits and
    the state of THAT part. ``passed`` has one meaning: the state of this part equals the final
    state of the session. So a part that is lower than the final state has ``passed`` false.
    """
    low, high = config.vol_low_pct, config.vol_high_pct
    limits = f"{low:g}-{high:g}"
    rv_state = vol_state(rv_pct, low_pct=low, high_pct=high)
    notices: tuple[Notice, ...] = ()
    state = rv_state
    vix_used: float | None = None
    vix_part: VolState | None = None
    if config.use_vix:
        if vix_pct is not None and not vix_missing:
            vix_used = vix_pct
            vix_part = vol_state(vix_pct, low_pct=low, high_pct=high)
            state = max(rv_state, vix_part, key=_VOL_ORDER.index)
        else:
            notices = (
                Notice(
                    code=NoticeCode.VIX_NOT_AVAILABLE,
                    text="The VIX has no value. Realized volatility sets the state.",
                ),
            )
    reasons = [
        Reason(
            rule="rv_pct",
            value=rv_pct,
            limit=f"{limits} -> {rv_state.value}",
            passed=rv_state is state,
        )
    ]
    if vix_part is not None and vix_used is not None:
        reasons.append(
            Reason(
                rule="vix_pct",
                value=vix_used,
                limit=f"{limits} -> {vix_part.value}",
                passed=vix_part is state,
            )
        )
    return VolResult(
        state=state, rv_pct=rv_pct, vix_pct=vix_used, reasons=tuple(reasons), notices=notices
    )


def classify_vol(
    rv_values: Sequence[float],
    vix_values: Sequence[float] | None,
    *,
    config: RegimeConfig,
) -> VolResult:
    """Volatility state of the data date from the value series up to it (last value = data date).

    ``rv_values`` are the realized-volatility values (no NaN). ``vix_values`` are the 30-day VIX
    closes, or None when the VIX has no value for the data date. Each percentile uses the last
    ``config.vol_percentile_window`` values (default 756, also for the VIX: decisions Q12).
    When ``rv_values`` has fewer values than the window, the result has the notice
    ``SHORT_HISTORY`` (decisions Q3). Then it calls ``vol_rule``.
    """
    window = config.vol_percentile_window
    rv_pct = percentile(list(rv_values[-window:]))
    vix_pct: float | None = None
    if config.use_vix and vix_values:
        vix_pct = percentile(list(vix_values[-window:]))
    result = vol_rule(
        rv_pct,
        vix_pct,
        config=config,
        vix_missing=config.use_vix and vix_pct is None,
    )
    if len(rv_values) < window:
        short = Notice(
            code=NoticeCode.SHORT_HISTORY,
            text=f"Only {len(rv_values)} sessions of history exist. The window needs {window}.",
        )
        result = replace(result, notices=(*result.notices, short))
    return result


@dataclass(frozen=True)
class RawSession:
    """The raw result of one session for the replay.

    ``stale`` is true when the benchmark bar of the session is stale, missing or quarantined
    (FR-012). Then ``trend`` and ``vol`` are None and the session does not change the pending
    counts (FR-010a). ``notices`` are the notices of the session (STALE_DATA, QUARANTINED_GAP,
    VIX_NOT_AVAILABLE, SHORT_HISTORY).
    """

    session: date
    trend: TrendState | None
    vol: VolState | None
    stale: bool = False
    reasons: tuple[Reason, ...] = ()
    notices: tuple[Notice, ...] = ()
    inputs: Mapping[str, float | None] = field(default_factory=dict)


@dataclass(frozen=True)
class ReplayResult:
    """The confirmed regime of the last session and all regime changes of the replay."""

    regime: Regime | None  # None when no session after the warm-up is fresh
    changes: tuple[RegimeChange, ...]


def replay(sessions: Sequence[RawSession], *, confirm_sessions: int) -> ReplayResult:
    """Apply the confirmation rule to ``sessions`` in date order (FR-010, FR-010a, FR-011).

    Rules for each part (trend, volatility), separately:
    - The first fresh session is confirmed at once: no pending state, no change record, and the
      regime start date is that session.
    - A raw state that differs from the confirmed state becomes pending with count 1, or adds 1
      when it is the same as the pending state. A different new raw state restarts the count at 1.
    - When the count reaches ``confirm_sessions``, the raw state becomes confirmed and the
      pending state clears.
    - A raw state equal to the confirmed state clears the pending state.
    - A stale session changes nothing.

    A change of the trend, of the volatility, or of both on one session gives ONE
    ``RegimeChange`` with the old and the new (trend, vol), the session date and the reasons of
    that session. The regime start date becomes that session.

    The returned ``Regime``:
    - When the last session is fresh: ``data_date`` is the last session, ``stale`` false, with
      the reasons, notices and inputs of the last session.
    - When the last session is stale: the confirmed states and pending counts of the last fresh
      session, ``data_date`` of the last fresh session, ``stale`` true, and the notices of the
      last session (FR-012).
    """
    confirmed_trend: TrendState | None = None
    confirmed_vol: VolState | None = None
    trend_pending: TrendState | None = None
    trend_count = 0
    vol_pending: VolState | None = None
    vol_count = 0
    start: date | None = None
    changes: list[RegimeChange] = []
    last_fresh: RawSession | None = None
    for session in sessions:
        if session.stale or session.trend is None or session.vol is None:
            continue
        last_fresh = session
        if confirmed_trend is None or confirmed_vol is None:
            confirmed_trend, confirmed_vol, start = session.trend, session.vol, session.session
            continue
        old = (confirmed_trend, confirmed_vol)
        new_trend, trend_pending, trend_count = _step(
            confirmed_trend, trend_pending, trend_count, session.trend, confirm_sessions
        )
        new_vol, vol_pending, vol_count = _step(
            confirmed_vol, vol_pending, vol_count, session.vol, confirm_sessions
        )
        confirmed_trend, confirmed_vol = new_trend, new_vol
        new = (new_trend, new_vol)
        if new != old:
            changes.append(
                RegimeChange(data_date=session.session, old=old, new=new, reasons=session.reasons)
            )
            start = session.session
    if last_fresh is None or confirmed_trend is None or confirmed_vol is None or start is None:
        return ReplayResult(regime=None, changes=tuple(changes))
    last = sessions[-1]
    regime = Regime(
        data_date=last_fresh.session,
        trend=confirmed_trend,
        vol=confirmed_vol,
        trend_pending=trend_pending,
        trend_pending_count=trend_count,
        vol_pending=vol_pending,
        vol_pending_count=vol_count,
        start=start,
        stale=last is not last_fresh,
        reasons=last_fresh.reasons,
        notices=last.notices,
        inputs=last_fresh.inputs,
    )
    return ReplayResult(regime=regime, changes=tuple(changes))
