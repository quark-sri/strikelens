"""Page models of the local view (contracts/view.md). All types are frozen data.

A page model holds only values. It has no Streamlit or Plotly object, so a unit test can
compare it with the read API results.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

__all__ = ["FOOTER", "Chart", "PageModel", "Table", "percent", "round_half_up"]

FOOTER = "Not investment advice."


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple[str, ...]
    rows: tuple[tuple[object, ...], ...]


@dataclass(frozen=True)
class Chart:
    """Named series of (x, y) points."""

    name: str
    series: Mapping[str, tuple[tuple[object, object], ...]]


@dataclass(frozen=True)
class PageModel:
    page: str
    header: tuple[tuple[str, str], ...]
    notices: tuple[str, ...]
    tables: tuple[Table, ...]
    charts: tuple[Chart, ...]
    messages: tuple[str, ...]
    footer: str = FOOTER


def round_half_up(value: float | None, places: int) -> float | None:
    """Round as in the brief (contracts/brief.md): half up, after ``Decimal(repr(x))``."""
    if value is None:
        return None
    step = Decimal(1).scaleb(-places)
    return float(Decimal(repr(float(value))).quantize(step, rounding=ROUND_HALF_UP))


def percent(value: float | None) -> float | None:
    """A stored fraction as a percent with 1 decimal, half up (decisions Q34): 0.946 -> 94.6."""
    if value is None:
        return None
    exact = Decimal(repr(float(value))) * 100
    return float(exact.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
