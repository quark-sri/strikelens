"""Regime page: the confirmed and pending state, the inputs, a chart and the changes."""

from __future__ import annotations

from strikelens.marketintel.domain import Reason, Regime, SectionStatus
from strikelens.view.data import RegimeData
from strikelens.view.model import Chart, PageModel, Table, percent, round_half_up
from strikelens.view.pages.common import notice_line, render_model, snapshot_header

COLUMNS = (
    "data date",
    "trend",
    "volatility",
    "trend pending",
    "trend pending count",
    "vol pending",
    "vol pending count",
    "regime start",
    "stale",
    "close",
    "sma50",
    "sma200",
    "slope200",
    "rv20",
    "rv_pct",
    "vix",
    "vix_pct",
)
CHANGE_COLUMNS = ("data date", "old trend", "old vol", "new trend", "new vol", "reasons")
# Rounding of the brief (contracts/brief.md): prices and ratios 2 decimals, percents 1.
_PLACES = {
    "close": 2,
    "sma50": 2,
    "sma200": 2,
    "slope200": 2,
    "rv20": 1,  # a percent (decisions Q34)
    "rv_pct": 1,
    "vix": 2,
    "vix_pct": 1,
}


def _inputs(regime: Regime) -> tuple[float | None, ...]:
    values: list[float | None] = []
    for key, places in _PLACES.items():
        value = regime.inputs.get(key)
        values.append(percent(value) if key == "rv20" else round_half_up(value, places))
    return tuple(values)


def _reasons(reasons: tuple[Reason, ...]) -> str:
    return "; ".join(f"{r.rule} {'passed' if r.passed else 'failed'}" for r in reasons)


def build(data: RegimeData) -> PageModel:
    snapshot = data.snapshot
    header = snapshot_header(snapshot)
    regime = snapshot.regime
    if snapshot.sections.get("regime") == SectionStatus.NOT_AVAILABLE or regime is None:
        reason = snapshot.section_reasons.get("regime", "")
        return PageModel(
            "Regime", header, (), (), (), tuple(x for x in ("regime: not available", reason) if x)
        )
    row: tuple[object, ...] = (
        regime.data_date,
        regime.trend.value,
        regime.vol.value,
        regime.trend_pending.value if regime.trend_pending else None,
        regime.trend_pending_count,
        regime.vol_pending.value if regime.vol_pending else None,
        regime.vol_pending_count,
        regime.start,
        regime.stale,
        *_inputs(regime),
    )
    tables = [Table("Regime", COLUMNS, (row,))]
    if data.changes:
        tables.append(
            Table(
                "Regime changes",
                CHANGE_COLUMNS,
                tuple(
                    (
                        c.data_date,
                        c.old[0].value,
                        c.old[1].value,
                        c.new[0].value,
                        c.new[1].value,
                        _reasons(c.reasons),
                    )
                    for c in data.changes
                ),
            )
        )
    series: dict[str, tuple[tuple[object, object], ...]] = {}
    if data.bars is not None:
        series["close"] = tuple((b.session_date, b.close) for b in data.bars.bars)
    for key in ("sma50", "sma200"):
        series[key] = tuple(
            (r.data_date, round_half_up(r.inputs[key], 2))
            for r in data.history
            if r.inputs.get(key) is not None
        )
    series["trend"] = tuple((r.data_date, r.trend.value) for r in data.history)
    messages = (data.bars_error,) if data.bars_error else ()
    return PageModel(
        "Regime",
        header,
        tuple(notice_line(n) for n in regime.notices),
        tuple(tables),
        (Chart("Close, 50 and 200 averages, trend bands", series),),
        messages,
    )


def render(model: PageModel) -> None:
    render_model(model)
