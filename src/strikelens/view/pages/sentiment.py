"""Sentiment page: the VIX term structure, the state, the percentiles and the put/call ratio."""

from __future__ import annotations

from strikelens.marketintel.domain import SectionStatus
from strikelens.view.model import Chart, PageModel, Table, round_half_up
from strikelens.view.pages.common import notice_line, render_model, snapshot_header
from strikelens.view.snapshot_data import SentimentData

COLUMNS = (
    "vix 9d",
    "vix 30d",
    "vix 3m",
    "vix 6m",
    "term state",
    "ratio 30d/3m",
    "vix pct",
    "put/call",
    "put/call avg 10",
    "put/call pct",
    "flags",
)


def build(data: SentimentData) -> PageModel:
    snapshot = data.snapshot
    header = snapshot_header(snapshot)
    s = snapshot.sentiment
    if snapshot.sections.get("sentiment") == SectionStatus.NOT_AVAILABLE or s is None:
        reason = snapshot.section_reasons.get("sentiment", "")
        return PageModel(
            "Sentiment",
            header,
            (),
            (),
            (),
            tuple(x for x in ("sentiment: not available", reason) if x),
        )
    row: tuple[object, ...] = (
        s.vix_9d,
        s.vix_30d,
        s.vix_3m,
        s.vix_6m,
        s.term_state.value,
        round_half_up(s.vix_ratio_30d_3m, 2),
        round_half_up(s.vix_pct, 1),
        s.pc_ratio,
        round_half_up(s.pc_ma10, 2),
        round_half_up(s.pc_pct, 1),
        ", ".join(s.flags),
    )
    terms = (("9d", s.vix_9d), ("30d", s.vix_30d), ("3m", s.vix_3m), ("6m", s.vix_6m))
    curve = tuple((label, v) for label, v in terms if v is not None)
    return PageModel(
        "Sentiment",
        header,
        tuple(notice_line(n) for n in s.notices),
        (Table("Sentiment", COLUMNS, (row,)),),
        (Chart("VIX term structure", {"vix": curve}),) if curve else (),
        (),
    )


def render(model: PageModel) -> None:
    render_model(model)
