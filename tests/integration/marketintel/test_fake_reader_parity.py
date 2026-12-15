"""The fake spec 001 reader acts like the real read API (tasks T012; features/boundaries.feature).

One real store file is read through ``open_reader``. The fake holds the same data.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from strikelens.calendar.xnys import XnysCalendar
from strikelens.marketdata import api
from strikelens.marketdata.domain import TickerPeriod
from strikelens.marketdata.store.db import Store
from strikelens.marketdata.store.repositories import Repository
from tests.fakes import FakeCalendar, FakeClock
from tests.marketintel.fakes import FakeMarketReader

D = date.fromisoformat
LATE = datetime(2026, 3, 11, 21, 0, tzinfo=UTC)  # a bar retrieved after its close
BETA_KNOWN = datetime(2026, 3, 13, 21, 0, tzinfo=UTC)  # a member change
SESSIONS = [D(f"2026-03-{n:02d}") for n in (2, 3, 4, 5, 6, 9, 10, 11, 12)]
RENAMED_ON = D("2026-03-11")  # OLDX becomes NEWX
BETA_FROM = D("2026-03-13")
COVERAGE_FROM = D("2026-03-11")
SATURDAY = D("2026-03-14")  # members of Friday 2026-03-13 (BETA joins on it)


def _price(day: date, base: int) -> Decimal:
    return Decimal(base + day.day) + Decimal("0.25")


def _build_store(path: Path, clock: FakeClock) -> None:
    cal = XnysCalendar()
    first = SESSIONS[0]
    store = Store.open(path, writer=True, clock=clock)
    try:
        repo = Repository(store)

        def bar(
            sid: int, day: date, base: int, *, at: datetime | None = None, status: str = "clean"
        ) -> None:
            p = _price(day, base)
            repo.upsert_daily_bar(
                sid,
                day,
                (p, p, p, p),
                1000,
                source="test",
                retrieved_at=at or cal.open_close_utc(day)[1],
                run_id=None,
                quality_status=status,
            )

        def security(ticker: str) -> int:
            return repo.ensure_security(
                ticker,
                security_type="stock",
                name=ticker,
                source="test",
                retrieved_at=cal.open_close_utc(first)[1],
                valid_from=first,
            )

        alpha = security("ALPHA")
        for day in SESSIONS:
            if day == D("2026-03-04"):
                bar(alpha, day, 10, status="quarantined")
            elif day == D("2026-03-10"):
                bar(alpha, day, 10, at=LATE)
            else:
                bar(alpha, day, 10)
        moved = security("OLDX")  # renamed on RENAMED_ON
        for day in SESSIONS:
            bar(moved, day, 20)
        repo.close_ticker_period(moved, RENAMED_ON)
        repo.add_ticker_period(
            TickerPeriod("NEWX", moved, RENAMED_ON, None),
            source="test",
            retrieved_at=cal.open_close_utc(RENAMED_ON)[1],
        )
        beta = security("BETA")
        stamp = cal.open_close_utc(first)[1]
        repo.open_member("SP500", alpha, D("2026-01-02"), source="test", retrieved_at=stamp)
        repo.open_member("SP500", moved, D("2026-01-02"), source="test", retrieved_at=stamp)
        repo.open_member("SP500", beta, BETA_FROM, source="test", retrieved_at=BETA_KNOWN)
        repo.set_coverage("SP500", COVERAGE_FROM, "change_list")
    finally:
        store.close()


def _fake(clock: FakeClock) -> FakeMarketReader:
    cal = FakeCalendar.regular(D("2026-01-01"), D("2026-06-30"))
    fake = FakeMarketReader(cal, clock)

    def bar(
        symbol: str, day: date, base: int, *, at: datetime | None = None, q: bool = False
    ) -> None:
        fake.add_bar(symbol, day, _price(day, base), volume=1000, retrieved_at=at, quarantined=q)

    for day in SESSIONS:
        if day == D("2026-03-04"):
            bar("ALPHA", day, 10, q=True)
        elif day == D("2026-03-10"):
            bar("ALPHA", day, 10, at=LATE)
        else:
            bar("ALPHA", day, 10)
        bar("NEWX", day, 20)
    fake.add_alias("OLDX", "NEWX")
    fake.add_member("SP500", "ALPHA", D("2026-01-02"))
    fake.add_member("SP500", "OLDX", D("2026-01-02"), RENAMED_ON)
    fake.add_member("SP500", "NEWX", RENAMED_ON)
    fake.add_member("SP500", "BETA", BETA_FROM)
    fake.set_coverage("SP500", COVERAGE_FROM)
    return fake


def _bar_key(b: Any) -> tuple[Any, ...]:
    return (b.symbol, b.session_date, b.open, b.high, b.low, b.close, b.volume, b.retrieved_at)


@pytest.mark.tc("TC-154")
@pytest.mark.integration
@pytest.mark.parametrize(
    "as_of",
    [
        datetime(2026, 3, 10, 21, 30, tzinfo=UTC),
        datetime(2026, 3, 12, 21, 30, tzinfo=UTC),
        datetime(2026, 3, 16, 21, 30, tzinfo=UTC),
    ],
    ids=["2026-03-10", "2026-03-12", "2026-03-16"],
)
def test_fake_reader_acts_like_the_real_read_api(
    as_of: datetime,
    tmp_path: Path,
    config_dict: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Given one spec 001 store built with a quarantined bar, a renamed ticker, a bar retrieved
    # "2026-03-11T21:00:00Z" and a member change known "2026-03-13T21:00:00Z"
    clock = FakeClock(as_of)
    path = tmp_path / "marketdata.duckdb"
    _build_store(path, clock)
    data = dict(config_dict)
    data["store"] = {"path": str(path)}
    config_file = tmp_path / "marketdata.yaml"
    config_file.write_text(yaml.safe_dump(data), encoding="utf-8")
    monkeypatch.setenv("STRIKELENS_CONFIG", str(config_file))
    fake = _fake(clock)
    symbols = ["ALPHA", "OLDX", "NEWX", "NOPE"]
    start, end = SESSIONS[0], D("2026-03-16")
    # When the fake reader and the real read API through open_reader answer the same bar,
    # member and notice requests as of "<as_of>"
    with api.open_reader(path, clock=clock) as real:
        real_bars = real.get_daily_bars(
            symbols, start, end, adjustment=api.Adjustment.SPLITS, as_of=as_of
        )
        real_members = real.get_index_members("SP500", as_of.date())
        real_weekend = real.get_index_members("SP500", SATURDAY)
        with pytest.raises(api.InvalidRequestError):
            real.get_index_members("NOPE", as_of.date())
    fake_bars = fake.get_daily_bars(
        symbols, start, end, adjustment=api.Adjustment.SPLITS, as_of=as_of
    )
    fake_members = fake.get_index_members("SP500", as_of.date())
    fake_weekend = fake.get_index_members("SP500", SATURDAY)
    with pytest.raises(api.InvalidRequestError):
        fake.get_index_members("NOPE", as_of.date())
    # Then both give the same bars, members and notices
    assert [_bar_key(b) for b in fake_bars.bars] == [_bar_key(b) for b in real_bars.bars]
    assert fake_bars.notices == real_bars.notices
    assert fake_bars.last_complete_session == real_bars.last_complete_session
    assert fake_bars.as_of == real_bars.as_of
    assert fake_members.symbols == real_members.symbols
    assert fake_members.notices == real_members.notices
    # A date that is not a session gives the members of the last session before it (FR-014).
    assert fake_weekend.symbols == real_weekend.symbols
    assert fake_weekend.notices == real_weekend.notices
    # The data has bars, notices and members: the case is not empty on both sides.
    assert real_bars.bars
    assert any(n.code.value == "QUARANTINED_GAP" for n in real_bars.notices)
