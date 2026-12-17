"""Support tests for the intel store (tasks T017)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb
import pytest

from strikelens.marketintel.domain import RunKind, RunResult, RunTrigger
from strikelens.marketintel.ports import CancelToken, StepCancelled
from strikelens.marketintel.store import repositories as repo
from strikelens.marketintel.store.db import (
    IntelStore,
    StoreBusyError,
    StoreUnavailableError,
    open_with_retries,
)
from tests.fakes import FakeClock

pytestmark = [pytest.mark.integration, pytest.mark.tc("support")]

NOW = datetime(2026, 3, 10, 21, 30, tzinfo=UTC)
DAY = date(2026, 3, 10)


class RecordingSleeper:
    def __init__(self) -> None:
        self.calls: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.calls.append(seconds)


def _open(path: Path) -> IntelStore:
    return IntelStore.open(path, writer=True, clock=FakeClock(NOW))


def test_schema_applies_twice(tmp_path: Path) -> None:
    path = tmp_path / "intel.duckdb"
    _open(path).close()
    with _open(path) as store:
        assert store.one("SELECT count(*) FROM snapshot") == (0,)


def test_snapshot_revision_round_trip(tmp_path: Path) -> None:
    with _open(tmp_path / "intel.duckdb") as store:
        repo.start_run(
            store,
            run_id="R1",
            kind=RunKind.ANALYSIS,
            trigger=RunTrigger.MANUAL,
            config_version="c1",
        )
        repo.end_run(store, "R1", result=RunResult.OK, counts={"written": 2}, data_date=DAY)
        run = repo.get_run(store, "R1")
        assert run is not None
        assert run["counts"] == {"written": 2}
        assert run["ended_at"] == NOW
        assert repo.next_revision(store, DAY, "c1") == 1
        key = repo.SnapshotKey(DAY, "c1", 1)
        repo.insert_snapshot(
            store,
            key,
            input_fingerprint="fp1",
            run_id="R1",
            source_as_of=NOW,
            macro_point_in_time=True,
            sections={"regime": {"status": "ok"}},
            notices=[{"code": "STALE_DATA"}],
        )
        repo.insert_results(
            store,
            "risk_posture",
            key,
            [{"result": "neutral", "total": 0, "votes": [{"input": "x"}], "missing_inputs": []}],
        )
        assert repo.next_revision(store, DAY, "c1") == 2
        snap = repo.latest_snapshot(store, DAY, "c1")
        assert snap is not None
        assert snap["revision"] == 1
        assert snap["sections"] == {"regime": {"status": "ok"}}
        assert repo.find_snapshot_by_fingerprint(store, DAY, "c1", "fp1") is not None
        assert repo.find_snapshot_by_fingerprint(store, DAY, "c1", "other") is None
        assert repo.latest_snapshot(store, DAY, "c1", at_or_before=NOW) is not None
        before = datetime(2026, 3, 10, 21, 0, tzinfo=UTC)
        assert repo.latest_snapshot(store, DAY, "c1", at_or_before=before) is None
        rows = repo.read_results(store, "risk_posture", key)
        assert rows[0]["votes"] == [{"input": "x"}]


def test_decimal_round_trip(tmp_path: Path) -> None:
    with _open(tmp_path / "intel.duckdb") as store:
        repo.upsert_macro_observation(
            store,
            {
                "series_id": "DGS10",
                "period_date": DAY,
                "realtime_start": DAY,
                "realtime_end": None,
                "value": Decimal("4.123456"),
                "source": "fred",
                "retrieved_at": NOW,
            },
        )
        repo.upsert_vix_value(
            store,
            {
                "index_code": "VIX",
                "session_date": DAY,
                "close": Decimal("17.250000"),
                "source": "cboe",
                "retrieved_at": NOW,
            },
        )
        assert repo.macro_observations(store, "DGS10")[0]["value"] == Decimal("4.123456")
        assert repo.vix_values(store, "VIX")[0]["close"] == Decimal("17.250000")


def test_second_writer_is_busy(tmp_path: Path) -> None:
    path = tmp_path / "intel.duckdb"
    with _open(path), pytest.raises(StoreBusyError):
        _open(path)


def test_read_only_missing_file(tmp_path: Path) -> None:
    with pytest.raises(StoreUnavailableError):
        IntelStore.open(tmp_path / "none.duckdb", writer=False, clock=FakeClock(NOW))


def test_cancelled_token_stops_before_open(tmp_path: Path) -> None:
    token = CancelToken()
    token.cancel()
    path = tmp_path / "intel.duckdb"
    with pytest.raises(StepCancelled):
        IntelStore.open(path, writer=True, clock=FakeClock(NOW), cancel=token)
    assert not path.exists()


def test_open_with_retries_sleeps_in_turn(tmp_path: Path) -> None:
    path = tmp_path / "intel.duckdb"
    failures = [2]

    def busy_check() -> None:
        if failures[0] > 0:
            failures[0] -= 1
            raise StoreBusyError("held")

    sleeper = RecordingSleeper()
    store = open_with_retries(
        lambda: IntelStore.open(path, writer=True, clock=FakeClock(NOW), busy_check=busy_check),
        [1, 2],
        sleeper,
        CancelToken(),
    )
    store.close()
    assert sleeper.calls == [1, 2]


def test_reader_while_writer_open_is_busy(tmp_path: Path) -> None:
    path = tmp_path / "intel.duckdb"
    with _open(path), pytest.raises(StoreBusyError):
        IntelStore.open(path, writer=False, clock=FakeClock(NOW))


def test_writer_while_reader_open_is_busy(tmp_path: Path) -> None:
    path = tmp_path / "intel.duckdb"
    _open(path).close()
    with (
        IntelStore.open(path, writer=False, clock=FakeClock(NOW)),
        pytest.raises(StoreBusyError),
    ):
        _open(path)
    assert not path.with_name(path.name + ".lock").exists()


def test_open_with_retries_retries_mode_conflict(tmp_path: Path) -> None:
    path = tmp_path / "intel.duckdb"
    writer = _open(path)
    sleeper = RecordingSleeper()
    with pytest.raises(StoreBusyError):
        open_with_retries(
            lambda: IntelStore.open(path, writer=False, clock=FakeClock(NOW)),
            [1, 2],
            sleeper,
            None,
        )
    assert sleeper.calls == [1, 2]
    writer.close()
    reader = IntelStore.open(path, writer=False, clock=FakeClock(NOW))
    with pytest.raises(StoreBusyError):
        open_with_retries(lambda: _open(path), [3], sleeper, None)
    assert sleeper.calls == [1, 2, 3]
    reader.close()


def test_external_values_are_decimal(tmp_path: Path) -> None:
    with _open(tmp_path / "intel.duckdb") as store:
        key = repo.SnapshotKey(DAY, "c1", 1)
        rows = [
            {
                "asset": "gold",
                "instrument": "GLD",
                "value": Decimal("1.234567"),
                "trend_state": None,
                "change_by_period": {},
                "value_date": DAY,
                "notices": [],
            }
        ]
        repo.insert_results(store, "cross_asset_signal", key, rows)
        out = repo.read_results(store, "cross_asset_signal", key)
        assert out[0]["value"] == Decimal("1.234567")
        repo.insert_results(
            store,
            "sentiment_reading",
            key,
            [
                {
                    "vix_30d": Decimal("17.250000"),
                    "pc_ratio": Decimal("0.810000"),
                    "pc_ma10": 0.8,
                    "term_state": "contango",
                    "flags": [],
                    "notices": [],
                }
            ],
        )
        row = repo.read_results(store, "sentiment_reading", key)[0]
        assert row["vix_30d"] == Decimal("17.250000")
        assert row["pc_ratio"] == Decimal("0.810000")
        assert row["pc_ma10"] == 0.8


def test_enum_checks_reject_bad_values(tmp_path: Path) -> None:
    with _open(tmp_path / "intel.duckdb") as store:
        with pytest.raises(duckdb.Error):
            store.conn.execute(
                "INSERT INTO intel_run (run_id, kind, trigger, config_version, started_at) "
                "VALUES ('x', 'refresh', 'manual', 'c', now())"
            )
        repo.start_run(
            store,
            run_id="R1",
            kind=RunKind.BRIEF,
            trigger=RunTrigger.SCHEDULE_CATCH_UP,
            config_version="c",
        )
        with pytest.raises(duckdb.Error):
            store.conn.execute("UPDATE intel_run SET result = 'done' WHERE run_id = 'R1'")
        with pytest.raises(duckdb.Error):
            repo.insert_results(
                store,
                "risk_posture",
                repo.SnapshotKey(DAY, "c", 1),
                [{"result": "maybe", "votes": [], "missing_inputs": []}],
            )
        with pytest.raises(duckdb.Error):
            store.conn.execute(
                "INSERT INTO snapshot VALUES "
                "(?, 'c', 0, 'f', 'R1', now(), now(), true, '{}', '[]')",
                [DAY],
            )
        with pytest.raises(duckdb.Error):
            store.conn.execute(
                "INSERT INTO brief VALUES (?, 0, ?, 'c', 'R1', now(), false, false, NULL, 'x', 1)",
                [DAY, DAY],
            )


def test_json_encoding_of_special_values(tmp_path: Path) -> None:
    with _open(tmp_path / "intel.duckdb") as store:
        repo.start_run(
            store,
            run_id="R1",
            kind=RunKind.ANALYSIS,
            trigger=RunTrigger.MANUAL,
            config_version="c",
        )
        repo.end_run(
            store,
            "R1",
            result=RunResult.PARTIAL,
            counts={"d": Decimal("1.5"), "day": DAY, "nan": float("nan"), "inf": [float("inf")]},
        )
        run = repo.get_run(store, "R1")
        assert run is not None
        assert run["counts"] == {"d": "1.5", "day": "2026-03-10", "nan": None, "inf": [None]}


def test_write_snapshot_rolls_back_on_bad_result_row(tmp_path: Path) -> None:
    with _open(tmp_path / "intel.duckdb") as store:
        repo.start_run(
            store,
            run_id="R1",
            kind=RunKind.ANALYSIS,
            trigger=RunTrigger.MANUAL,
            config_version="c1",
        )
        key = repo.SnapshotKey(DAY, "c1", 1)
        common: dict[str, Any] = {
            "input_fingerprint": "fp",
            "run_id": "R1",
            "source_as_of": NOW,
            "macro_point_in_time": True,
            "sections": {},
            "notices": [],
        }
        good = {"result": "neutral", "total": 0, "votes": [], "missing_inputs": []}
        with pytest.raises(duckdb.Error, match=r"CHECK|constraint"):
            repo.write_snapshot(
                store, key, **common, results={"risk_posture": [{**good, "result": "bad"}]}
            )
        assert store.one("SELECT count(*) FROM snapshot") == (0,)
        repo.write_snapshot(store, key, **common, results={"risk_posture": [good]})
        assert store.one("SELECT count(*) FROM snapshot") == (1,)
        assert len(repo.read_results(store, "risk_posture", key)) == 1


def test_bad_schema_version_closes_and_read_only_checks(tmp_path: Path) -> None:
    path = tmp_path / "intel.duckdb"
    with _open(path) as store:
        store.conn.execute("UPDATE schema_meta SET version = 99")
    with pytest.raises(StoreUnavailableError):
        _open(path)
    with pytest.raises(StoreUnavailableError):
        IntelStore.open(path, writer=False, clock=FakeClock(NOW))
    # The connections are closed: a writer can open after the version is fixed.
    conn = duckdb.connect(str(path))
    conn.execute("UPDATE schema_meta SET version = 1")
    conn.close()
    _open(path).close()


def test_regime_changes_use_the_latest_snapshot_revision(tmp_path: Path) -> None:
    with _open(tmp_path / "intel.duckdb") as store:
        repo.start_run(
            store,
            run_id="R1",
            kind=RunKind.ANALYSIS,
            trigger=RunTrigger.MANUAL,
            config_version="c1",
        )
        common: dict[str, Any] = {
            "run_id": "R1",
            "source_as_of": NOW,
            "macro_point_in_time": True,
            "sections": {},
            "notices": [],
        }
        change = {"old_regime": "uptrend, low", "new_regime": "sideways, low", "reasons": []}
        repo.write_snapshot(
            store,
            repo.SnapshotKey(DAY, "c1", 1),
            input_fingerprint="a",
            results={"regime_change": [change]},
            **common,
        )
        assert len(repo.regime_changes(store, "c1", DAY, DAY)) == 1
        repo.write_snapshot(
            store, repo.SnapshotKey(DAY, "c1", 2), input_fingerprint="b", results={}, **common
        )
        # Revision 2 is the latest and has no change: the old change must not show.
        assert repo.regime_changes(store, "c1", DAY, DAY) == []
