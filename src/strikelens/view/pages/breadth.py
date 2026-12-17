"""Breadth page: one row for each index, and the A-D line."""

from __future__ import annotations

from strikelens.marketintel.domain import BreadthResult, SectionStatus
from strikelens.view.data import BreadthData
from strikelens.view.model import Chart, PageModel, Table, percent, round_half_up
from strikelens.view.pages.common import notice_line, render_model, snapshot_header

COLUMNS = (
    "index",
    "members",
    "covered",
    "coverage",
    "advancing",
    "declining",
    "unchanged",
    "net",
    "pct above 20",
    "pct above 50",
    "pct above 200",
    "new highs",
    "new lows",
    "left out 20",
    "left out 50",
    "left out 200",
    "left out 52w",
    "left out no prev",
    "incomplete",
)


def _row(b: BreadthResult) -> tuple[object, ...]:
    # Percents 1 decimal (the coverage fraction is shown as a percent, Q34), counts as integers.
    return (
        b.index_code,
        b.members,
        b.covered,
        percent(b.coverage),
        b.advancing,
        b.declining,
        b.unchanged,
        b.net_advances,
        round_half_up(b.pct_above_20, 1),
        round_half_up(b.pct_above_50, 1),
        round_half_up(b.pct_above_200, 1),
        b.new_highs,
        b.new_lows,
        b.left_out_20,
        b.left_out_50,
        b.left_out_200,
        b.left_out_52w,
        b.left_out_no_prev,
        b.incomplete,
    )


def build(data: BreadthData) -> PageModel:
    snapshot = data.snapshot
    header = snapshot_header(snapshot)
    if snapshot.sections.get("breadth") == SectionStatus.NOT_AVAILABLE:
        reason = snapshot.section_reasons.get("breadth", "")
        return PageModel(
            "Breadth",
            header,
            (),
            (),
            (),
            tuple(x for x in ("breadth: not available", reason) if x),
        )
    day = snapshot.data_date
    todays = [b for _, results in data.series for b in results if b.data_date == day]
    notices = tuple(dict.fromkeys(notice_line(n) for b in todays for n in b.notices))
    tables = (Table("Breadth", COLUMNS, tuple(_row(b) for b in todays)),) if todays else ()
    series = {
        code: tuple((b.data_date, b.ad_line) for b in results if b.ad_line is not None)
        for code, results in data.series
    }
    return PageModel(
        "Breadth",
        header,
        notices,
        tables,
        (Chart("A-D line", series),),
        () if todays else ("breadth: no result for this date",),
    )


def render(model: PageModel) -> None:
    render_model(model)
