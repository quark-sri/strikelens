"""Statistics of the price measures (research R4, FR-008, FR-009).

Pure functions on float arrays. The last value of an input array is the data date.
A rolling function gives one value for each input position, with NaN where the window is
not full.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

__all__ = [
    "percentile",
    "realized_vol",
    "rolling_percentile",
    "rolling_realized_vol",
    "rolling_sma",
    "sma",
]

TRADING_DAYS = 252

FloatArray = NDArray[np.float64]


def sma(closes: Sequence[float] | FloatArray, n: int) -> float | None:
    """Simple mean of the last ``n`` closes, the data date included.

    Gives ``None`` when fewer than ``n`` closes exist, or when one of the last ``n`` is NaN.
    """
    arr = np.asarray(closes, dtype=np.float64)
    if n < 1 or arr.size < n:
        return None
    value = float(arr[-n:].mean())
    return None if np.isnan(value) else value


def rolling_sma(closes: FloatArray, n: int) -> FloatArray:
    """``sma`` at each position. NaN where fewer than ``n`` closes exist or one is NaN."""
    arr = np.asarray(closes, dtype=np.float64)
    out = np.full(arr.shape, np.nan, dtype=np.float64)
    if n < 1 or arr.size < n:
        return out
    # NaN in a window gives a NaN mean, so the NaN rule needs no extra code.
    out[n - 1 :] = np.lib.stride_tricks.sliding_window_view(arr, n).mean(axis=1)
    return out


def realized_vol(closes: Sequence[float] | FloatArray, n: int = 20) -> float | None:
    """Sample standard deviation (ddof 1) of the last ``n`` daily log returns, times √252.

    Needs ``n + 1`` closes. Gives ``None`` when fewer exist, or when one of them is NaN.
    """
    arr = np.asarray(closes, dtype=np.float64)
    if n < 2 or arr.size < n + 1:
        return None
    with np.errstate(invalid="ignore", divide="ignore"):
        returns = np.diff(np.log(arr[-(n + 1) :]))
    value = float(returns.std(ddof=1)) * float(np.sqrt(TRADING_DAYS))
    return None if np.isnan(value) else value


def rolling_realized_vol(closes: FloatArray, n: int = 20) -> FloatArray:
    """``realized_vol`` at each position. NaN where the window is not full or has a NaN."""
    arr = np.asarray(closes, dtype=np.float64)
    out = np.full(arr.shape, np.nan, dtype=np.float64)
    if n < 2 or arr.size < n + 1:
        return out
    with np.errstate(invalid="ignore", divide="ignore"):
        returns = np.diff(np.log(arr))
    windows = np.lib.stride_tricks.sliding_window_view(returns, n)
    # Return window k ends at close k + n, so it fills output position k + n.
    out[n:] = windows.std(axis=1, ddof=1) * np.sqrt(TRADING_DAYS)
    return out


def percentile(window: Sequence[float] | FloatArray) -> float:
    """Percent (0 to 100) of the window values that are lower than the last value.

    The last value is the data date and it is part of the window. Equal values do not count
    as lower. NaN values are left out of the window. The window must have one value or more.
    """
    arr = np.asarray(window, dtype=np.float64)
    valid = arr[~np.isnan(arr)]
    if valid.size == 0 or np.isnan(arr[-1]):
        return float("nan")
    return float((valid < arr[-1]).sum()) * 100.0 / valid.size


def rolling_percentile(values: FloatArray, window: int) -> FloatArray:
    """``percentile`` at each position over the last ``window`` non-NaN values up to it.

    When fewer than ``window`` values exist, it uses the values it has (the caller adds the
    notice "short history"). NaN where the value at the position is NaN.
    """
    arr = np.asarray(values, dtype=np.float64)
    out = np.full(arr.shape, np.nan, dtype=np.float64)
    valid_positions = np.flatnonzero(~np.isnan(arr))
    valid_values = arr[valid_positions]
    for rank, position in enumerate(valid_positions):
        win = valid_values[max(0, rank - window + 1) : rank + 1]
        out[position] = float((win < win[-1]).sum()) * 100.0 / win.size
    return out
