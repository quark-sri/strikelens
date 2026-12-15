"""The intel store (research R1, R15): one DuckDB file, one writer, a lock file.

The module copies the pattern of the spec 001 store. It does not import it (lint rule TC-150).
"""

from __future__ import annotations

import contextlib
import os
from collections.abc import Callable, Iterator, Sequence
from importlib import resources
from pathlib import Path
from typing import Any

import duckdb

from strikelens.core.clock import Clock
from strikelens.marketintel.ports import CancelToken, Sleeper

SCHEMA_VERSION = 1


class StoreUnavailableError(Exception):
    """The intel store cannot be opened (missing file or a bad schema version)."""


class StoreBusyError(StoreUnavailableError):
    """Another writer or process holds the intel store. A retry can work."""


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class _Lock:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._held = False

    def acquire(self) -> None:
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                try:
                    pid = int(self.path.read_text(encoding="utf-8").strip() or "0")
                except (OSError, ValueError):
                    pid = 0
                if pid and (pid == os.getpid() or _pid_alive(pid)):
                    raise StoreBusyError(
                        f"a writer (pid {pid}) holds the lock {self.path}"
                    ) from None
                with contextlib.suppress(FileNotFoundError):
                    self.path.unlink()  # a stale lock of a process that ended
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(str(os.getpid()))
            self._held = True
            return
        raise StoreBusyError(f"cannot take the lock {self.path}")

    def release(self) -> None:
        if self._held:
            with contextlib.suppress(FileNotFoundError):
                self.path.unlink()
            self._held = False


def _is_conflict(exc: duckdb.Error) -> bool:
    text = str(exc).lower()
    return (
        "lock" in text
        or "conflicting" in text
        or "already open" in text
        or "different configuration" in text  # same process, other mode
    )


class IntelStore:
    """A connection to the intel file. ``writer=True`` takes the lock file, applies the schema."""

    def __init__(
        self, conn: duckdb.DuckDBPyConnection, path: Path, clock: Clock, lock: _Lock | None
    ) -> None:
        self.conn = conn
        self.path = path
        self.clock = clock
        self._lock = lock

    @property
    def writer(self) -> bool:
        return self._lock is not None

    @classmethod
    def empty(cls, clock: Clock) -> IntelStore:
        """An empty store in memory with the schema."""
        conn = duckdb.connect(":memory:")
        conn.execute("SET TimeZone = 'UTC'")
        _apply_schema(conn)
        return cls(conn, Path(":memory:"), clock, None)

    @classmethod
    def open(
        cls,
        path: Path,
        *,
        writer: bool,
        clock: Clock,
        cancel: CancelToken | None = None,
        busy_check: Callable[[], None] | None = None,
    ) -> IntelStore:
        if cancel is not None:
            cancel.check()
        if busy_check is not None:
            busy_check()
        if writer:
            path.parent.mkdir(parents=True, exist_ok=True)
            lock = _Lock(path.with_name(path.name + ".lock"))
            lock.acquire()
            try:
                conn = duckdb.connect(str(path))
                try:
                    conn.execute("SET TimeZone = 'UTC'")
                    _apply_schema(conn)
                except BaseException:
                    conn.close()
                    raise
            except duckdb.Error as exc:
                lock.release()
                if _is_conflict(exc):
                    raise StoreBusyError(f"another process holds {path}: {exc}") from None
                raise StoreUnavailableError(f"cannot open {path}: {exc}") from None
            except Exception:
                lock.release()
                raise
            return cls(conn, path, clock, lock)
        if not path.exists():
            raise StoreUnavailableError(f"the database file {path} does not exist")
        try:
            conn = duckdb.connect(str(path), read_only=True)
            try:
                conn.execute("SET TimeZone = 'UTC'")
                _check_version(conn)
            except BaseException:
                conn.close()
                raise
        except duckdb.Error as exc:
            if _is_conflict(exc):
                raise StoreBusyError(f"another process holds {path}: {exc}") from None
            raise StoreUnavailableError(f"cannot open {path} for read: {exc}") from None
        return cls(conn, path, clock, None)

    def close(self) -> None:
        try:
            self.conn.close()
        finally:
            if self._lock is not None:
                self._lock.release()

    def __enter__(self) -> IntelStore:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    @contextlib.contextmanager
    def transaction(self) -> Iterator[duckdb.DuckDBPyConnection]:
        self.conn.execute("BEGIN TRANSACTION")
        try:
            yield self.conn
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        self.conn.execute("COMMIT")

    def query(self, sql: str, params: Sequence[Any] = ()) -> list[tuple[Any, ...]]:
        return self.conn.execute(sql, list(params)).fetchall()

    def one(self, sql: str, params: Sequence[Any] = ()) -> tuple[Any, ...] | None:
        row = self.conn.execute(sql, list(params)).fetchone()
        return tuple(row) if row is not None else None


def open_with_retries(
    open_fn: Callable[[], IntelStore],
    retry_seconds: Sequence[float],
    sleeper: Sleeper,
    cancel: CancelToken | None,
) -> IntelStore:
    """Open the store. On ``StoreBusyError`` sleep each value in turn and try again."""
    for delay in retry_seconds:
        if cancel is not None:
            cancel.check()
        try:
            return open_fn()
        except StoreBusyError:
            sleeper.sleep(delay)
    if cancel is not None:
        cancel.check()
    return open_fn()  # the last try: its StoreBusyError goes to the caller


def _schema_version(conn: duckdb.DuckDBPyConnection) -> int | bool | None:
    """The stored version, None when the file has no version, False when there is no table."""
    has_meta = conn.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_name = 'schema_meta'"
    ).fetchone()
    if not (has_meta and has_meta[0]):
        return False
    row = conn.execute("SELECT max(version) FROM schema_meta").fetchone()
    return row[0] if row else None


def _check_version(conn: duckdb.DuckDBPyConnection) -> None:
    version = _schema_version(conn)
    if version is False or version != SCHEMA_VERSION:
        shown = None if version is False else version
        raise StoreUnavailableError(
            f"the store has schema version {shown}; this code needs {SCHEMA_VERSION}"
        )


def _apply_schema(conn: duckdb.DuckDBPyConnection) -> None:
    if _schema_version(conn) is not False:
        _check_version(conn)
        return
    sql = resources.files("strikelens.marketintel.store").joinpath("schema.sql").read_text("utf-8")
    conn.execute("BEGIN TRANSACTION")
    try:
        conn.execute(sql)  # schema_meta is the last table row, so the apply is all or nothing
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")
