"""Support tests for the market intelligence domain types."""

from __future__ import annotations

from datetime import date

import pytest

from strikelens.marketdata import api as md
from strikelens.marketintel.domain import (
    Notice,
    NoticeCode,
    PostureValue,
    RunKind,
    RunResult,
    RunTrigger,
    SectionStatus,
    TermState,
    TrendState,
    VolState,
)

pytestmark = [pytest.mark.unit, pytest.mark.tc("support")]


def test_enum_values_match_data_model() -> None:
    assert [e.value for e in TrendState] == ["uptrend", "sideways", "downtrend"]
    assert [e.value for e in VolState] == ["low", "normal", "high"]
    assert [e.value for e in TermState] == ["contango", "backwardation", "not_available"]
    assert [e.value for e in PostureValue] == ["risk_on", "neutral", "risk_off", "not_available"]
    assert [e.value for e in SectionStatus] == ["ok", "stale", "incomplete", "not_available"]
    assert [e.value for e in RunKind] == [
        "marketdata_refresh",
        "sources_refresh",
        "analysis",
        "history_build",
        "brief",
    ]
    assert [e.value for e in RunTrigger] == ["schedule", "schedule_catch_up", "manual"]
    assert [e.value for e in RunResult] == [
        "ok",
        "partial",
        "failed",
        "no_change",
        "market_closed",
        "timed_out",
    ]


def test_notice_json_round_trip() -> None:
    notice = Notice(
        NoticeCode.LATE_INPUT,
        "2 late bars",
        symbols=("AAPL", "MSFT"),
        dates=(date(2024, 3, 1), date(2024, 3, 4)),
    )
    data = notice.to_json()
    assert data == {
        "code": "LATE_INPUT",
        "text": "2 late bars",
        "symbols": ["AAPL", "MSFT"],
        "dates": ["2024-03-01", "2024-03-04"],
    }
    assert Notice.from_json(data) == notice


def test_notice_from_marketdata() -> None:
    old = md.Notice(md.NoticeCode.STALE_DATA, "stale", symbols=("SPY",), dates=(date(2024, 3, 1),))
    new = Notice.from_marketdata(old)
    assert new == Notice(
        NoticeCode.STALE_DATA, "stale", symbols=("SPY",), dates=(date(2024, 3, 1),)
    )
