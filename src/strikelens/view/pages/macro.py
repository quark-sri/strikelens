"""Macro page: the macro items and the next events (contracts/view.md rule 9)."""

from __future__ import annotations

from strikelens.marketintel.domain import MacroEvent, MacroItem, SectionStatus
from strikelens.view.model import PageModel, Table
from strikelens.view.pages.common import notice_line, render_model, snapshot_header
from strikelens.view.snapshot_data import MacroData

COLUMNS = (
    "item",
    "value",
    "value date",
    "release date",
    "change",
    "inverted",
    "inverted sessions",
    "below zero count",
)
EVENT_COLUMNS = ("date", "kind", "series", "time (UTC)", "status", "scheduled", "source")


def _row(m: MacroItem) -> tuple[object, ...]:
    # A DECIMAL of an external source is shown as stored (rule 6).
    return (
        m.item,
        m.value,
        m.value_date,
        m.release_date,
        m.change,
        m.inverted,
        m.inverted_sessions,
        m.below_zero_count,
    )


def _event_row(e: MacroEvent) -> tuple[object, ...]:
    return (
        e.event_date,
        e.kind,
        e.series_id,
        e.event_time_utc,
        e.status,
        e.scheduled,
        e.source,
    )


def build(data: MacroData) -> PageModel:
    snapshot = data.snapshot
    header = snapshot_header(snapshot)
    if snapshot.sections.get("macro") == SectionStatus.NOT_AVAILABLE:
        reason = snapshot.section_reasons.get("macro", "")
        return PageModel(
            "Macro", header, (), (), (), tuple(x for x in ("macro: not available", reason) if x)
        )
    tables: list[Table] = []
    if snapshot.macro:
        tables.append(Table("Macro items", COLUMNS, tuple(_row(m) for m in snapshot.macro)))
    events = sorted(data.events, key=lambda e: (e.event_date, e.event_id))
    if events:
        tables.append(Table("Next events", EVENT_COLUMNS, tuple(_event_row(e) for e in events)))
    notices = tuple(dict.fromkeys(notice_line(n) for m in snapshot.macro for n in m.notices))
    return PageModel(
        "Macro",
        header,
        notices,
        tuple(tables),
        (),
        () if snapshot.macro else ("macro: no result for this date",),
    )


def render(model: PageModel) -> None:
    render_model(model)
