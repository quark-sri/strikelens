"""Brief page: the versions of one brief and the chosen version as stored (decisions Q29)."""

from __future__ import annotations

from strikelens.view.data import BriefData
from strikelens.view.model import PageModel, Table
from strikelens.view.pages.common import render_model

COLUMNS = ("brief day", "version", "data date", "written at", "late", "stale", "shown")


def build(data: BriefData) -> PageModel:
    rows = tuple(
        (
            v.brief_day,
            v.version,
            v.data_date,
            v.written_at,
            v.late,
            v.stale,
            v.version == data.shown,
        )
        for v in data.versions
    )
    header = (
        ("brief day", data.brief_day.isoformat()),
        ("version", str(data.shown)),
        ("data date", data.data_date.isoformat()),
        ("configuration version", data.config_version),
        ("run ID", data.run_id),
        ("late", str(data.late)),
        ("stale", str(data.stale)),
    )
    return PageModel(
        "Brief", header, (), (Table("Brief versions", COLUMNS, rows),), (), (data.content,)
    )


def render(model: PageModel) -> None:
    render_model(model)
