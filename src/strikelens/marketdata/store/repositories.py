"""Repositories: the only code that writes SQL for the market data tables (data-model.md)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from ulid import ULID

from strikelens.marketdata.domain import InvalidRequestError, TickerPeriod, TickerPeriods
from strikelens.marketdata.store.db import Store

RunType = Literal["backfill", "refresh", "intraday_refresh", "membership", "quality"]
RunResult = Literal["running", "succeeded", "partial", "failed", "no_new_data", "market_closed"]


def to_json(value: Any) -> str:
    def default(obj: Any) -> Any:
        if isinstance(obj, Decimal):
            return str(obj)
        if isinstance(obj, date | datetime):
            return obj.isoformat()
        raise TypeError(f"cannot encode {type(obj).__name__}")

    return json.dumps(value, default=default, sort_keys=True)


def from_json(value: Any) -> Any:
    if value is None:
        return None
    return json.loads(value) if isinstance(value, str) else value


@dataclass(frozen=True)
class SecurityRow:
    sid: int
    security_type: str
    name: str
    exchange: str | None
    listed_on: date | None
    delisted_on: date | None
    history_status: str
    external_ids: dict[str, str]
    source: str
    retrieved_at: datetime


@dataclass(frozen=True)
class RunRow:
    run_id: str
    run_type: str
    config_version: str
    started_at: datetime
    ended_at: datetime | None
    result: str
    data_date: date | None
    counts: dict[str, int]
    checkpoint: dict[str, Any] | None
    error: str | None


SECURITY_COLS = (
    "sid, security_type, name, exchange, listed_on, delisted_on, history_status, "
    "external_ids, source, retrieved_at"
)
RUN_COLS = (
    "run_id, run_type, config_version, started_at, ended_at, result, data_date, counts, "
    "checkpoint, error"
)


class Repository:
    """Security, ticker and run records (tasks T028). Other modules add bar and item writes."""

    def __init__(self, store: Store) -> None:
        self.store = store

    # --- security ---------------------------------------------------------------------------

    def create_security(
        self,
        *,
        security_type: str,
        name: str,
        source: str,
        retrieved_at: datetime,
        exchange: str | None = None,
        external_ids: dict[str, str] | None = None,
        listed_on: date | None = None,
        delisted_on: date | None = None,
        history_status: str = "partial",
    ) -> int:
        row = self.store.one(
            "INSERT INTO security (security_type, name, exchange, listed_on, delisted_on, "
            "history_status, external_ids, source, retrieved_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING sid",
            [
                security_type,
                name,
                exchange,
                listed_on,
                delisted_on,
                history_status,
                to_json(external_ids or {}),
                source,
                retrieved_at,
            ],
        )
        assert row is not None
        return int(row[0])

    def get_security(self, sid: int) -> SecurityRow | None:
        row = self.store.one(f"SELECT {SECURITY_COLS} FROM security WHERE sid = ?", [sid])
        return _security(row) if row else None

    def securities(self) -> list[SecurityRow]:
        return [
            _security(r)
            for r in self.store.query(f"SELECT {SECURITY_COLS} FROM security ORDER BY sid")
        ]

    def find_by_external_id(self, source: str, external_id: str) -> int | None:
        row = self.store.one(
            "SELECT sid FROM security WHERE json_extract_string(external_ids, ?) = ?",
            [f"$.{source}", external_id],
        )
        return int(row[0]) if row else None

    def update_security(self, sid: int, **fields: Any) -> None:
        allowed = {"name", "exchange", "listed_on", "delisted_on", "history_status"}
        unknown = set(fields) - allowed
        if unknown:
            raise ValueError(f"cannot update security fields {sorted(unknown)}")
        if not fields:
            return
        sets = ", ".join(f"{k} = ?" for k in fields)
        self.store.query(f"UPDATE security SET {sets} WHERE sid = ?", [*fields.values(), sid])

    # --- ticker history (FR-003) --------------------------------------------------------------

    def _periods_for(self, ticker: str, sid: int) -> TickerPeriods:
        periods = TickerPeriods()
        for t, s, vf, vt in self.store.query(
            "SELECT ticker, sid, valid_from, valid_to FROM ticker_history "
            "WHERE ticker = ? OR sid = ? ORDER BY valid_from",
            [ticker, sid],
        ):
            periods.add(TickerPeriod(t, int(s), vf, vt))
        return periods

    def add_ticker_period(
        self, period: TickerPeriod, *, source: str, retrieved_at: datetime
    ) -> None:
        """Add a period. Reject it when it overlaps a period of the same ticker or sid."""
        ticker = period.ticker.upper()
        if self.get_security(period.sid) is None:
            raise InvalidRequestError(f"unknown sid {period.sid}")
        checked = TickerPeriod(ticker, period.sid, period.valid_from, period.valid_to)
        self._periods_for(ticker, period.sid).add(checked)  # raises on overlap
        self.store.query(
            "INSERT INTO ticker_history (sid, ticker, valid_from, valid_to, source, retrieved_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [checked.sid, ticker, checked.valid_from, checked.valid_to, source, retrieved_at],
        )

    def close_ticker_period(self, sid: int, valid_to: date) -> None:
        self.store.query(
            "UPDATE ticker_history SET valid_to = ? WHERE sid = ? AND valid_to IS NULL",
            [valid_to, sid],
        )

    def resolve(self, ticker: str, day: date) -> int | None:
        row = self.store.one(
            "SELECT sid FROM ticker_history WHERE ticker = ? AND valid_from <= ? "
            "AND (valid_to IS NULL OR ? < valid_to)",
            [ticker.upper(), day, day],
        )
        return int(row[0]) if row else None

    def resolve_latest(self, ticker: str) -> int | None:
        """The sid that used ``ticker`` last (for reads by ticker of a delisted symbol)."""
        row = self.store.one(
            "SELECT sid FROM ticker_history WHERE ticker = ? ORDER BY valid_from DESC LIMIT 1",
            [ticker.upper()],
        )
        return int(row[0]) if row else None

    def ticker_of(self, sid: int, day: date | None = None) -> str | None:
        if day is None:
            row = self.store.one(
                "SELECT ticker FROM ticker_history WHERE sid = ? ORDER BY valid_from DESC LIMIT 1",
                [sid],
            )
        else:
            row = self.store.one(
                "SELECT ticker FROM ticker_history WHERE sid = ? AND valid_from <= ? "
                "AND (valid_to IS NULL OR ? < valid_to)",
                [sid, day, day],
            )
        return str(row[0]) if row else None

    def ticker_periods(self, sid: int) -> list[TickerPeriod]:
        return [
            TickerPeriod(t, int(s), vf, vt)
            for t, s, vf, vt in self.store.query(
                "SELECT ticker, sid, valid_from, valid_to FROM ticker_history WHERE sid = ? "
                "ORDER BY valid_from",
                [sid],
            )
        ]

    # --- ingestion runs (FR-023) --------------------------------------------------------------

    def start_run(self, run_type: RunType, config_version: str) -> str:
        now = self.store.clock.now()
        run_id = str(ULID.from_datetime(now))
        self.store.query(
            "INSERT INTO ingestion_run "
            "(run_id, run_type, config_version, started_at, result, counts) "
            "VALUES (?, ?, ?, ?, 'running', ?)",
            [run_id, run_type, config_version, now, to_json({})],
        )
        return run_id

    def update_run(
        self,
        run_id: str,
        *,
        counts: dict[str, int] | None = None,
        checkpoint: dict[str, Any] | None = None,
        data_date: date | None = None,
    ) -> None:
        sets: list[str] = []
        params: list[Any] = []
        if counts is not None:
            sets.append("counts = ?")
            params.append(to_json(counts))
        if checkpoint is not None:
            sets.append("checkpoint = ?")
            params.append(to_json(checkpoint))
        if data_date is not None:
            sets.append("data_date = ?")
            params.append(data_date)
        if sets:
            self.store.query(
                f"UPDATE ingestion_run SET {', '.join(sets)} WHERE run_id = ?", [*params, run_id]
            )

    def finish_run(
        self,
        run_id: str,
        result: RunResult,
        *,
        counts: dict[str, int] | None = None,
        data_date: date | None = None,
        error: str | None = None,
    ) -> None:
        self.update_run(run_id, counts=counts, data_date=data_date)
        self.store.query(
            "UPDATE ingestion_run SET result = ?, ended_at = ?, error = ? WHERE run_id = ?",
            [result, self.store.clock.now(), error, run_id],
        )

    def get_run(self, run_id: str) -> RunRow | None:
        row = self.store.one(f"SELECT {RUN_COLS} FROM ingestion_run WHERE run_id = ?", [run_id])
        return _run(row) if row else None

    def runs(self, run_type: RunType | None = None) -> list[RunRow]:
        if run_type is None:
            rows = self.store.query(f"SELECT {RUN_COLS} FROM ingestion_run ORDER BY run_id")
        else:
            rows = self.store.query(
                f"SELECT {RUN_COLS} FROM ingestion_run WHERE run_type = ? ORDER BY run_id",
                [run_type],
            )
        return [_run(r) for r in rows]

    def last_run(self, run_type: RunType) -> RunRow | None:
        runs = self.runs(run_type)
        return runs[-1] if runs else None


def _security(row: tuple[Any, ...]) -> SecurityRow:
    return SecurityRow(
        sid=int(row[0]),
        security_type=str(row[1]),
        name=str(row[2]),
        exchange=row[3],
        listed_on=row[4],
        delisted_on=row[5],
        history_status=str(row[6]),
        external_ids=from_json(row[7]) or {},
        source=str(row[8]),
        retrieved_at=row[9],
    )


def _run(row: tuple[Any, ...]) -> RunRow:
    return RunRow(
        run_id=str(row[0]),
        run_type=str(row[1]),
        config_version=str(row[2]),
        started_at=row[3],
        ended_at=row[4],
        result=str(row[5]),
        data_date=row[6],
        counts=from_json(row[7]) or {},
        checkpoint=from_json(row[8]),
        error=row[9],
    )
