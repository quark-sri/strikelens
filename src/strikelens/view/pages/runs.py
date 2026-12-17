"""Runs page: the last job runs. It has no header."""

from __future__ import annotations

import json

from strikelens.view.data import RunsData
from strikelens.view.model import PageModel, Table
from strikelens.view.pages.common import render_model

COLUMNS = (
    "run ID",
    "kind",
    "trigger",
    "configuration version",
    "data date",
    "start",
    "end",
    "result",
    "counts",
)


def build(data: RunsData) -> PageModel:
    rows = tuple(
        (
            r.run_id,
            r.kind,
            r.trigger,
            r.config_version,
            r.data_date,
            r.started_at,
            r.ended_at,
            r.result,
            json.dumps(r.counts, sort_keys=True, default=str),
        )
        for r in data.runs
    )
    tables = (Table("Runs", COLUMNS, rows),) if rows else ()
    return PageModel("Runs", (), (), tables, (), () if rows else ("no runs yet",))


def render(model: PageModel) -> None:
    render_model(model)
