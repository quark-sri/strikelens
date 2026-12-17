"""Price statistics: sma, realized volatility, percentile (tasks T021; features/regime.feature)."""

from __future__ import annotations

import numpy as np
import pytest

from strikelens.marketintel.measures.stats import (
    percentile,
    realized_vol,
    rolling_percentile,
    rolling_realized_vol,
    rolling_sma,
    sma,
)

NAN = float("nan")


@pytest.mark.tc("TC-003")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("closes", "n", "expected"),
    [
        ([10.0, 11.0, 12.0, 13.0, 14.0], 3, 13.0),
        ([13.0, 14.0], 3, None),
    ],
)
def test_sma_needs_n_closes(closes: list[float], n: int, expected: float | None) -> None:
    # Given the closes ending on the data date, when I take the n-session average
    result = sma(closes, n)
    # Then the average uses the last n closes, or is none when fewer exist
    assert result == expected


@pytest.mark.tc("TC-004")
@pytest.mark.unit
def test_realized_vol_is_annualized_sample_deviation_of_log_returns() -> None:
    # Given 21 closes that go up 10% and down by the same factor in turn
    closes = [100.0]
    for i in range(20):
        closes.append(closes[-1] * 1.1 if i % 2 == 0 else closes[-1] / 1.1)
    assert len(closes) == 21
    # When I take the 20-session realized volatility
    result = realized_vol(closes, 20)
    # Then the value is 1.5523 within 0.0001 (simple returns give 1.5547, ddof 0 gives 1.5130)
    assert result is not None
    assert result == pytest.approx(1.5523, abs=0.0001)


@pytest.mark.tc("TC-005")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("window", "expected"),
    [
        ([10.0, 20.0, 40.0, 30.0], 50.0),
        ([30.0, 30.0, 30.0, 30.0], 0.0),
        ([10.0, 20.0, 30.0, 40.0], 75.0),
    ],
)
def test_percentile_counts_values_lower_than_the_last(window: list[float], expected: float) -> None:
    # Given the window values where the last value is the data date
    # When I take the percentile
    result = percentile(window)
    # Then it is the percent of the window values that are lower than the last value
    assert result == pytest.approx(expected)


@pytest.mark.tc("support")
@pytest.mark.unit
def test_rolling_sma_agrees_with_sma_and_is_nan_before_the_window_is_full() -> None:
    # Given the closes 1 to 5 and a 3-session window
    closes = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    # When the rolling average runs
    result = rolling_sma(closes, 3)
    # Then the first two positions are NaN and the others are 2, 3 and 4 (worked by hand)
    assert result.shape == (5,)
    assert np.isnan(result[:2]).all()
    assert result[2:].tolist() == pytest.approx([2.0, 3.0, 4.0])
    assert result[-1] == sma(closes, 3)


@pytest.mark.tc("support")
@pytest.mark.unit
def test_rolling_realized_vol_agrees_with_realized_vol_and_is_nan_before_window_is_full() -> None:
    # Given the closes 100, 110, 100, 110 (log returns +a, -a, +a with a = ln 1.1) and n = 2
    closes = np.array([100.0, 110.0, 100.0, 110.0])
    # When the rolling volatility runs
    result = rolling_realized_vol(closes, 2)
    # Then positions 0 and 1 are NaN (fewer than 3 closes)
    assert result.shape == (4,)
    assert np.isnan(result[:2]).all()
    # And positions 2 and 3 are a * sqrt(2) * sqrt(252) = 0.0953102 * 22.44994 = 2.13971
    assert result[2:].tolist() == pytest.approx([2.13971, 2.13971], abs=0.0001)
    assert result[-1] == pytest.approx(realized_vol(closes, 2), abs=1e-9)


@pytest.mark.tc("support")
@pytest.mark.unit
def test_rolling_percentile_agrees_with_percentile_and_uses_short_history() -> None:
    # Given the values 10, 20, 40, 30 and a window of 3
    values = np.array([10.0, 20.0, 40.0, 30.0])
    # When the rolling percentile runs
    result = rolling_percentile(values, 3)
    # Then short windows use the values they have: 0, 50 (worked by hand)
    assert result[0] == pytest.approx(0.0)
    assert result[1] == pytest.approx(50.0)
    # And full windows give 2/3 of [10,20,40] and 1/3 of [20,40,30]
    assert result[2] == pytest.approx(200.0 / 3.0)
    assert result[3] == pytest.approx(100.0 / 3.0)
    assert result[-1] == pytest.approx(percentile([20.0, 40.0, 30.0]))


@pytest.mark.tc("support")
@pytest.mark.unit
def test_rolling_percentile_is_nan_where_the_value_is_nan_and_skips_nan_in_windows() -> None:
    # Given a NaN between two values
    values = np.array([10.0, NAN, 20.0])
    # When the rolling percentile runs with a window of 3
    result = rolling_percentile(values, 3)
    # Then the NaN position is NaN and the window at the last position holds 10 and 20 only
    assert result[0] == pytest.approx(0.0)
    assert np.isnan(result[1])
    assert result[2] == pytest.approx(50.0)
