"""A quarantined corporate action (tasks T053; features/adjustment.feature TC-162)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from strikelens.marketdata.adjustment import AdjAction, PriceBar, adjust
from strikelens.marketdata.api import select_actions
from strikelens.marketdata.domain import NoticeCode

T0 = datetime(2024, 6, 1, tzinfo=UTC)


@pytest.mark.tc("TC-162")
def test_quarantined_action_is_not_used() -> None:
    p = Decimal("400.0000")
    raw = [PriceBar(date(2024, 6, 7), p, p, p, p, 100)]
    split = AdjAction("split", date(2024, 6, 10), split_from=1, split_to=4, known_at=T0)
    used, notice = select_actions("AAA", [(7, split)], quarantined={7})
    assert used == []
    assert adjust(raw, used, "splits")[0].close == Decimal("400.000000")
    assert notice is not None
    assert (notice.code, notice.symbols, notice.dates) == (
        NoticeCode.QUARANTINED_ACTION,
        ("AAA",),
        (date(2024, 6, 10),),
    )


@pytest.mark.tc("support")
def test_action_that_is_not_quarantined_is_used() -> None:
    split = AdjAction("split", date(2024, 6, 10), split_from=1, split_to=4, known_at=T0)
    assert select_actions("AAA", [(7, split)], quarantined=set()) == ([split], None)
