"""Page modules of the view. ``PAGES`` lists the built pages in the order of the menu."""

from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple

from strikelens.view.data import (
    BreadthData,
    BriefData,
    MarketDataPage,
    PageData,
    RegimeData,
    RunsData,
)
from strikelens.view.model import PageModel
from strikelens.view.pages import breadth, brief, market_data, regime, runs

__all__ = ["PAGES", "Page", "build_page"]


class Page(NamedTuple):
    build: Callable[[PageData], PageModel]
    render: Callable[[PageModel], None]


def _typed(build: Callable[..., PageModel], render: Callable[[PageModel], None]) -> Page:
    return Page(build, render)


PAGES: dict[str, Page] = {
    "Market data": _typed(market_data.build, market_data.render),
    "Regime": _typed(regime.build, regime.render),
    "Breadth": _typed(breadth.build, breadth.render),
    "Brief": _typed(brief.build, brief.render),
    "Runs": _typed(runs.build, runs.render),
}


def build_page(data: PageData) -> PageModel:
    """Build the page model of the data. The type of the data picks the page."""
    if isinstance(data, MarketDataPage):
        return market_data.build(data)
    if isinstance(data, RegimeData):
        return regime.build(data)
    if isinstance(data, BreadthData):
        return breadth.build(data)
    if isinstance(data, BriefData):
        return brief.build(data)
    if isinstance(data, RunsData):
        return runs.build(data)
    raise TypeError(f"no page for {type(data).__name__}")
