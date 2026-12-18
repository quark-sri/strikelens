"""Rotation page: sector and industry ranks and a quadrant chart (score against momentum)."""

from __future__ import annotations

from strikelens.marketintel.domain import RotationRank, SectionStatus
from strikelens.view.model import Chart, PageModel, Table, round_half_up
from strikelens.view.pages.common import notice_line, render_model, snapshot_header
from strikelens.view.snapshot_data import RotationData

COLUMNS = (
    "symbol",
    "rank",
    "rank change",
    "rs score",
    "rs momentum",
    "quadrant",
    "periods left out",
)


def _row(r: RotationRank) -> tuple[object, ...]:
    return (
        r.symbol,
        r.rank,
        r.rank_change,
        round_half_up(r.rs_score, 2),
        round_half_up(r.rs_momentum, 2),
        r.quadrant.value,
        ", ".join(str(p) for p in r.periods_left_out),
    )


def build(data: RotationData) -> PageModel:
    snapshot = data.snapshot
    header = snapshot_header(snapshot)
    if snapshot.sections.get("rotation") == SectionStatus.NOT_AVAILABLE:
        reason = snapshot.section_reasons.get("rotation", "")
        return PageModel(
            "Rotation",
            header,
            (),
            (),
            (),
            tuple(x for x in ("rotation: not available", reason) if x),
        )
    ranks = snapshot.rotation
    tables = tuple(
        Table(
            f"{kind.capitalize()} rotation",
            COLUMNS,
            tuple(_row(r) for r in sorted(group, key=lambda r: r.rank)),
        )
        for kind in ("sector", "industry")
        if (group := [r for r in ranks if r.group_kind == kind])
    )
    series = {
        r.symbol: ((round_half_up(r.rs_score, 2), round_half_up(r.rs_momentum, 2)),)
        for r in ranks
        if r.rs_momentum is not None
    }
    notices = tuple(dict.fromkeys(notice_line(n) for r in ranks for n in r.notices))
    return PageModel(
        "Rotation",
        header,
        notices,
        tables,
        (Chart("Quadrant: score against momentum", series),) if series else (),
        () if ranks else ("rotation: no result for this date",),
    )


def render(model: PageModel) -> None:
    render_model(model)
