"""Support tests for ``IntelStoreBuilder`` (tasks T006)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from strikelens.marketintel.store import repositories as repo
from strikelens.marketintel.store.db import IntelStore
from tests.fakes import FakeCalendar, FakeClock
from tests.marketintel.builders import IntelStoreBuilder

pytestmark = [pytest.mark.integration, pytest.mark.tc("support")]

DAY = date(2026, 3, 10)


def test_snapshot_revisions_read_latest(intel_store: IntelStore, clock: FakeClock) -> None:
    builder = IntelStoreBuilder(intel_store, clock)
    keys = builder.snapshot_with_revisions(DAY, 3, regime=True, breadth=["SPX"], posture="neutral")
    latest = repo.latest_snapshot(intel_store, DAY, "cfg1")
    assert latest is not None
    assert latest["revision"] == 3
    assert [k.revision for k in keys] == [1, 2, 3]
    assert len(repo.read_results(intel_store, "regime", keys[0])) == 1
    assert [r["index_code"] for r in repo.read_results(intel_store, "breadth", keys[2])] == ["SPX"]
    assert repo.read_results(intel_store, "risk_posture", keys[1])[0]["result"] == "neutral"


def test_history_writes_one_snapshot_per_session(intel_store: IntelStore, clock: FakeClock) -> None:
    builder = IntelStoreBuilder(intel_store, clock)
    calendar = FakeCalendar.regular(date(2026, 3, 2), date(2026, 3, 13))
    keys = builder.history("cfg2", date(2026, 3, 2), date(2026, 3, 13), calendar)
    assert len(keys) == 10
    row = intel_store.one("SELECT count(*) FROM snapshot WHERE config_version = 'cfg2'")
    assert row == (10,)
    assert repo.latest_snapshot(intel_store, date(2026, 3, 7), "cfg2") is None
    assert clock.now().isoformat() == "2026-03-10T21:30:00+00:00"


def test_brief_versions(intel_store: IntelStore, clock: FakeClock) -> None:
    builder = IntelStoreBuilder(intel_store, clock)
    assert builder.brief(DAY, 2, content="one two three") == (DAY, 2)
    latest = repo.latest_brief(intel_store, DAY)
    assert latest is not None
    assert latest["version"] == 2
    assert latest["word_count"] == 3
    assert repo.latest_brief(intel_store, DAY + timedelta(days=1)) is None
