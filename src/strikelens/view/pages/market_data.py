"""Market data page: daily closes of one symbol (contracts/view.md "Pages")."""

from __future__ import annotations

from datetime import UTC

from strikelens.marketdata.api import Notice as MarketdataNotice
from strikelens.view.data import MarketDataPage
from strikelens.view.model import Chart, PageModel, Table
from strikelens.view.pages.common import render_model

COLUMNS = ("date", "open", "high", "low", "close", "volume")


def notice_text(notice: MarketdataNotice) -> str:
    return f"{notice.code.value}: {notice.text}"


def build(data: MarketDataPage) -> PageModel:
    bars = data.bars.bars
    rows = tuple(
        (b.session_date, b.open, b.high, b.low, b.close, b.volume) for b in bars
    )  # Decimal values as stored (decisions Q25)
    last = data.bars.last_complete_session
    header = (
        ("symbol", data.symbol),
        ("from", bars[0].session_date.isoformat() if bars else "-"),
        ("to", bars[-1].session_date.isoformat() if bars else "-"),
        ("last complete session", last.isoformat() if last else "-"),
        ("as of", data.bars.as_of.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")),
    )
    tables: tuple[Table, ...] = ()
    charts: tuple[Chart, ...] = ()
    messages: tuple[str, ...] = ()
    if bars:
        tables = (Table(f"Daily bars of {data.symbol}", COLUMNS, rows),)
        charts = (
            Chart(
                f"Close of {data.symbol} (split-adjusted)",
                {"close": tuple((b.session_date, b.close) for b in bars)},
            ),
        )
    else:
        messages = (f"no bars for {data.symbol}",)
    return PageModel(
        "Market data",
        header,
        tuple(notice_text(n) for n in data.bars.notices),
        tables,
        charts,
        messages,
    )


def render(model: PageModel) -> None:
    render_model(model)


__all__ = ["build", "notice_text", "render"]
