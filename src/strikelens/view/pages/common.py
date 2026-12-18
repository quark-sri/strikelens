"""Shared helpers of the page modules: the notice text, the header and the Streamlit drawing.

Only ``render_model`` calls Streamlit and Plotly. The ``build`` functions stay pure.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

import plotly.graph_objects as go
import streamlit as st

from strikelens.marketintel.domain import MarketSnapshot, Notice
from strikelens.view.model import Chart, PageModel, Table

_BAND_COLORS = {
    "uptrend": "rgba(0, 160, 0, 0.12)",
    "sideways": "rgba(160, 160, 160, 0.15)",
    "downtrend": "rgba(200, 0, 0, 0.12)",
}


def notice_line(notice: Notice) -> str:
    return f"{notice.code.value}: {notice.text}"


def snapshot_header(snapshot: MarketSnapshot) -> tuple[tuple[str, str], ...]:
    """The header of a snapshot page (decisions Q21)."""
    return (
        ("data date", snapshot.data_date.isoformat()),
        ("run ID", snapshot.run_id),
        ("configuration version", snapshot.config_version),
        ("revision", str(snapshot.revision)),
    )


def figure(chart: Chart) -> go.Figure:
    """Draw a chart. A series of text values is drawn as colored bands."""
    fig = go.Figure()
    for name, points in chart.series.items():
        if points and all(isinstance(y, str) for _, y in points):
            _add_bands(fig, points)
        else:
            fig.add_scatter(x=[x for x, _ in points], y=[_number(y) for _, y in points], name=name)
    fig.update_layout(title=chart.name, margin={"l": 10, "r": 10, "t": 40, "b": 10})
    return fig


def _number(value: object) -> float | None:
    if isinstance(value, int | float | Decimal):
        return float(value)
    return None


def _add_bands(fig: go.Figure, points: tuple[tuple[object, object], ...]) -> None:
    start, state = points[0]
    for x, y in points[1:]:
        if y != state:
            _band(fig, start, x, state)
            start, state = x, y
    _band(fig, start, points[-1][0], state)


def _band(fig: go.Figure, start: object, end: object, state: object) -> None:
    fig.add_vrect(
        x0=start,
        x1=end,
        fillcolor=_BAND_COLORS.get(str(state), "rgba(100, 100, 255, 0.1)"),
        line_width=0,
        layer="below",
    )


def render_model(model: PageModel) -> None:
    """Draw a page model: header, notices, messages, tables, charts and the footer last."""
    st.header(model.page)
    if model.header:
        st.markdown("  \n".join(f"**{label}**: {value}" for label, value in model.header))
    for notice in model.notices:
        st.warning(notice)
    for message in model.messages:
        st.info(message)
    for chart in model.charts:
        st.plotly_chart(figure(chart), use_container_width=True)
    for table in model.tables:
        st.subheader(table.name)
        st.dataframe(_frame(table), hide_index=True)
    st.caption(model.footer)


def _frame(table: Table) -> Mapping[str, list[object]]:
    """The table as columns. A whole-number column with gaps becomes text: the table widget
    would turn ``1`` into ``1.0`` when a value is missing."""
    columns: dict[str, list[object]] = {}
    for i, name in enumerate(table.columns):
        values: list[object] = [row[i] for row in table.rows]
        present = [v for v in values if v is not None]
        whole = bool(present) and all(
            isinstance(v, int) and not isinstance(v, bool) for v in present
        )
        if whole and len(present) < len(values):
            values = [None if v is None else str(v) for v in values]
        columns[name] = values
    return columns
