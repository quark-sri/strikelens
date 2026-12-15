"""Bar and action storage (tasks T037; features/storage.feature)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import duckdb
import pytest

from strikelens.marketdata.store.db import Store
from strikelens.marketdata.store.repositories import Repository

NOW = datetime(2026, 3, 10, 22, tzinfo=UTC)
DAY = date(2026, 3, 9)


def security(repo: Repository) -> int:
    return repo.create_security(security_type="stock", name="AAA", source="test", retrieved_at=NOW)


@pytest.mark.tc("TC-039")
def test_sub_penny_prices_are_exact(store: Store) -> None:
    repo = Repository(store)
    sid = security(repo)
    prices = (Decimal("0.1234"), Decimal("0.1300"), Decimal("0.0001"), Decimal("0.1234"))
    repo.upsert_daily_bar(sid, DAY, prices, 10, source="test", retrieved_at=NOW, run_id=None)
    row = repo.get_daily_bar(sid, DAY)
    assert row is not None
    assert tuple(row[:4]) == prices
    assert all(isinstance(x, Decimal) for x in row[:4])


INSERT_BAR = (
    "INSERT INTO daily_bar (sid, session_date, open, high, low, close, volume, source, "
    "retrieved_at) VALUES (1, DATE '2026-03-09', 1, 1, 1, 1, 1, 'test', "
    "TIMESTAMPTZ '2026-03-10 22:00:00+00')"
)
INSERT_SPLIT = (
    "INSERT INTO corporate_action (sid, action_type, ex_date, split_from, split_to, known_at, "
    "source, retrieved_at) VALUES (1, 'split', DATE '2024-06-10', 1, 10, "
    "TIMESTAMPTZ '2024-06-01 00:00:00+00', 'test', TIMESTAMPTZ '2024-06-01 00:00:00+00')"
)


@pytest.mark.tc("TC-040")
@pytest.mark.parametrize(
    ("sql", "table"),
    [(INSERT_BAR, "daily_bar"), (INSERT_SPLIT, "corporate_action")],
    ids=["daily-bar", "split"],
)
def test_duplicate_key_is_rejected(store: Store, sql: str, table: str) -> None:
    security(Repository(store))
    store.query(sql)
    with pytest.raises(duckdb.ConstraintException):
        store.query(sql)
    assert store.one(f"SELECT count(*) FROM {table}") == (1,)


@pytest.mark.tc("TC-151")
@pytest.mark.parametrize("missing", ["source", "retrieved_at"])
def test_bar_with_no_provenance_is_rejected(store: Store, missing: str) -> None:
    repo = Repository(store)
    sid = security(repo)
    kwargs: dict[str, object] = {"source": "test", "retrieved_at": NOW}
    kwargs[missing] = None
    p = Decimal("1.0000")
    with pytest.raises(duckdb.ConstraintException):
        repo.upsert_daily_bar(sid, DAY, (p, p, p, p), 1, run_id=None, **kwargs)  # type: ignore[arg-type]
    assert store.one("SELECT count(*) FROM daily_bar") == (0,)
