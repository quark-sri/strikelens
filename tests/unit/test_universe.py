"""Universe resolution (tasks T078; features/universe.feature TC-020, TC-021)."""

from __future__ import annotations

import pytest

from strikelens.marketdata.membership import resolve_universe, survivorship_notice

MEMBERS = {"SP500": ["AAA", "BBB"], "NDX": ["BBB", "CCC"], "R1000": ["AAA", "DDD"]}


@pytest.mark.tc("TC-020")
def test_universe_joins_members_etfs_and_watchlist() -> None:
    got = resolve_universe(
        MEMBERS, ["SP500", "NDX", "R1000"], ["SPY", "QQQ"], ["AAA", "SPY", "WWW"]
    )
    assert got == ["AAA", "BBB", "CCC", "DDD", "SPY", "QQQ", "WWW"]


@pytest.mark.tc("TC-021")
def test_index_list_limits_the_universe() -> None:
    got = resolve_universe(MEMBERS, ["SP500"], ["SPY", "QQQ"], ["AAA", "SPY"])
    assert got == ["AAA", "BBB", "SPY", "QQQ"]
    # The notice comes only from the configured indexes; ETFs have no coverage record.
    from datetime import date

    assert survivorship_notice({"SP500": date(2016, 12, 15)}, ["SP500"], date(2026, 3, 2)) is None
