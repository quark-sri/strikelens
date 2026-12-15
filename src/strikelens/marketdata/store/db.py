"""The DuckDB store (research R8): one file, one writer, a lock file, readers read-only."""

from __future__ import annotations

import contextlib
import os
from collections.abc import Iterator
from importlib import resources
from pathlib import Path
from typing import Any

import duckdb

from strikelens.core.clock import Clock
from strikelens.marketdata.domain import StoreUnavailableError

SCHEMA_VERSION = 1


class StoreLockedError(StoreUnavailableError):
    """Another ingest job holds the lock (FR-016b). The CLI exits with code 4."""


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
                if pid and _pid_alive(pid) and pid != os.getpid():
                    raise StoreLockedError(
                        f"another ingest job (pid {pid}) holds the lock {self.path}"
                    ) from None
                if pid == os.getpid():
                    raise StoreLockedError(
                        f"this process already holds the lock {self.path}"
                    ) from None
                with contextlib.suppress(FileNotFoundError):
                    self.path.unlink()  # a stale lock of a process that ended
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(str(os.getpid()))
            self._held = True
            return
        raise StoreLockedError(f"cannot take the lock {self.path}")

    def release(self) -> None:
        if self._held:
            with contextlib.suppress(FileNotFoundError):
                self.path.unlink()
            self._held = False


class Store:
    """A connection to the market data file.

    ``writer=True`` takes the lock file and applies the schema. A reader opens the file
    read-only and fails with ``StoreUnavailableError`` when the file is missing or busy.
    """

    def __init__(
        self, conn: duckdb.DuckDBPyConnection, path: Path, clock: Clock, lock: _Lock | None
    ):
        self.conn = conn
        self.path = path
        self.clock = clock
        self._lock = lock

    @property
    def writer(self) -> bool:
        return self._lock is not None

    @classmethod
    def empty(cls, clock: Clock) -> Store:
        """An empty store in memory with the schema (a report on a store with no file)."""
        conn = duckdb.connect(":memory:")
        conn.execute("SET TimeZone = 'UTC'")
        _apply_schema(conn)
        return cls(conn, Path(":memory:"), clock, None)

    @classmethod
    def open(cls, path: Path, *, writer: bool, clock: Clock) -> Store:
        if writer:
            path.parent.mkdir(parents=True, exist_ok=True)
            lock = _Lock(path.with_name(path.name + ".lock"))
            lock.acquire()
            try:
                conn = duckdb.connect(str(path))
                conn.execute("SET TimeZone = 'UTC'")
                _apply_schema(conn)
            except Exception:
                lock.release()
                raise
            return cls(conn, path, clock, lock)
        if not path.exists():
            raise StoreUnavailableError(f"the database file {path} does not exist")
        try:
            conn = duckdb.connect(str(path), read_only=True)
            conn.execute("SET TimeZone = 'UTC'")
        except duckdb.Error as exc:
            raise StoreUnavailableError(f"cannot open {path} for read: {exc}") from None
        return cls(conn, path, clock, None)

    def close(self) -> None:
        try:
            self.conn.close()
        finally:
            if self._lock is not None:
                self._lock.release()

    def __enter__(self) -> Store:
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

    def query(self, sql: str, params: list[Any] | tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
        return self.conn.execute(sql, list(params)).fetchall()

    def one(self, sql: str, params: list[Any] | tuple[Any, ...] = ()) -> tuple[Any, ...] | None:
        row = self.conn.execute(sql, list(params)).fetchone()
        return tuple(row) if row is not None else None


def _apply_schema(conn: duckdb.DuckDBPyConnection) -> None:
    has_meta = conn.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_name = 'schema_meta'"
    ).fetchone()
    if has_meta and has_meta[0]:
        row = conn.execute("SELECT max(version) FROM schema_meta").fetchone()
        version = row[0] if row else None
        if version != SCHEMA_VERSION:
            raise StoreUnavailableError(
                f"the store has schema version {version}; this code needs {SCHEMA_VERSION}"
            )
        return
    sql = resources.files("strikelens.marketdata.store").joinpath("schema.sql").read_text("utf-8")
    conn.execute(sql)
