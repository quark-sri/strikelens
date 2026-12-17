"""Trend rule, volatility rule and volatility percentile (task T022; features/regime.feature)."""

from __future__ import annotations

import pytest

from strikelens.config.marketintel import RegimeConfig
from strikelens.marketintel.domain import NoticeCode, Reason, TrendState, VolState
from strikelens.marketintel.measures.regime import classify_vol, trend_rule, vol_rule

_TREND_ROWS = [
    (105, 102, 100, 98, TrendState.UPTREND),
    (95, 97, 100, 102, TrendState.DOWNTREND),
    (105, 102, 100, 100, TrendState.SIDEWAYS),
    (105, 100, 100, 98, TrendState.SIDEWAYS),
    (95, 101, 100, 102, TrendState.SIDEWAYS),
    (95, 100, 100, 102, TrendState.SIDEWAYS),
    (100, 102, 100, 98, TrendState.SIDEWAYS),
    (105, 99, 100, 98, TrendState.SIDEWAYS),
    (95, 97, 100, 100, TrendState.SIDEWAYS),
    (100, 97, 100, 102, TrendState.SIDEWAYS),
]


@pytest.mark.tc("TC-001")
@pytest.mark.unit
@pytest.mark.parametrize(("close", "sma50", "sma200", "sma200_prev", "state"), _TREND_ROWS)
def test_trend_rule_is_a_decision_table(
    close: float, sma50: float, sma200: float, sma200_prev: float, state: TrendState
) -> None:
    result = trend_rule(close, sma50, sma200, sma200_prev)
    assert result.state is state


@pytest.mark.tc("TC-002")
@pytest.mark.unit
def test_trend_result_lists_each_rule_with_value_and_limit() -> None:
    result = trend_rule(105, 102, 100, 98)
    assert result.reasons == (
        Reason(rule="close_above_sma200", value=105, limit=100, passed=True),
        Reason(rule="sma50_above_sma200", value=102, limit=100, passed=True),
        Reason(rule="sma200_rising", value=2, limit=0, passed=True),
    )


@pytest.mark.tc("TC-006")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("pct", "state"),
    [
        (24.9, VolState.LOW),
        (25, VolState.NORMAL),
        (75, VolState.NORMAL),
        (75.1, VolState.HIGH),
    ],
)
def test_vol_state_uses_the_25th_and_75th_percentile_limits(pct: float, state: VolState) -> None:
    result = vol_rule(pct, None, config=RegimeConfig(use_vix=False))
    assert result.state is state
    assert result.reasons == (
        Reason(rule="rv_pct", value=pct, limit=f"25-75 -> {state.value}", passed=True),
    )


@pytest.mark.tc("TC-007")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("rv_pct", "vix_pct", "state", "rv_state", "vix_state"),
    [
        (10, 90, VolState.HIGH, "low", "high"),
        (50, 10, VolState.NORMAL, "normal", "low"),
        (10, 20, VolState.LOW, "low", "low"),
    ],
)
def test_vol_state_with_vix_is_the_higher_of_the_two(
    rv_pct: float, vix_pct: float, state: VolState, rv_state: str, vix_state: str
) -> None:
    result = vol_rule(rv_pct, vix_pct, config=RegimeConfig(use_vix=True))
    assert result.state is state
    # "passed": the state of this part equals the final state.
    assert result.reasons == (
        Reason(
            rule="rv_pct",
            value=rv_pct,
            limit=f"25-75 -> {rv_state}",
            passed=rv_state == state.value,
        ),
        Reason(
            rule="vix_pct",
            value=vix_pct,
            limit=f"25-75 -> {vix_state}",
            passed=vix_state == state.value,
        ),
    )


@pytest.mark.tc("TC-008")
@pytest.mark.unit
def test_missing_vix_gives_rv_state_and_a_notice() -> None:
    result = vol_rule(80, None, config=RegimeConfig(use_vix=True), vix_missing=True)
    assert result.state is VolState.HIGH
    assert NoticeCode.VIX_NOT_AVAILABLE in [n.code for n in result.notices]


@pytest.mark.tc("TC-009")
@pytest.mark.unit
def test_vix_is_not_used_when_the_configuration_turns_it_off() -> None:
    result = vol_rule(10, 90, config=RegimeConfig(use_vix=False))
    assert result.state is VolState.LOW


@pytest.mark.tc("TC-016")
@pytest.mark.unit
@pytest.mark.parametrize(("count", "present"), [(755, True), (756, False)])
def test_short_history_notice_until_the_window_is_full(count: int, present: bool) -> None:
    rv_values = [float(i % 50) for i in range(count)]
    result = classify_vol(rv_values, None, config=RegimeConfig(use_vix=False))
    assert isinstance(result.state, VolState)
    codes = [n.code for n in result.notices]
    assert (NoticeCode.SHORT_HISTORY in codes) is present


@pytest.mark.tc("TC-019")
@pytest.mark.unit
def test_vix_percentile_uses_a_window_of_756_sessions() -> None:
    # 44 values of 30, then 504 of 5, then 251 of 20, then 15
    vix_values = [30.0] * 44 + [5.0] * 504 + [20.0] * 251 + [15.0]
    assert len(vix_values) == 800
    rv_values = [float(i % 50) for i in range(800)]
    result = classify_vol(rv_values, vix_values, config=RegimeConfig(use_vix=True))
    assert result.vix_pct == pytest.approx(66.7, abs=0.1)
