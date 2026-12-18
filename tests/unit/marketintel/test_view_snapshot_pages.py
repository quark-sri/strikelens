"""Page models of Rotation, Macro, Cross-asset and posture, and Sentiment (tasks T094 to T097).

The snapshots are built in memory. The cases are support tests: the TC rows of these pages
are bound in the final view check (T098)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from strikelens.marketintel.domain import (
    CrossAssetSignal,
    MacroEvent,
    MacroItem,
    MarketSnapshot,
    PostureResult,
    PostureValue,
    Quadrant,
    RotationRank,
    SectionStatus,
    SentimentReading,
    TermState,
    TrendState,
    Vote,
)
from strikelens.view.pages import cross_asset, macro, rotation, sentiment
from strikelens.view.snapshot_data import (
    CrossAssetData,
    MacroData,
    RotationData,
    SentimentData,
)

DAY = date(2026, 3, 10)
NOW = datetime(2026, 3, 11, 12, 0, tzinfo=UTC)


def snapshot(**fields: object) -> MarketSnapshot:
    base: dict[str, object] = {
        "data_date": DAY,
        "config_version": "cfg1",
        "revision": 2,
        "run_id": "01JRUN",
        "created_at": NOW,
        "usable_from": NOW,
        "source_as_of": NOW,
        "regime": None,
        "breadth": (),
        "rotation": (),
        "cross_asset": (),
        "macro": (),
        "sentiment": None,
        "posture": None,
        "sections": {},
    }
    return MarketSnapshot(**{**base, **fields})  # type: ignore[arg-type]


def rank(symbol: str, n: int, kind: str = "sector", momentum: float | None = 1.234) -> RotationRank:
    return RotationRank(
        DAY,
        kind,  # type: ignore[arg-type]
        symbol,
        {20: 1.0},
        {20: 1.0},
        (60,),
        1.005,
        momentum,
        n,
        None if n == 1 else n - 1,
        Quadrant.LEADING,
    )


@pytest.mark.tc("support")
def test_rotation_page_has_a_table_for_each_group_sorted_by_rank_and_a_quadrant_chart() -> None:
    ranks = (rank("XLK", 2), rank("XLE", 1), rank("SMH", 1, "industry", None))
    model = rotation.build(RotationData(snapshot(rotation=ranks)))
    assert [t.name for t in model.tables] == ["Sector rotation", "Industry rotation"]
    sector = model.tables[0]
    assert [row[0] for row in sector.rows] == ["XLE", "XLK"]
    assert sector.rows[0][3] == 1.01  # rs score, half up, 2 decimals
    assert sector.rows[0][4] == 1.23
    assert sector.rows[0][6] == "60"
    assert set(model.charts[0].series) == {"XLK", "XLE"}  # no momentum, no point
    assert dict(model.header)["data date"] == "2026-03-10"
    assert model.footer == "Not investment advice."


@pytest.mark.tc("support")
def test_rotation_not_available_shows_the_reason_and_no_table() -> None:
    snap = snapshot(
        sections={"rotation": SectionStatus.NOT_AVAILABLE},
        section_reasons={"rotation": "no sector bars"},
    )
    model = rotation.build(RotationData(snap))
    assert model.tables == ()
    assert model.messages == ("rotation: not available", "no sector bars")


@pytest.mark.tc("support")
def test_macro_page_shows_items_as_stored_and_events_by_date() -> None:
    item = MacroItem(
        DAY,
        "dgs10",
        Decimal("4.2500"),
        date(2026, 3, 9),
        date(2026, 3, 10),
        Decimal("0.0100"),
        None,
        0,
        0,
    )
    events = (
        MacroEvent("b", "release", "CPI", date(2026, 3, 12), None, True, "scheduled", "fred", NOW),
        MacroEvent(
            "a",
            "fed_meeting",
            None,
            date(2026, 3, 11),
            None,
            True,
            "scheduled",
            "fed_calendar_file",
            NOW,
        ),
    )
    model = macro.build(MacroData(snapshot(macro=(item,)), events))
    assert model.tables[0].rows[0][1] == Decimal("4.2500")  # shown as stored
    assert [r[0] for r in model.tables[1].rows] == [date(2026, 3, 11), date(2026, 3, 12)]


@pytest.mark.tc("support")
def test_macro_page_with_no_items_says_so() -> None:
    model = macro.build(MacroData(snapshot(), ()))
    assert model.tables == ()
    assert model.messages == ("macro: no result for this date",)


@pytest.mark.tc("support")
def test_cross_asset_page_shows_assets_posture_votes_and_missing_inputs() -> None:
    signal = CrossAssetSignal(
        DAY, "gold", "GLD", Decimal("190.10"), TrendState.UPTREND, {21: 0.5, 63: 1.25}, DAY
    )
    posture = PostureResult(
        DAY,
        PostureValue.NEUTRAL,
        1,
        (Vote("vix", 18.0, 1), Vote("credit", None, None, "no data")),
        ("credit",),
    )
    model = cross_asset.build(CrossAssetData(snapshot(cross_asset=(signal,), posture=posture)))
    assert dict(model.header)["posture"] == "neutral (total 1)"
    assets, votes = model.tables
    assert assets.columns[-2:] == ("change 21", "change 63")  # the stored periods
    assert assets.rows[0][5:] == (0.5, 1.3)  # percents: 1 decimal, half up
    assert votes.rows[1][2] == "no_vote"
    assert model.messages == ("missing inputs: credit",)


@pytest.mark.tc("support")
def test_sentiment_page_rounds_percentiles_and_draws_the_term_structure() -> None:
    reading = SentimentReading(
        DAY,
        Decimal("15.1"),
        Decimal("16.2"),
        Decimal("18.3"),
        None,
        TermState.CONTANGO,
        0.8851,
        41.25,
        Decimal("0.91"),
        0.9051,
        55.55,
        ("high_pc",),
    )
    model = sentiment.build(SentimentData(snapshot(sentiment=reading)))
    row = model.tables[0].rows[0]
    assert row[4] == "contango"
    assert row[5] == 0.89
    assert row[6] == 41.3
    assert row[9] == 55.6
    assert row[10] == "high_pc"
    assert [x for x, _ in model.charts[0].series["vix"]] == ["9d", "30d", "3m"]


@pytest.mark.tc("support")
def test_sentiment_without_a_reading_is_not_available() -> None:
    model = sentiment.build(SentimentData(snapshot()))
    assert model.tables == ()
    assert model.messages[0] == "sentiment: not available"
