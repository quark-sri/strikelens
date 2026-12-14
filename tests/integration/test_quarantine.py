"""Quarantine in runs and owner decisions (tasks T055).

TC-067 (features/backfill.feature); TC-084, TC-086, TC-087, TC-088, TC-171
(features/quarantine.feature).
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from strikelens.config.marketdata import MarketDataConfig
from strikelens.marketdata.api import MarketDataReader
from strikelens.marketdata.domain import RawAction, RawBar, SourceFinding
from strikelens.marketdata.ingest.backfill import IngestContext, run_backfill
from strikelens.marketdata.quality.quarantine import (
    InvalidTransitionError,
    Quarantine,
    ReplaceRejectedError,
)
from strikelens.marketdata.store.db import Store
from tests.fakes import FakeCalendar, FakeClock, FakeCorporateActionSource, FakeDailyBarSource
from tests.ingest_support import OLD, bar, bars_for, make_ctx

D = date.fromisoformat
N = Decimal
NOW = datetime(2026, 3, 10, 22, 0, tzinfo=UTC)
DAY = date(2026, 3, 10)
CAL = FakeCalendar.regular(date(2026, 3, 2), date(2026, 3, 13))
FIXTURE = Path(__file__).parents[1] / "fixtures" / "quality" / "defects.json"


def ingest_bad_bar(store: Store, config: MarketDataConfig) -> tuple[IngestContext, str]:
    """AAA has good bars from 2026-03-02 and a bar with H 9.0000 and L 10.0000 on 2026-03-10."""
    clock = FakeClock(NOW)
    days = [s.day for s in CAL.sessions(date(2026, 3, 2), date(2026, 3, 9))]
    data = [
        *bars_for("AAA", days),
        bar("AAA", DAY, "9.5000", open_="9.5000", high="9.0000", low="10.0000"),
    ]
    ctx = make_ctx(
        store, config, clock, CAL, FakeDailyBarSource("fake", data, clock=clock, calendar=CAL)
    )
    report = run_backfill(ctx, symbols=["AAA"], start=date(2026, 3, 2))
    return ctx, str(report.run_id)


def read_days(ctx: IngestContext, as_of: datetime | None = None) -> list[date]:
    reader = MarketDataReader(ctx.repo.store, CAL, ctx.clock)
    result = reader.get_daily_bars(["AAA"], date(2026, 3, 2), DAY, adjustment="raw", as_of=as_of)
    return [b.session_date for b in result.bars]


@pytest.mark.tc("TC-084")
@pytest.mark.tc("TC-067")
def test_quarantine_item_has_check_reason_values_and_time(
    store: Store, config: MarketDataConfig
) -> None:
    ctx, run_id = ingest_bad_bar(store, config)
    items = ctx.repo.open_items()
    assert [(i["check_name"], i["severity"], i["reason"]) for i in items] == [
        ("invalid_ohlc", "quarantine", "invalid OHLC values")
    ]
    item = ctx.repo.get_item(int(items[0]["item_id"]))
    assert item is not None
    assert {k: item["values"][k] for k in ("open", "high", "low", "close")} == {
        "open": "9.5000",
        "high": "9.0000",
        "low": "10.0000",
        "close": "9.5000",
    }
    assert (item["found_at"], item["run_id"]) == (NOW, run_id)
    sid = ctx.repo.resolve("AAA", DAY)
    assert sid is not None
    row = ctx.repo.get_daily_bar(sid, DAY)
    assert row is not None and row[7] == "quarantined"
    assert DAY not in read_days(ctx)  # TC-067: the read does not return the bar


@pytest.mark.tc("TC-086")
def test_owner_accept_records_decision(store: Store, config: MarketDataConfig) -> None:
    ctx, _ = ingest_bad_bar(store, config)
    item_id = int(ctx.repo.open_items()[0]["item_id"])
    decided = datetime(2026, 3, 11, 14, 0, tzinfo=UTC)
    ctx.clock.set(decided)  # type: ignore[attr-defined]
    note = "vendor print confirmed on exchange site"
    Quarantine(ctx.repo).accept(item_id, user="owner1", note=note)
    item = ctx.repo.get_item(item_id)
    assert item is not None
    assert (item["status"], item["decided_by"], item["decided_at"], item["decision_note"]) == (
        "accepted",
        "owner1",
        decided,
        note,
    )
    sid = ctx.repo.resolve("AAA", DAY)
    assert sid is not None
    row = ctx.repo.get_daily_bar(sid, DAY)
    assert row is not None and row[7] == "accepted_by_owner"
    assert DAY in read_days(ctx)
    with pytest.raises(InvalidTransitionError):
        Quarantine(ctx.repo).accept(item_id, user="owner1", note="again")


@pytest.mark.tc("TC-087")
def test_owner_replace_keeps_old_values(store: Store, config: MarketDataConfig) -> None:
    ctx, _ = ingest_bad_bar(store, config)
    item_id = int(ctx.repo.open_items()[0]["item_id"])
    decided = datetime(2026, 3, 11, 14, 0, tzinfo=UTC)
    ctx.clock.set(decided)  # type: ignore[attr-defined]
    note = "corrected from exchange data"
    new = (N("10.0000"), N("10.5000"), N("9.8000"), N("10.2000"))
    Quarantine(ctx.repo).replace(item_id, user="owner1", note=note, prices=new, volume=500000)
    sid = ctx.repo.resolve("AAA", DAY)
    assert sid is not None
    row = ctx.repo.get_daily_bar(sid, DAY)
    assert row is not None
    assert (tuple(row[:5]), row[5], row[7]) == ((*new, 500000), "manual", "clean")
    revisions = store.query("SELECT old_values, new_values, changed_at FROM bar_revision")
    assert len(revisions) == 1
    old, new_values, changed_at = (
        json.loads(revisions[0][0]),
        json.loads(revisions[0][1]),
        revisions[0][2],
    )
    assert (old["high"], old["low"], new_values["close"], changed_at) == (
        "9.0000",
        "10.0000",
        "10.2000",
        decided,
    )
    item = ctx.repo.get_item(item_id)
    assert item is not None and (item["status"], item["decided_by"], item["decision_note"]) == (
        "replaced",
        "owner1",
        note,
    )
    assert DAY in read_days(ctx)


@pytest.mark.tc("TC-171")
@pytest.mark.parametrize(
    ("prices", "check"),
    [
        (("9.5000", "9.0000", "10.0000", "9.5000"), "invalid_ohlc"),
        (("10.0000", "10.0000", "0.0000", "0.0000"), "non_positive_price"),
    ],
)
def test_replacement_with_bad_values_is_rejected(
    store: Store, config: MarketDataConfig, prices: tuple[str, ...], check: str
) -> None:
    ctx, _ = ingest_bad_bar(store, config)
    item_id = int(ctx.repo.open_items()[0]["item_id"])
    p = tuple(N(x) for x in prices)
    with pytest.raises(ReplaceRejectedError) as err:
        Quarantine(ctx.repo).replace(item_id, user="owner1", note="fix", prices=p, volume=1)  # type: ignore[arg-type]
    assert check in err.value.checks
    item = ctx.repo.get_item(item_id)
    assert item is not None and item["status"] == "open"
    assert store.query("SELECT count(*) FROM bar_revision") == [(0,)]
    assert DAY not in read_days(ctx)


def _defects() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return data


@pytest.mark.tc("TC-088")
def test_all_known_defects_are_found(store: Store, config: MarketDataConfig) -> None:
    fx = _defects()
    clock = FakeClock(datetime.fromisoformat(fx["now"].replace("Z", "+00:00")))
    closed = tuple(D(d) for d in fx["closed"])
    cal = FakeCalendar.regular(D(fx["start"]), D("2026-01-02"), closed=closed)

    def raw(ticker: str, r: list[Any]) -> RawBar:
        return RawBar(
            ticker, D(r[0]), None, N(r[1]), N(r[2]), N(r[3]), N(r[4]), int(r[5]), "fake", OLD
        )

    bars = [raw(t, r) for t, rows in fx["bars"].items() for r in rows]
    fb_bars = [
        RawBar(t, D(d), None, N(c), N(c), N(c), N(c), 1000, "tiingo", OLD)
        for t, rows in fx["fallback_bars"].items()
        for d, c in rows
    ]

    def action(a: dict[str, Any], source: str) -> RawAction:
        return RawAction(
            a["ticker"],
            a["type"],
            D(a["ex_date"]),
            source,
            OLD,
            a.get("split_from"),
            a.get("split_to"),
        )

    findings = [
        SourceFinding(f["ticker"], f["check_name"], f["reason"], f["values"], "fake", OLD)
        for f in fx["source_findings"]
    ]
    ctx = IngestContext(
        **{
            **make_ctx(
                store,
                config,
                clock,
                cal,
                FakeDailyBarSource("fake", bars, clock=clock, calendar=cal, findings=findings),
                fallback=FakeDailyBarSource("tiingo", fb_bars, clock=clock, calendar=cal),
                actions=FakeCorporateActionSource(
                    "fake", [action(a, "fake") for a in fx["actions"]], clock=clock
                ),
            ).__dict__,
            "fallback_actions": FakeCorporateActionSource(
                "tiingo", [action(a, "tiingo") for a in fx["fallback_actions"]], clock=clock
            ),
        }
    )
    run_backfill(ctx, symbols=list(fx["bars"]), start=D(fx["start"]))

    repo = ctx.repo
    found = sorted(
        (repo.ticker_of(int(i["sid"])) or "?", i["check_name"], i["severity"], i["reason"])
        for i in repo.items(open_only=True)
    )
    expected = sorted((t, c, s, r) for _, t, c, s, r in fx["expected"])
    assert found == expected  # 14 findings, 0 extra
    dec = next(i for i in repo.items() if i["check_name"] == "too_many_decimals")
    assert dec["values"]["open"] == "10.12345"
    confirmed_sid = repo.resolve_latest(fx["confirmed"])
    assert confirmed_sid is not None
    status = store.query(
        "SELECT quality_status, quality_note FROM daily_bar WHERE sid = ? AND session_date = ?",
        [confirmed_sid, D("2026-01-02")],
    )
    assert status == [("confirmed_large_move", "large move confirmed by fallback source")]
    reader = MarketDataReader(store, cal, clock)
    result = reader.get_daily_bars(
        list(fx["bars"]), D(fx["start"]), D("2026-01-02"), adjustment="raw"
    )
    quarantined = set(
        store.query(
            "SELECT h.ticker, b.session_date FROM daily_bar b JOIN ticker_history h USING (sid) "
            "WHERE b.quality_status = 'quarantined'"
        )
    )
    assert quarantined and not {(b.symbol, b.session_date) for b in result.bars} & quarantined
    assert ("CONFIRMCO", D("2026-01-02")) in {(b.symbol, b.session_date) for b in result.bars}
