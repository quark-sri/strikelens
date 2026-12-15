"""Repositories: the only code that writes SQL for the market data tables (data-model.md)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from ulid import ULID

from strikelens.core.timeutil import to_eastern
from strikelens.marketdata.domain import InvalidRequestError, TickerPeriod, TickerPeriods
from strikelens.marketdata.store.db import Store

RunType = Literal["backfill", "refresh", "intraday_refresh", "membership", "quality"]
RunResult = Literal["running", "succeeded", "partial", "failed", "no_new_data", "market_closed"]


def bar_changed(
    old: tuple[Decimal, Decimal, Decimal, Decimal, int],
    new: tuple[Decimal, Decimal, Decimal, Decimal, int],
) -> bool:
    """True when a price or the volume differs (FR-018, FR-020). The source does not count."""
    return any(Decimal(a) != Decimal(b) for a, b in zip(old[:4], new[:4], strict=True)) or int(
        old[4]
    ) != int(new[4])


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
class DailyBarRow:
    sid: int
    session_date: date
    prices: tuple[Decimal, Decimal, Decimal, Decimal]
    volume: int
    source: str
    retrieved_at: datetime
    quality_status: str = "clean"
    quality_note: str | None = None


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


@dataclass(frozen=True)
class IntradayBarRow:
    sid: int
    interval: str
    start_utc: datetime
    prices: tuple[Decimal, Decimal, Decimal, Decimal]
    volume: int
    source: str
    retrieved_at: datetime
    quality_status: str = "clean"
    quality_note: str | None = None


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

    # --- securities from vendor data (T042) ---------------------------------------------------

    def ensure_security(
        self,
        ticker: str,
        *,
        security_type: str,
        name: str,
        source: str,
        retrieved_at: datetime,
        valid_from: date,
        external_ids: dict[str, str] | None = None,
        exchange: str | None = None,
    ) -> int:
        """Return the sid that uses ``ticker`` now. Create the security when it is new."""
        for src, ext in (external_ids or {}).items():
            sid = self.find_by_external_id(src, ext)
            if sid is not None:
                return sid
        sid = self.resolve_latest(ticker)
        if sid is not None:
            return sid
        sid = self.create_security(
            security_type=security_type,
            name=name,
            source=source,
            retrieved_at=retrieved_at,
            exchange=exchange,
            external_ids=external_ids,
        )
        self.add_ticker_period(
            TickerPeriod(ticker.upper(), sid, valid_from, None),
            source=source,
            retrieved_at=retrieved_at,
        )
        return sid

    # --- daily bars (FR-006, FR-018, FR-022) --------------------------------------------------

    def get_daily_bar(self, sid: int, day: date) -> tuple[Any, ...] | None:
        return self.store.one(
            "SELECT open, high, low, close, volume, source, retrieved_at, quality_status, "
            "quality_note FROM daily_bar WHERE sid = ? AND session_date = ?",
            [sid, day],
        )

    def upsert_daily_bar(
        self,
        sid: int,
        day: date,
        prices: tuple[Decimal, Decimal, Decimal, Decimal],
        volume: int,
        *,
        source: str,
        retrieved_at: datetime,
        run_id: str | None,
        quality_status: str = "clean",
        quality_note: str | None = None,
    ) -> str:
        """Write one daily bar. Return "added", "changed" or "same".

        A changed bar keeps its old values in ``bar_revision`` (FR-018). The write is
        idempotent: the same values give "same" and change nothing.
        """
        old = self.get_daily_bar(sid, day)
        new_values: dict[str, Any] = {
            "open": prices[0],
            "high": prices[1],
            "low": prices[2],
            "close": prices[3],
            "volume": volume,
            "source": source,
        }
        if old is None:
            self.store.query(
                "INSERT INTO daily_bar (sid, session_date, open, high, low, close, volume, "
                "source, retrieved_at, quality_status, quality_note, run_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    sid,
                    day,
                    *prices,
                    volume,
                    source,
                    retrieved_at,
                    quality_status,
                    quality_note,
                    run_id,
                ],
            )
            return "added"
        old_values: dict[str, Any] = {
            "open": old[0],
            "high": old[1],
            "low": old[2],
            "close": old[3],
            "volume": old[4],
            "source": old[5],
        }
        old_bar = (Decimal(old[0]), Decimal(old[1]), Decimal(old[2]), Decimal(old[3]), int(old[4]))
        if not bar_changed(old_bar, (*prices, volume)):
            return "same"  # the same values, also from another source: no write (FR-018)
        self.store.query(
            "INSERT INTO bar_revision "
            "(sid, session_date, old_values, new_values, changed_at, run_id) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [
                sid,
                day,
                to_json(old_values | {"retrieved_at": old[6], "quality_status": old[7]}),
                to_json(
                    new_values | {"retrieved_at": retrieved_at, "quality_status": quality_status}
                ),
                self.store.clock.now(),
                run_id,
            ],
        )
        self.store.query(
            "UPDATE daily_bar SET open = ?, high = ?, low = ?, close = ?, volume = ?, source = ?, "
            "retrieved_at = ?, quality_status = ?, quality_note = ?, run_id = ? "
            "WHERE sid = ? AND session_date = ?",
            [*prices, volume, source, retrieved_at, quality_status, quality_note, run_id, sid, day],
        )
        return "changed"

    def write_daily_bars(self, rows: Sequence[DailyBarRow], run_id: str | None) -> list[str]:
        """Write many bars. Return "added", "changed" or "same" for each row, in order.

        New keys go in with multi-row inserts. A key that exists goes through
        ``upsert_daily_bar``, so a change keeps a revision.
        """
        if not rows:
            return []
        sids = sorted({r.sid for r in rows})
        days = [r.session_date for r in rows]
        existing = {
            (int(s), d)
            for s, d in self.store.query(
                "SELECT sid, session_date FROM daily_bar WHERE sid IN "
                f"({', '.join('?' for _ in sids)}) AND session_date BETWEEN ? AND ?",
                [*sids, min(days), max(days)],
            )
        }
        outcomes: list[str] = []
        new: list[DailyBarRow] = []
        for r in rows:
            if (r.sid, r.session_date) in existing:
                outcomes.append(
                    self.upsert_daily_bar(
                        r.sid,
                        r.session_date,
                        r.prices,
                        r.volume,
                        source=r.source,
                        retrieved_at=r.retrieved_at,
                        run_id=run_id,
                        quality_status=r.quality_status,
                        quality_note=r.quality_note,
                    )
                )
            else:
                existing.add((r.sid, r.session_date))
                new.append(r)
                outcomes.append("added")
        for i in range(0, len(new), 500):
            chunk = new[i : i + 500]
            params: list[Any] = []
            for r in chunk:
                params.extend([r.sid, r.session_date, *r.prices, r.volume, r.source])
                params.extend([r.retrieved_at, r.quality_status, r.quality_note, run_id])
            self.store.query(
                "INSERT INTO daily_bar (sid, session_date, open, high, low, close, volume, "
                "source, retrieved_at, quality_status, quality_note, run_id) VALUES "
                + ", ".join(["(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"] * len(chunk)),
                params,
            )
        return outcomes

    def bar_days(self, sid: int, start: date, end: date) -> list[date]:
        """The session dates that have a stored bar, of any quality status."""
        return [
            r[0]
            for r in self.store.query(
                "SELECT session_date FROM daily_bar WHERE sid = ? AND session_date BETWEEN ? AND ? "
                "ORDER BY session_date",
                [sid, start, end],
            )
        ]

    # --- intraday bars (FR-009, FR-020) -------------------------------------------------------

    def write_intraday_bars(self, rows: Sequence[IntradayBarRow], run_id: str | None) -> list[str]:
        """Write many intraday bars by (sid, interval, start_utc). Return "added", "changed" or
        "same" for each row. A change keeps the old values in ``bar_revision`` (FR-020)."""
        if not rows:
            return []
        keys = sorted({(r.sid, r.interval) for r in rows})
        starts = [r.start_utc for r in rows]
        existing: dict[tuple[int, str, datetime], tuple[Any, ...]] = {}
        for sid, interval in keys:
            for row in self.store.query(
                "SELECT start_utc, open, high, low, close, volume, source, retrieved_at "
                "FROM intraday_bar WHERE sid = ? AND interval = ? AND start_utc BETWEEN ? AND ?",
                [sid, interval, min(starts), max(starts)],
            ):
                existing[(sid, interval, row[0])] = row[1:]
        outcomes: list[str] = []
        new: list[IntradayBarRow] = []
        for r in rows:
            key = (r.sid, r.interval, r.start_utc)
            old = existing.get(key)
            if old is None:
                existing[key] = (*r.prices, r.volume, r.source, r.retrieved_at)
                new.append(r)
                outcomes.append("added")
                continue
            old_bar = (
                Decimal(old[0]),
                Decimal(old[1]),
                Decimal(old[2]),
                Decimal(old[3]),
                int(old[4]),
            )
            if not bar_changed(old_bar, (*r.prices, r.volume)):
                outcomes.append("same")
                continue
            names = ("open", "high", "low", "close")
            old_values: dict[str, Any] = {
                k: str(v) for k, v in zip(names, old_bar[:4], strict=True)
            }
            old_values |= {"volume": old_bar[4], "source": old[5], "retrieved_at": old[6]}
            new_values: dict[str, Any] = {k: str(v) for k, v in zip(names, r.prices, strict=True)}
            new_values |= {"volume": r.volume, "source": r.source, "retrieved_at": r.retrieved_at}
            self.store.query(
                "INSERT INTO bar_revision (sid, interval, start_utc, old_values, new_values, "
                "changed_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    r.sid,
                    r.interval,
                    r.start_utc,
                    to_json(old_values),
                    to_json(new_values),
                    self.store.clock.now(),
                    run_id,
                ],
            )
            self.store.query(
                "UPDATE intraday_bar SET open = ?, high = ?, low = ?, close = ?, volume = ?, "
                "source = ?, retrieved_at = ?, quality_status = ?, quality_note = ?, run_id = ? "
                "WHERE sid = ? AND interval = ? AND start_utc = ?",
                [
                    *r.prices,
                    r.volume,
                    r.source,
                    r.retrieved_at,
                    r.quality_status,
                    r.quality_note,
                    run_id,
                    r.sid,
                    r.interval,
                    r.start_utc,
                ],
            )
            outcomes.append("changed")
        for i in range(0, len(new), 500):
            chunk = new[i : i + 500]
            params: list[Any] = []
            for r in chunk:
                params.extend([r.sid, r.interval, r.start_utc, *r.prices, r.volume, r.source])
                params.extend([r.retrieved_at, r.quality_status, r.quality_note, run_id])
            self.store.query(
                "INSERT INTO intraday_bar (sid, interval, start_utc, open, high, low, close, "
                "volume, source, retrieved_at, quality_status, quality_note, run_id) VALUES "
                + ", ".join(["(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"] * len(chunk)),
                params,
            )
        return outcomes

    def last_intraday_day(self, sid: int, interval: str) -> date | None:
        row = self.store.one(
            "SELECT max(start_utc) FROM intraday_bar WHERE sid = ? AND interval = ?",
            [sid, interval],
        )
        if row is None or row[0] is None:
            return None
        return to_eastern(row[0]).date()

    def intraday_rows(
        self, sid: int, interval: str, start_utc: datetime, end_utc: datetime
    ) -> list[tuple[Any, ...]]:
        """(start_utc, open, high, low, close, volume, quality_status, source, retrieved_at)
        of the bars that start in [start_utc, end_utc)."""
        return self.store.query(
            "SELECT start_utc, open, high, low, close, volume, quality_status, source, "
            "retrieved_at FROM intraday_bar WHERE sid = ? AND interval = ? AND start_utc >= ? "
            "AND start_utc < ? ORDER BY start_utc",
            [sid, interval, start_utc, end_utc],
        )

    # --- corporate actions (FR-007) -----------------------------------------------------------

    def upsert_action(
        self,
        sid: int,
        *,
        action_type: str,
        ex_date: date,
        source: str,
        retrieved_at: datetime,
        known_at: datetime,
        split_from: int | None = None,
        split_to: int | None = None,
        cash_amount: Decimal | None = None,
        announced_on: date | None = None,
        related_sid: int | None = None,
        needs_review: bool = False,
        run_id: str | None = None,
    ) -> tuple[int, bool]:
        """Write an action by its key (sid, type, ex-date). Return (action_id, created)."""
        row = self.store.one(
            "SELECT action_id, split_from, split_to, cash_amount FROM corporate_action "
            "WHERE sid = ? AND action_type = ? AND ex_date = ?",
            [sid, action_type, ex_date],
        )
        if row is not None:
            same = (row[1], row[2]) == (split_from, split_to) and (
                (row[3] is None and cash_amount is None)
                or (
                    row[3] is not None
                    and cash_amount is not None
                    and Decimal(row[3]) == cash_amount
                )
            )
            if not same:
                self.store.query(
                    "UPDATE corporate_action SET split_from = ?, split_to = ?, cash_amount = ?, "
                    "needs_review = ?, known_at = ?, source = ?, retrieved_at = ?, run_id = ? "
                    "WHERE action_id = ?",
                    [
                        split_from,
                        split_to,
                        cash_amount,
                        needs_review,
                        known_at,
                        source,
                        retrieved_at,
                        run_id,
                        row[0],
                    ],
                )
            return int(row[0]), False
        created = self.store.one(
            "INSERT INTO corporate_action (sid, action_type, ex_date, announced_on, split_from, "
            "split_to, cash_amount, related_sid, needs_review, known_at, source, retrieved_at, "
            "run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING action_id",
            [
                sid,
                action_type,
                ex_date,
                announced_on,
                split_from,
                split_to,
                cash_amount,
                related_sid,
                needs_review,
                known_at,
                source,
                retrieved_at,
                run_id,
            ],
        )
        assert created is not None
        return int(created[0]), True

    # --- index membership (FR-013 to FR-015) --------------------------------------------------

    def membership_rows(self, index_code: str) -> list[tuple[int, date, date | None]]:
        rows = self.store.query(
            "SELECT sid, start_date, end_date FROM index_membership WHERE index_code = ? "
            "ORDER BY sid, start_date",
            [index_code],
        )
        return [(int(r[0]), r[1], r[2]) for r in rows]

    def replace_membership(
        self,
        index_code: str,
        rows: Sequence[tuple[int, date, date | None]],
        *,
        source: str,
        retrieved_at: datetime,
    ) -> bool:
        """Replace the periods of a change-list index. Equal periods change nothing (FR-018).
        Return True when the periods changed."""
        new = sorted(set(rows), key=lambda r: (r[0], r[1]))
        if new == self.membership_rows(index_code):
            return False
        self.store.query("DELETE FROM index_membership WHERE index_code = ?", [index_code])
        for chunk in range(0, len(new), 500):
            part = new[chunk : chunk + 500]
            self.store.query(
                "INSERT INTO index_membership "
                "(index_code, sid, start_date, end_date, source, retrieved_at) VALUES "
                + ", ".join(["(?, ?, ?, ?, ?, ?)"] * len(part)),
                [v for sid, s, e in part for v in (index_code, sid, s, e, source, retrieved_at)],
            )
        return True

    def open_members(self, index_code: str) -> list[int]:
        rows = self.store.query(
            "SELECT sid FROM index_membership WHERE index_code = ? AND end_date IS NULL",
            [index_code],
        )
        return [int(r[0]) for r in rows]

    def close_member(self, index_code: str, sid: int, end: date) -> None:
        self.store.query(
            "UPDATE index_membership SET end_date = ? "
            "WHERE index_code = ? AND sid = ? AND end_date IS NULL",
            [end, index_code, sid],
        )

    def open_member(
        self, index_code: str, sid: int, start: date, *, source: str, retrieved_at: datetime
    ) -> None:
        self.store.query(
            "INSERT INTO index_membership "
            "(index_code, sid, start_date, end_date, source, retrieved_at) "
            "VALUES (?, ?, ?, NULL, ?, ?)",
            [index_code, sid, start, source, retrieved_at],
        )

    def member_sids(self, index_code: str, day: date) -> list[int]:
        rows = self.store.query(
            "SELECT DISTINCT sid FROM index_membership WHERE index_code = ? AND start_date <= ? "
            "AND (end_date IS NULL OR ? < end_date) ORDER BY sid",
            [index_code, day, day],
        )
        return [int(r[0]) for r in rows]

    def member_sids_between(self, index_code: str, first: date, last: date) -> list[int]:
        """The sids with a period that overlaps [first, last] (a backfill keeps old members)."""
        rows = self.store.query(
            "SELECT DISTINCT sid FROM index_membership WHERE index_code = ? AND start_date <= ? "
            "AND (end_date IS NULL OR ? < end_date) ORDER BY sid",
            [index_code, last, first],
        )
        return [int(r[0]) for r in rows]

    def coverage(self) -> dict[str, date]:
        rows = self.store.query("SELECT index_code, full_history_from FROM index_history_coverage")
        return {str(r[0]): r[1] for r in rows}

    def set_coverage(self, index_code: str, full_history_from: date, method: str) -> None:
        self.store.query(
            "INSERT INTO index_history_coverage (index_code, full_history_from, method, "
            "updated_at) VALUES (?, ?, ?, ?) ON CONFLICT (index_code) DO UPDATE SET "
            "full_history_from = excluded.full_history_from, method = excluded.method, "
            "updated_at = excluded.updated_at",
            [index_code, full_history_from, method, self.store.clock.now()],
        )

    def add_snapshot(
        self,
        index_code: str,
        snapshot_date: date,
        tickers: Sequence[str],
        *,
        source: str,
        retrieved_at: datetime,
        run_id: str | None,
    ) -> bool:
        """Save a raw snapshot. Return False when a snapshot of that date exists already."""
        if self.store.one(
            "SELECT 1 FROM membership_snapshot WHERE index_code = ? AND snapshot_date = ?",
            [index_code, snapshot_date],
        ):
            return False
        self.store.query(
            "INSERT INTO membership_snapshot "
            "(index_code, snapshot_date, tickers, source, retrieved_at, run_id) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [index_code, snapshot_date, to_json(list(tickers)), source, retrieved_at, run_id],
        )
        return True

    # --- quality items (FR-024, FR-027) -------------------------------------------------------

    def add_quality_item(
        self,
        *,
        sid: int | None,
        target: str,
        target_key: dict[str, Any],
        check_name: str,
        severity: str,
        reason: str,
        values: dict[str, Any],
        run_id: str | None,
    ) -> int | None:
        """Open a quality item. An open item for the same target and check is not repeated."""
        key = to_json(target_key)
        exists = self.store.one(
            "SELECT item_id FROM quality_item WHERE sid IS NOT DISTINCT FROM ? AND target = ? "
            "AND target_key = CAST(? AS JSON) AND check_name = ? AND status = 'open'",
            [sid, target, key, check_name],
        )
        if exists is not None:
            return None
        row = self.store.one(
            "INSERT INTO quality_item (sid, target, target_key, check_name, severity, reason, "
            '"values", found_at, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING item_id',
            [
                sid,
                target,
                key,
                check_name,
                severity,
                reason,
                to_json(values),
                self.store.clock.now(),
                run_id,
            ],
        )
        assert row is not None
        return int(row[0])

    def open_items(self, sid: int | None = None) -> list[dict[str, Any]]:
        cols = "item_id, sid, target, target_key, check_name, severity, reason, found_at, status"
        if sid is None:
            rows = self.store.query(
                f"SELECT {cols} FROM quality_item WHERE status = 'open' ORDER BY item_id"
            )
        else:
            rows = self.store.query(
                f"SELECT {cols} FROM quality_item WHERE status = 'open' AND sid = ? "
                "ORDER BY item_id",
                [sid],
            )
        names = [c.strip() for c in cols.split(",")]
        out = []
        for r in rows:
            item = dict(zip(names, r, strict=True))
            item["target_key"] = from_json(item["target_key"])
            out.append(item)
        return out

    def get_item(self, item_id: int) -> dict[str, Any] | None:
        cols = (
            "item_id, sid, target, target_key, check_name, severity, reason, found_at, status, "
            'run_id, decided_by, decided_at, decision_note, "values"'
        )
        row = self.store.one(f"SELECT {cols} FROM quality_item WHERE item_id = ?", [item_id])
        if row is None:
            return None
        names = [c.strip().strip('"') for c in cols.split(",")]
        item = dict(zip(names, row, strict=True))
        item["target_key"] = from_json(item["target_key"])
        item["values"] = from_json(item["values"])
        return item

    def items(self, *, open_only: bool = False) -> list[dict[str, Any]]:
        where = "WHERE status = 'open'" if open_only else ""
        ids = self.store.query(f"SELECT item_id FROM quality_item {where} ORDER BY item_id")
        return [item for (i,) in ids if (item := self.get_item(int(i))) is not None]

    def decide_item(
        self, item_id: int, status: str, *, decided_by: str | None, note: str | None
    ) -> None:
        self.store.query(
            "UPDATE quality_item SET status = ?, decided_by = ?, decided_at = ?, "
            "decision_note = ? WHERE item_id = ?",
            [status, decided_by, self.store.clock.now(), note, item_id],
        )

    def set_bar_status(self, sid: int, day: date, status: str, note: str | None = None) -> None:
        self.store.query(
            "UPDATE daily_bar SET quality_status = ?, quality_note = ? "
            "WHERE sid = ? AND session_date = ?",
            [status, note, sid, day],
        )

    def open_bar_quarantines(self, sid: int, day: date) -> int:
        row = self.store.one(
            "SELECT count(*) FROM quality_item WHERE sid = ? AND target = 'daily_bar' "
            "AND severity = 'quarantine' AND status = 'open' "
            "AND json_extract_string(target_key, '$.session_date') = ?",
            [sid, day.isoformat()],
        )
        return int(row[0]) if row else 0

    def bar_decided_at(self, sid: int, day: date) -> datetime | None:
        """The time of the last owner accept for a bar (for "as of" reads, Rule 4)."""
        row = self.store.one(
            "SELECT max(decided_at) FROM quality_item WHERE sid = ? AND target = 'daily_bar' "
            "AND status = 'accepted' AND json_extract_string(target_key, '$.session_date') = ?",
            [sid, day.isoformat()],
        )
        return row[0] if row else None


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
