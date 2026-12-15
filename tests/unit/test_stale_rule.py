"""Stale-data rule (tasks T066; features/read-api.feature TC-160)."""

from __future__ import annotations

from datetime import date

import pytest

from strikelens.marketdata.api import is_stale

D = date.fromisoformat


@pytest.mark.tc("TC-160")
@pytest.mark.parametrize(
    ("last_readable", "delisted_on", "request_end", "stale"),
    [
        ("2026-03-10", None, "2026-03-10", False),
        ("2026-03-09", None, "2026-03-10", True),
        ("2026-03-09", None, "2026-03-06", False),
        ("2019-05-31", "2019-05-31", "2026-03-10", False),
    ],
    ids=["AAA", "BBB", "CCC", "GGG"],
)
def test_stale_rule(
    last_readable: str, delisted_on: str | None, request_end: str, stale: bool
) -> None:
    delisted = D(delisted_on) if delisted_on else None
    assert is_stale(D(last_readable), D("2026-03-10"), D(request_end), delisted) is stale
