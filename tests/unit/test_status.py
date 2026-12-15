"""Summary groups and the disclaimer (tasks T086; features/status.feature TC-161, TC-185)."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from strikelens.cli.data import calendar_lines, quarantine_lines
from strikelens.cli.report import render_text
from strikelens.marketdata.status import (
    SummaryRow,
    SymbolStatus,
    status_lines,
    summary_counts,
    summary_lines,
)

D = date.fromisoformat


def row(
    symbol: str, last: str, checks: tuple[str, ...] = (), severities: tuple[str, ...] = ()
) -> SummaryRow:
    return SummaryRow(symbol, D(last), frozenset(checks), frozenset(severities))


SUMMARY_FIVE = [
    row("AAA", "2026-03-10"),
    row("BBB", "2026-03-06"),
    row("CCC", "2026-03-10", ("gap",), ("gap",)),
    row("DDD", "2026-03-10", ("invalid_ohlc",), ("quarantine",)),
    row("EEE", "2026-03-10", ("stale_price",), ("warning",)),
]


@pytest.mark.tc("TC-161")
def test_summary_groups() -> None:
    counts = summary_counts(SUMMARY_FIVE, D("2026-03-10"))
    assert {
        k: counts[k]
        for k in ("current", "stale", "with_gaps", "with_quarantine", "with_stale_price")
    } == {
        "current": 4,
        "stale": 1,
        "with_gaps": 1,
        "with_quarantine": 1,
        "with_stale_price": 1,
    }


AT = datetime(2026, 3, 10, 22, tzinfo=UTC)
STATUS = SymbolStatus(
    "AAA",
    1,
    "stock",
    None,
    D("2026-03-02"),
    D("2026-03-10"),
    "complete",
    None,
    AT,
    "2026-03-10 18:00 ET",
    "r1",
    "alpaca",
    0,
)
REPORTS = {
    "status": status_lines(STATUS),
    "summary": summary_lines({"current": 1}, {"refresh": {"result": "succeeded", "ended_at": AT}}),
    "calendar": calendar_lines(
        [
            {
                "date": "2026-03-10",
                "open_et": "09:30",
                "close_et": "16:00",
                "open_utc": "13:30",
                "close_utc": "20:00",
                "early_close": False,
            }
        ]
    ),
    "quarantine list": quarantine_lines([]),
}


@pytest.mark.tc("TC-185")
@pytest.mark.parametrize("report", list(REPORTS))
def test_each_report_ends_with_disclaimer(report: str) -> None:
    assert render_text(REPORTS[report]).rstrip("\n").endswith("Not investment advice.")
