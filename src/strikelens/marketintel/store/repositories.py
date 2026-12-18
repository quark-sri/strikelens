"""Read and write functions of the intel store (data-model.md).

JSON columns go in with ``json.dumps`` and come out with ``json.loads``. Decimal stays Decimal.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from strikelens.marketintel.domain import RunKind, RunResult, RunTrigger
from strikelens.marketintel.store.db import IntelStore


@dataclass(frozen=True)
class SnapshotKey:
    data_date: date
    config_version: str
    revision: int


# Result tables: own key columns, then the columns and the JSON columns.
_RESULT_TABLES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    # table: (own key columns, JSON columns)
    "regime": ((), ("inputs", "reasons")),
    "regime_change": ((), ("reasons",)),
    "breadth": (("index_code",), ("notices",)),
    "rotation_rank": (
        ("group_kind", "symbol"),
        ("rs_by_period", "weights_used", "periods_left_out"),
    ),
    "cross_asset_signal": (("asset",), ("change_by_period", "notices")),
    "macro_view": (("item",), ("notices",)),
    "sentiment_reading": ((), ("flags", "notices")),
    "risk_posture": ((), ("votes", "missing_inputs")),
}

_KEY_COLS = ("data_date", "config_version", "revision")


def _columns(store: IntelStore, table: str) -> list[str]:
    rows = store.query(
        "SELECT column_name FROM information_schema.columns WHERE table_name = ? "
        "ORDER BY ordinal_position",
        [table],
    )
    return [r[0] for r in rows]


def _json_cols(conn_store: IntelStore, table: str) -> set[str]:
    rows = conn_store.query(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name = ? AND data_type = 'JSON'",
        [table],
    )
    return {r[0] for r in rows}


def _clean(value: Any) -> Any:
    """Make a value ready for JSON: Decimal as string, dates as ISO, NaN and inf as null."""
    if isinstance(value, float):
        return None if math.isnan(value) or math.isinf(value) else value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set | frozenset):
        return [_clean(v) for v in value]
    return value


def _json(value: Any) -> str:
    return json.dumps(_clean(value), allow_nan=False)


def _dump(row: Mapping[str, Any], json_cols: set[str]) -> dict[str, Any]:
    return {k: (_json(v) if k in json_cols else v) for k, v in row.items()}


def _load(columns: Sequence[str], values: Sequence[Any], json_cols: set[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, value in zip(columns, values, strict=True):
        out[name] = json.loads(value) if name in json_cols and value is not None else value
    return out


def _insert(store: IntelStore, table: str, row: Mapping[str, Any]) -> None:
    json_cols = _json_cols(store, table)
    data = _dump(row, json_cols)
    names = list(data)
    marks = ", ".join("?" for _ in names)
    store.conn.execute(
        f"INSERT INTO {table} ({', '.join(names)}) VALUES ({marks})",
        [data[n] for n in names],
    )


def _upsert(store: IntelStore, table: str, row: Mapping[str, Any]) -> None:
    json_cols = _json_cols(store, table)
    data = _dump(row, json_cols)
    names = list(data)
    marks = ", ".join("?" for _ in names)
    store.conn.execute(
        f"INSERT OR REPLACE INTO {table} ({', '.join(names)}) VALUES ({marks})",
        [data[n] for n in names],
    )


def _select(
    store: IntelStore, table: str, where: str, params: Sequence[Any], order: str
) -> list[dict[str, Any]]:
    cols = _columns(store, table)
    json_cols = _json_cols(store, table)
    rows = store.query(f"SELECT * FROM {table} WHERE {where} ORDER BY {order}", params)
    return [_load(cols, r, json_cols) for r in rows]


# --- Runs -----------------------------------------------------------------------------------


def start_run(
    store: IntelStore,
    *,
    run_id: str,
    kind: RunKind,
    trigger: RunTrigger,
    config_version: str,
    data_date: date | None = None,
    started_at: datetime | None = None,
) -> None:
    """Insert the run row. ``started_at`` defaults to the store clock."""
    _insert(
        store,
        "intel_run",
        {
            "run_id": run_id,
            "kind": str(kind),
            "trigger": str(trigger),
            "config_version": config_version,
            "data_date": data_date,
            "started_at": started_at if started_at is not None else store.clock.now(),
        },
    )


def end_run(
    store: IntelStore,
    run_id: str,
    *,
    result: RunResult,
    counts: Mapping[str, Any],
    data_date: date | None = None,
) -> None:
    store.conn.execute(
        "UPDATE intel_run SET ended_at = ?, result = ?, counts = ?, "
        "data_date = coalesce(?, data_date) WHERE run_id = ?",
        [store.clock.now(), str(result), _json(dict(counts)), data_date, run_id],
    )


def get_run(store: IntelStore, run_id: str) -> dict[str, Any] | None:
    rows = _select(store, "intel_run", "run_id = ?", [run_id], "run_id")
    return rows[0] if rows else None


# --- Snapshots ------------------------------------------------------------------------------


def next_revision(store: IntelStore, data_date: date, config_version: str) -> int:
    row = store.one(
        "SELECT coalesce(max(revision), 0) FROM snapshot "
        "WHERE data_date = ? AND config_version = ?",
        [data_date, config_version],
    )
    return int(row[0]) + 1 if row else 1


def insert_snapshot(
    store: IntelStore,
    key: SnapshotKey,
    *,
    input_fingerprint: str,
    run_id: str,
    source_as_of: datetime,
    macro_point_in_time: bool,
    sections: Mapping[str, Any],
    notices: Sequence[Any],
) -> None:
    _insert(
        store,
        "snapshot",
        {
            "data_date": key.data_date,
            "config_version": key.config_version,
            "revision": key.revision,
            "input_fingerprint": input_fingerprint,
            "run_id": run_id,
            "created_at": store.clock.now(),
            "source_as_of": source_as_of,
            "macro_point_in_time": macro_point_in_time,
            "sections": dict(sections),
            "notices": list(notices),
        },
    )


def write_snapshot(
    store: IntelStore,
    key: SnapshotKey,
    *,
    input_fingerprint: str,
    run_id: str,
    source_as_of: datetime,
    macro_point_in_time: bool,
    sections: Mapping[str, Any],
    notices: Sequence[Any],
    results: Mapping[str, Sequence[Mapping[str, Any]]],
) -> None:
    """Write the snapshot row and all result rows in one transaction (all or nothing)."""
    unknown = [t for t in results if t not in _RESULT_TABLES]
    if unknown:
        raise ValueError(f"not a result table: {unknown[0]}")
    with store.transaction():
        insert_snapshot(
            store,
            key,
            input_fingerprint=input_fingerprint,
            run_id=run_id,
            source_as_of=source_as_of,
            macro_point_in_time=macro_point_in_time,
            sections=sections,
            notices=notices,
        )
        for table, rows in results.items():
            insert_results(store, table, key, rows)


def latest_snapshot(
    store: IntelStore,
    data_date: date,
    config_version: str,
    *,
    at_or_before: datetime | None = None,
) -> dict[str, Any] | None:
    where = "data_date = ? AND config_version = ?"
    params: list[Any] = [data_date, config_version]
    if at_or_before is not None:
        where += " AND created_at <= ?"
        params.append(at_or_before)
    rows = _select(store, "snapshot", where, params, "revision DESC")
    return rows[0] if rows else None


def latest_snapshot_before(
    store: IntelStore, config_version: str, before: date
) -> dict[str, Any] | None:
    """The latest revision of the latest data date before ``before`` (a stale brief)."""
    row = store.one(
        "SELECT max(data_date) FROM snapshot WHERE config_version = ? AND data_date < ?",
        [config_version, before],
    )
    if row is None or row[0] is None:
        return None
    return latest_snapshot(store, row[0], config_version)


def snapshot_dates(store: IntelStore, config_version: str) -> set[date]:
    """The data dates that have at least one snapshot of the configuration version."""
    rows = store.conn.execute(
        "SELECT DISTINCT data_date FROM snapshot WHERE config_version = ?", [config_version]
    ).fetchall()
    return {r[0] for r in rows}


def stored_ad_lines(
    store: IntelStore, config_version: str, index_code: str
) -> dict[date, tuple[int, int | None]]:
    """For each snapshot date of the version: the stored ``(net_advances, ad_line)`` of the index
    from the latest revision of the date (FR-015). The A-D line before a date is the sum of the
    nets of the earlier dates."""
    rows = store.conn.execute(
        "SELECT b.data_date, b.net_advances, b.ad_line FROM breadth b "
        "WHERE b.config_version = ? AND b.index_code = ? "
        "AND b.revision = (SELECT max(s.revision) FROM snapshot s "
        "WHERE s.data_date = b.data_date AND s.config_version = b.config_version)",
        [config_version, index_code],
    ).fetchall()
    return {r[0]: (int(r[1]), None if r[2] is None else int(r[2])) for r in rows}


def find_snapshot_by_fingerprint(
    store: IntelStore, data_date: date, config_version: str, fingerprint: str
) -> dict[str, Any] | None:
    rows = _select(
        store,
        "snapshot",
        "data_date = ? AND config_version = ? AND input_fingerprint = ?",
        [data_date, config_version, fingerprint],
        "revision DESC",
    )
    return rows[0] if rows else None


# --- Result tables --------------------------------------------------------------------------


def insert_results(
    store: IntelStore, table: str, key: SnapshotKey, rows: Sequence[Mapping[str, Any]]
) -> None:
    """Insert rows of a result table for one snapshot key. The key columns are added here."""
    if table not in _RESULT_TABLES:
        raise ValueError(f"not a result table: {table}")
    for row in rows:
        full = {
            "data_date": key.data_date,
            "config_version": key.config_version,
            "revision": key.revision,
            **row,
        }
        _insert(store, table, full)


def read_results(store: IntelStore, table: str, key: SnapshotKey) -> list[dict[str, Any]]:
    """Read the rows of a result table for one snapshot key, in key order."""
    if table not in _RESULT_TABLES:
        raise ValueError(f"not a result table: {table}")
    own = _RESULT_TABLES[table][0]
    order = ", ".join(own) if own else "data_date"
    return _select(
        store,
        table,
        "data_date = ? AND config_version = ? AND revision = ?",
        [key.data_date, key.config_version, key.revision],
        order,
    )


# --- External data --------------------------------------------------------------------------


def upsert_macro_observation(store: IntelStore, row: Mapping[str, Any]) -> None:
    """Insert or replace by (series_id, period_date, realtime_start)."""
    _upsert(store, "macro_observation", row)


def macro_observations(store: IntelStore, series_id: str) -> list[dict[str, Any]]:
    """All rows of a series, by period and realtime start. The as-of rule runs in the caller."""
    return _select(
        store,
        "macro_observation",
        "series_id = ?",
        [series_id],
        "period_date, realtime_start",
    )


def replace_macro_events(store: IntelStore, source: str, rows: Sequence[Mapping[str, Any]]) -> None:
    """Replace all events of one source in one transaction."""
    with store.transaction() as conn:
        conn.execute("DELETE FROM macro_event WHERE source = ?", [source])
        for row in rows:
            _insert(store, "macro_event", {**row, "source": source})


def macro_events(store: IntelStore, source: str | None = None) -> list[dict[str, Any]]:
    if source is None:
        return _select(store, "macro_event", "true", [], "event_date, event_id")
    return _select(store, "macro_event", "source = ?", [source], "event_date, event_id")


def upsert_vix_value(store: IntelStore, row: Mapping[str, Any]) -> None:
    _upsert(store, "vix_value", row)


def vix_values(store: IntelStore, index_code: str) -> list[dict[str, Any]]:
    return _select(store, "vix_value", "index_code = ?", [index_code], "session_date")


def upsert_putcall_value(store: IntelStore, row: Mapping[str, Any]) -> None:
    _upsert(store, "putcall_value", row)


def putcall_values(store: IntelStore) -> list[dict[str, Any]]:
    return _select(store, "putcall_value", "true", [], "session_date")


# --- Brief ----------------------------------------------------------------------------------


def insert_brief(store: IntelStore, row: Mapping[str, Any]) -> int:
    """Insert the next version of the brief of ``brief_day``. Return the version."""
    day = row["brief_day"]
    cur = store.one("SELECT coalesce(max(version), 0) FROM brief WHERE brief_day = ?", [day])
    version = (int(cur[0]) if cur else 0) + 1
    _insert(store, "brief", {**row, "version": version, "written_at": store.clock.now()})
    return version


def latest_brief(store: IntelStore, brief_day: date) -> dict[str, Any] | None:
    rows = _select(store, "brief", "brief_day = ?", [brief_day], "version DESC")
    return rows[0] if rows else None


def briefs(store: IntelStore, start: date, end: date) -> list[dict[str, Any]]:
    """The brief rows with a brief day from ``start`` to ``end``, by day and version."""
    return _select(store, "brief", "brief_day BETWEEN ? AND ?", [start, end], "brief_day, version")


# --- Reads for the regime command -----------------------------------------------------------


def latest_snapshot_date(
    store: IntelStore,
    config_version: str,
    *,
    at_or_before: date | None = None,
    known_at: datetime | None = None,
) -> date | None:
    """The latest data date that has a snapshot of the configuration version.

    With ``known_at``, only snapshots made at or before that time count.
    """
    where = "config_version = ?"
    params: list[Any] = [config_version]
    if at_or_before is not None:
        where += " AND data_date <= ?"
        params.append(at_or_before)
    if known_at is not None:
        where += " AND created_at <= ?"
        params.append(known_at)
    row = store.one(f"SELECT max(data_date) FROM snapshot WHERE {where}", params)
    return row[0] if row and row[0] is not None else None


def regime_changes(
    store: IntelStore, config_version: str, start: date, end: date
) -> list[dict[str, Any]]:
    """The regime changes of the version from ``start`` to ``end``, in date order.

    Each date uses its LATEST snapshot revision. It gives a change only when that revision has one.
    """
    rows = _select(
        store,
        "regime_change",
        "config_version = ? AND data_date BETWEEN ? AND ? AND revision = ("
        "SELECT max(s.revision) FROM snapshot s "
        "WHERE s.data_date = regime_change.data_date "
        "AND s.config_version = regime_change.config_version)",
        [config_version, start, end],
        "data_date",
    )
    return rows


# --- Reads for the read API -----------------------------------------------------------------

_RANGE_TABLES = frozenset(_RESULT_TABLES) | {"snapshot"}


def read_range(
    store: IntelStore,
    table: str,
    config_version: str,
    start: date,
    end: date,
    *,
    known_at: datetime | None = None,
    where: str = "true",
    params: Sequence[Any] = (),
    order: str = "data_date",
) -> list[dict[str, Any]]:
    """The rows of a result table (or ``snapshot``) from ``start`` to ``end``.

    Each date uses its latest snapshot revision. With ``known_at``, a revision made after that
    time does not count. ``where`` and ``params`` add own filters, for example an index code.
    """
    if table not in _RANGE_TABLES:
        raise ValueError(f"not a result table: {table}")
    revision_filter = ""
    revision_params: list[Any] = []
    if known_at is not None:
        revision_filter = " AND s.created_at <= ?"
        revision_params.append(known_at)
    return _select(
        store,
        table,
        f"{table}.config_version = ? AND {table}.data_date BETWEEN ? AND ? AND ({where}) "
        f"AND {table}.revision = (SELECT max(s.revision) FROM snapshot s "
        f"WHERE s.data_date = {table}.data_date AND s.config_version = {table}.config_version"
        f"{revision_filter})",
        [config_version, start, end, *params, *revision_params],
        order,
    )


def list_runs(store: IntelStore, *, limit: int, kind: str | None = None) -> list[dict[str, Any]]:
    """The newest runs first (by start time, then by run id), at most ``limit``."""
    where = "true"
    params: list[Any] = []
    if kind is not None:
        where = "kind = ?"
        params.append(kind)
    cols = _columns(store, "intel_run")
    json_cols = _json_cols(store, "intel_run")
    rows = store.query(
        f"SELECT * FROM intel_run WHERE {where} ORDER BY started_at DESC, run_id DESC LIMIT ?",
        [*params, limit],
    )
    return [_load(cols, r, json_cols) for r in rows]
