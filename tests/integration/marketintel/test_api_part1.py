"""Support tests of the read API, first part (task T090). The TC-120..TC-124 tests are in T063."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from strikelens.marketintel import api
from strikelens.marketintel.domain import (
    Notice,
    NoticeCode,
    RunKind,
    RunResult,
    SectionStatus,
    TrendState,
    VolState,
)
from strikelens.marketintel.store.db import IntelStore
from tests.fakes import FakeClock
from tests.marketintel.builders import IntelStoreBuilder

D1 = date(2026, 3, 9)
D2 = date(2026, 3, 10)
D3 = date(2026, 3, 11)


def _build(path: Path, clock: FakeClock) -> None:
    """A store with snapshots of version cfg1 and one snapshot of version cfg2."""
    with IntelStore.open(path, writer=True, clock=clock) as store:
        b = IntelStoreBuilder(store, clock)
        b.snapshot(D1, "cfg1", 1, regime=True, breadth=("SP500", "NDX"))
        b.snapshot(D2, "cfg1", 1, regime=True, breadth=("SP500",))
        clock.advance(timedelta(minutes=1))
        b.snapshot(D2, "cfg1", 2, regime=True, breadth=("SP500",))
        b.snapshot(D3, "cfg2", 1, regime=True)
        clock.advance(timedelta(minutes=1))
        b.run(kind=RunKind.BRIEF, result=RunResult.FAILED, run_id="late-run")


@pytest.fixture
def populated(intel_store_path: Path, clock: FakeClock) -> Path:
    _build(intel_store_path, clock)
    return intel_store_path


@pytest.mark.tc("support")
def test_functions_read_a_store_with_snapshots(populated: Path, clock: FakeClock) -> None:
    with api.use_store(populated, config_version="cfg1", clock=clock):
        assert api.latest_data_date() == D2
        snap = api.get_snapshot(D2)
        assert snap is not None
        assert snap.revision == 2
        assert snap.config_version == "cfg1"
        assert snap.sections == {"regime": SectionStatus.OK}
        assert snap.regime is not None
        assert snap.regime.trend is TrendState.UPTREND
        assert snap.regime.vol is VolState.NORMAL
        assert [b.index_code for b in snap.breadth] == ["SP500"]
        assert snap.created_at.tzinfo is not None
        assert snap.usable_from == datetime(2026, 3, 11, 13, 30, tzinfo=UTC)  # the next open
        regime = api.get_regime(D1)
        assert regime is not None
        assert regime.start == D1
        history = api.get_regime_history(D1, D3)
        assert [r.data_date for r in history] == [D1, D2]
        assert api.get_regime_changes(D1, D3) == ()
        assert [b.data_date for b in api.get_breadth(D1, D3, "SP500")] == [D1, D2]
        assert [b.data_date for b in api.get_breadth(D1, D3, "NDX")] == [D1]
        runs = api.list_runs()
        assert runs[0].run_id == "late-run"
        assert len(runs) == 5
        assert [r.run_id for r in api.list_runs(kind="brief")] == ["late-run"]
        assert len(api.list_runs(limit=2)) == 2


@pytest.mark.tc("support")
def test_known_at_gives_the_revision_made_at_that_time(populated: Path, clock: FakeClock) -> None:
    with api.use_store(populated, config_version="cfg1", clock=clock):
        before = datetime(2000, 1, 1, tzinfo=UTC)
        assert api.latest_data_date(known_at=before) is None
        assert api.get_snapshot(D2, known_at=before) is None
        assert api.get_regime_history(D1, D3, known_at=before) == ()
        latest = api.get_snapshot(D2)
        assert latest is not None and latest.revision == 2
        first = api.get_snapshot(D2, known_at=datetime(2026, 3, 10, 21, 30, tzinfo=UTC))
        assert first is not None and first.revision == 1


@pytest.mark.tc("support")
def test_no_snapshot_gives_none_or_empty(intel_store_path: Path, clock: FakeClock) -> None:
    with IntelStore.open(intel_store_path, writer=True, clock=clock):
        pass
    with api.use_store(intel_store_path, config_version="cfg1", clock=clock):
        assert api.latest_data_date() is None
        assert api.get_snapshot(D1) is None
        assert api.get_regime(D1) is None
        assert api.get_regime_history(D1, D3) == ()
        assert api.get_regime_changes(D1, D3) == ()
        assert api.get_breadth(D1, D3, "SP500") == ()
        assert api.list_runs() == ()


@pytest.mark.tc("support")
def test_another_config_version_is_not_seen(populated: Path, clock: FakeClock) -> None:
    with api.use_store(populated, config_version="cfg1", clock=clock):
        assert api.get_snapshot(D3) is None
        assert api.get_regime(D3) is None
        assert api.get_snapshot(D3, config_version="cfg2") is not None
        assert api.latest_data_date(config_version="cfg2") == D3
        assert api.latest_data_date(config_version="cfg3") is None
    with api.use_store(populated, config_version="cfg2", clock=clock):
        assert api.latest_data_date() == D3
        assert [r.data_date for r in api.get_regime_history(D1, D3)] == [D3]


@pytest.mark.tc("support")
def test_missing_file_raises_store_unavailable(tmp_path: Path, clock: FakeClock) -> None:
    with api.use_store(tmp_path / "none.duckdb", config_version="cfg1", clock=clock):
        with pytest.raises(api.StoreUnavailableError):
            api.latest_data_date()
        with pytest.raises(api.StoreUnavailableError):
            api.list_runs()


@pytest.mark.tc("support")
def test_busy_store_raises_at_once_without_retries(
    populated: Path, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_sleep(seconds: float) -> None:
        raise AssertionError(f"slept {seconds} seconds")

    monkeypatch.setattr("strikelens.marketintel.runtime.time.sleep", no_sleep)
    with (
        IntelStore.open(populated, writer=True, clock=clock),
        api.use_store(populated, config_version="cfg1", clock=clock),
    ):
        with pytest.raises(api.StoreBusyError):
            api.get_snapshot(D1, busy_retry_seconds=())
        with pytest.raises(api.StoreBusyError):
            api.list_runs(busy_retry_seconds=())


@pytest.mark.tc("support")
def test_store_is_closed_after_each_call(populated: Path, clock: FakeClock) -> None:
    with api.use_store(populated, config_version="cfg1", clock=clock):
        calls = (
            lambda: api.latest_data_date(),
            lambda: api.get_snapshot(D1),
            lambda: api.get_regime(D1),
            lambda: api.get_regime_history(D1, D3),
            lambda: api.get_regime_changes(D1, D3),
            lambda: api.get_breadth(D1, D3, "SP500"),
            lambda: api.list_runs(),
            lambda: api.get_snapshot(D1, config_version="none"),
        )
        for call in calls:
            call()
            with IntelStore.open(populated, writer=True, clock=clock):
                pass  # a writer opens the file right after the call


@pytest.mark.tc("support")
def test_regime_keeps_only_the_notices_of_its_inputs(
    intel_store_path: Path, clock: FakeClock
) -> None:
    def stale(symbol: str) -> dict[str, object]:
        return Notice(NoticeCode.STALE_DATA, f"{symbol} is stale.", (symbol,), (D1,)).to_json()

    short = Notice(NoticeCode.SHORT_HISTORY, "Short history.").to_json()
    with IntelStore.open(intel_store_path, writer=True, clock=clock) as store:
        IntelStoreBuilder(store, clock).snapshot(
            D1, regime=True, notices=[stale("SPY"), stale("XLE"), short]
        )
    with api.use_store(intel_store_path, config_version="cfg1", clock=clock):
        regime = api.get_regime(D1)
        assert regime is not None
        assert [(n.code, n.symbols) for n in regime.notices] == [
            (NoticeCode.STALE_DATA, ("SPY",)),
            (NoticeCode.SHORT_HISTORY, ()),
        ]
        snapshot = api.get_snapshot(D1)
        assert snapshot is not None and snapshot.regime is not None
        assert snapshot.regime.notices == regime.notices
        assert len(snapshot.notices) == 3  # the snapshot keeps all notices
        assert [r.notices for r in api.get_regime_history(D1, D1)] == [regime.notices]
    with api.use_store(intel_store_path, config_version="cfg1", clock=clock, benchmark="XLE"):
        other = api.get_regime(D1)
        assert other is not None
        assert [n.symbols for n in other.notices] == [("XLE",), ()]


@pytest.mark.tc("support")
def test_usable_from_skips_an_extra_closure(
    populated: Path, clock: FakeClock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With an extra closure on the next session, the snapshot is usable from the open of the
    session after it (the spec 001 calendar, FR-048a)."""
    example = Path(__file__).resolve().parents[3] / "config" / "marketdata.example.yaml"
    text = example.read_text(encoding="utf-8")
    config = tmp_path / "marketdata.yaml"
    config.write_text(text.replace("extra_closures: []", "extra_closures: [2026-03-11]"))
    monkeypatch.setenv("STRIKELENS_CONFIG", str(config))
    with api.use_store(populated, config_version="cfg1", clock=clock):
        snap = api.get_snapshot(D2)
    assert snap is not None
    assert snap.usable_from == datetime(2026, 3, 12, 13, 30, tzinfo=UTC)
