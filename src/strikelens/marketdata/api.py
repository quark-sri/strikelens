"""Market data read API for other features (contracts/read-api.md).

Other features use only these functions. They never read the database directly. The
functions only read; they never call a vendor (Rule 8).
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from strikelens.config.marketdata import UniverseConfig
from strikelens.core.clock import Clock, SystemClock
from strikelens.core.timeutil import require_aware, to_eastern
from strikelens.marketdata.adjustment import AdjAction, PriceBar, adjust, to_adjustment
from strikelens.marketdata.domain import (
    Action,
    ActionsResult,
    Adjustment,
    Bar,
    BarsResult,
    InvalidRequestError,
    MembersResult,
    Notice,
    NoticeCode,
    Session,
    StoreUnavailableError,
)
from strikelens.marketdata.ingest.backfill import last_closed_session as _last_closed
from strikelens.marketdata.membership import (
    INDEX_CODES,
    resolve_universe,
    session_on_or_before,
    survivorship_notice,
)
from strikelens.marketdata.ports import TradingCalendar
from strikelens.marketdata.store.db import Store
from strikelens.marketdata.store.repositories import Repository, from_json

__all__ = [
    "Action",
    "ActionsResult",
    "Adjustment",
    "Bar",
    "BarsResult",
    "CalendarReader",
    "InvalidRequestError",
    "MarketDataReader",
    "MembersResult",
    "Notice",
    "NoticeCode",
    "Session",
    "StoreUnavailableError",
    "get_corporate_actions",
    "get_daily_bars",
    "get_index_members",
    "get_intraday_bars",
    "get_universe",
    "is_session",
    "is_stale",
    "last_closed_session",
    "open_reader",
    "select_actions",
    "session_open_close",
    "sessions",
    "use_reader",
]


class _Missing:
    """The default of ``adjustment``: a call that does not name one fails (Rule 1)."""

    def __repr__(self) -> str:
        return "<no adjustment>"


_MISSING: Any = _Missing()
READABLE = ("clean", "confirmed_large_move", "accepted_by_owner")


def _check_range(start: date, end: date) -> None:
    if start > end:
        raise InvalidRequestError(f"start {start} is after end {end}")


def is_stale(
    last_readable: date | None,
    last_closed: date | None,
    request_end: date,
    delisted_on: date | None,
) -> bool:
    """FR-032b, Q21: a listed symbol is stale when its last readable session is before the
    last closed session and the request reaches that session. A delisted symbol is not."""
    if delisted_on is not None or last_closed is None or request_end < last_closed:
        return False
    return last_readable is None or last_readable < last_closed


def select_actions(
    symbol: str, rows: Sequence[tuple[int, AdjAction]], quarantined: set[int]
) -> tuple[list[AdjAction], Notice | None]:
    """Leave out the quarantined actions, and name them in a notice (FR-028a, Q38)."""
    used = [a for action_id, a in rows if action_id not in quarantined]
    left_out = tuple(a.ex_date for action_id, a in rows if action_id in quarantined)
    if not left_out:
        return used, None
    notice = Notice(
        NoticeCode.QUARANTINED_ACTION,
        f"{symbol}: a quarantined corporate action is not in the adjustment",
        symbols=(symbol,),
        dates=left_out,
    )
    return used, notice


class CalendarReader:
    """The calendar read functions. They need no store."""

    def __init__(self, calendar: TradingCalendar, clock: Clock | None = None):
        self.calendar = calendar
        self.clock = clock or SystemClock()

    def _as_of(self, as_of: datetime | None) -> datetime:
        return self.clock.now() if as_of is None else require_aware(as_of)

    # --- calendar (FR-010, FR-010a, FR-011) ----------------------------------------------

    def is_session(self, day: date) -> bool:
        return self.calendar.is_session(day)

    def sessions(self, start: date, end: date) -> tuple[Session, ...]:
        _check_range(start, end)
        return tuple(self.calendar.sessions(start, end))

    def session_open_close(self, day: date) -> tuple[datetime, datetime]:
        if not self.calendar.is_session(day):
            raise InvalidRequestError(f"{day} is not an XNYS session")
        return self.calendar.open_close_utc(day)

    def last_closed_session(self, now: datetime | None = None) -> date:
        """The latest session whose close is at or before ``now`` (inclusive)."""
        return _last_closed(self.calendar, self._as_of(now))


class MarketDataReader(CalendarReader):
    """The read functions on one store. The module functions use a default reader."""

    def __init__(
        self,
        store: Store,
        calendar: TradingCalendar,
        clock: Clock | None = None,
        universe: UniverseConfig | None = None,
    ):
        super().__init__(calendar, clock)
        self.store = store
        self.repo = Repository(store)
        self.universe = universe or UniverseConfig()

    def _sid(self, ticker: str, end: date) -> int | None:
        return self.repo.resolve(ticker, end) or self.repo.resolve_latest(ticker)

    # --- daily bars -----------------------------------------------------------------------

    def _bars_at(self, sid: int, start: date, end: date, as_of: datetime) -> list[dict[str, Any]]:
        """The bars of ``sid`` as they were at ``as_of`` (Rule 4): newer values give way to
        the old values of the first revision after ``as_of``."""
        out: list[dict[str, Any]] = []
        rows = self.store.query(
            "SELECT session_date, open, high, low, close, volume, source, retrieved_at, "
            "quality_status FROM daily_bar WHERE sid = ? AND session_date BETWEEN ? AND ? "
            "ORDER BY session_date",
            [sid, start, end],
        )
        for day, o, h, lo, c, v, source, retrieved_at, status in rows:
            values: dict[str, Any] | None = {
                "open": o,
                "high": h,
                "low": lo,
                "close": c,
                "volume": v,
                "source": source,
                "retrieved_at": retrieved_at,
                "quality_status": status,
            }
            if retrieved_at > as_of:
                rev = self.store.one(
                    "SELECT old_values FROM bar_revision WHERE sid = ? AND session_date = ? "
                    "AND changed_at > ? ORDER BY changed_at LIMIT 1",
                    [sid, day, as_of],
                )
                values = None
                if rev is not None:
                    old = from_json(rev[0])
                    old_at = datetime.fromisoformat(old["retrieved_at"])
                    if old_at <= as_of:
                        values = {
                            "open": Decimal(old["open"]),
                            "high": Decimal(old["high"]),
                            "low": Decimal(old["low"]),
                            "close": Decimal(old["close"]),
                            "volume": int(old["volume"]),
                            "source": old["source"],
                            "retrieved_at": old_at,
                            "quality_status": old.get("quality_status", "clean"),
                        }
            if values is not None and values["quality_status"] == "accepted_by_owner":
                decided_at = self.repo.bar_decided_at(sid, day)
                if decided_at is not None and decided_at > as_of:
                    values["quality_status"] = "quarantined"  # not yet accepted at as_of
            if values is not None:
                values["session_date"] = day
                out.append(values)
        return out

    def _actions_at(
        self, symbol: str, sid: int, as_of: datetime
    ) -> tuple[list[AdjAction], Notice | None]:
        """Known actions for the adjustment, without the quarantined ones (Rule 4, Rule 5b)."""
        quarantined = {
            int(from_json(r[0])["action_id"])
            for r in self.store.query(
                "SELECT target_key FROM quality_item WHERE sid = ? AND target = 'corporate_action' "
                "AND severity = 'quarantine' AND status = 'open'",
                [sid],
            )
        }
        rows: list[tuple[int, AdjAction]] = []
        for action_id, kind, ex, s_from, s_to, cash, known_at in self.store.query(
            "SELECT action_id, action_type, ex_date, split_from, split_to, cash_amount, known_at "
            "FROM corporate_action WHERE sid = ? AND known_at <= ? ORDER BY ex_date",
            [sid, as_of],
        ):
            ex_open = self.calendar.open_close_utc(ex)[0] if self.calendar.is_session(ex) else None
            action = AdjAction(
                kind,
                ex,
                split_from=s_from,
                split_to=s_to,
                cash_amount=Decimal(cash) if cash is not None else None,
                known_at=known_at,
                ex_open_utc=ex_open,
            )
            rows.append((int(action_id), action))
        return select_actions(symbol, rows, quarantined)

    def _prev_closes(
        self, sid: int, actions: Sequence[AdjAction], as_of: datetime
    ) -> dict[date, Decimal]:
        out: dict[date, Decimal] = {}
        for a in actions:
            if a.cash_amount is None:
                continue
            row = self.store.one(
                "SELECT close FROM daily_bar WHERE sid = ? AND session_date < ? "
                "AND retrieved_at <= ? AND quality_status IN ('clean', 'confirmed_large_move', "
                "'accepted_by_owner') ORDER BY session_date DESC LIMIT 1",
                [sid, a.ex_date, as_of],
            )
            if row is not None:
                out[a.ex_date] = Decimal(row[0])
        return out

    def _last_readable(self, sid: int, as_of: datetime) -> date | None:
        row = self.store.one(
            "SELECT max(session_date) FROM daily_bar WHERE sid = ? AND retrieved_at <= ? "
            "AND quality_status IN ('clean', 'confirmed_large_move', 'accepted_by_owner')",
            [sid, as_of],
        )
        return row[0] if row else None

    def get_daily_bars(
        self,
        symbols: Sequence[str],
        start: date,
        end: date,
        *,
        adjustment: Adjustment = _MISSING,
        as_of: datetime | None = None,
    ) -> BarsResult:
        adj = to_adjustment(adjustment)
        _check_range(start, end)
        moment = self._as_of(as_of)
        bars: list[Bar] = []
        notices: list[Notice] = []
        unknown: list[str] = []
        stale: list[str] = []
        last_dates: list[date] = []
        try:
            last_closed: date | None = _last_closed(self.calendar, moment)
        except InvalidRequestError:
            last_closed = None
        for symbol in symbols:
            ticker = symbol.upper()
            sid = self._sid(ticker, end)
            security = self.repo.get_security(sid) if sid is not None else None
            if sid is None or security is None:
                unknown.append(ticker)
                continue
            if security.history_status == "not_available":
                notices.append(
                    Notice(
                        NoticeCode.HISTORY_NOT_AVAILABLE,
                        f"no source has history for {ticker}",
                        symbols=(ticker,),
                    )
                )
            rows = self._bars_at(sid, start, end, moment)
            readable = [r for r in rows if r["quality_status"] in READABLE]
            held = [r["session_date"] for r in rows if r["quality_status"] == "quarantined"]
            if held:
                notices.append(
                    Notice(
                        NoticeCode.QUARANTINED_GAP,
                        f"{ticker}: {len(held)} quarantined bar(s) left out",
                        symbols=(ticker,),
                        dates=tuple(held),
                    )
                )
            actions: list[AdjAction] = []
            if adj is not Adjustment.RAW:
                actions, action_notice = self._actions_at(ticker, sid, moment)
                if action_notice is not None:
                    notices.append(action_notice)
            price_bars = [
                PriceBar(r["session_date"], r["open"], r["high"], r["low"], r["close"], r["volume"])
                for r in readable
            ]
            adjusted = adjust(
                price_bars,
                actions,
                adj,
                as_of=moment,
                prev_close=self._prev_closes(sid, actions, moment),
            )
            for r, p in zip(readable, adjusted, strict=True):
                bars.append(
                    Bar(
                        symbol=ticker,
                        sid=sid,
                        session_date=p.day,
                        start_utc=None,
                        open=p.open,
                        high=p.high,
                        low=p.low,
                        close=p.close,
                        volume=p.volume,
                        source=r["source"],
                        retrieved_at=r["retrieved_at"],
                    )
                )
            delisted_on = (
                security.delisted_on
                if security.delisted_on is not None and security.delisted_on <= moment.date()
                else None
            )
            last = self._last_readable(sid, moment)
            if delisted_on is None and last is not None:
                last_dates.append(last)
            if is_stale(last, last_closed, end, delisted_on):
                stale.append(ticker)
        if unknown:
            notices.append(
                Notice(
                    NoticeCode.UNKNOWN_SYMBOL,
                    f"unknown symbol(s): {', '.join(unknown)}",
                    symbols=tuple(unknown),
                )
            )
        if stale:
            notices.append(
                Notice(
                    NoticeCode.STALE_DATA,
                    f"no bar for the last closed session {last_closed}: {', '.join(stale)}",
                    symbols=tuple(stale),
                )
            )
        return BarsResult(
            bars=tuple(bars),
            adjustment=adj,
            as_of=moment,
            last_complete_session=min(last_dates) if last_dates else None,
            notices=tuple(notices),
        )

    # --- corporate actions ----------------------------------------------------------------

    def get_corporate_actions(
        self, symbols: Sequence[str], start: date, end: date, *, as_of: datetime | None = None
    ) -> ActionsResult:
        _check_range(start, end)
        moment = self._as_of(as_of)
        out: list[Action] = []
        unknown: list[str] = []
        for symbol in symbols:
            ticker = symbol.upper()
            sid = self._sid(ticker, end)
            if sid is None:
                unknown.append(ticker)
                continue
            for kind, ex, s_from, s_to, cash, review, known_at, source in self.store.query(
                "SELECT action_type, ex_date, split_from, split_to, cash_amount, needs_review, "
                "known_at, source FROM corporate_action WHERE sid = ? AND ex_date BETWEEN ? AND ? "
                "AND known_at <= ? ORDER BY ex_date, action_type",
                [sid, start, end, moment],
            ):
                out.append(
                    Action(
                        symbol=ticker,
                        sid=sid,
                        action_type=kind,
                        ex_date=ex,
                        split_from=s_from,
                        split_to=s_to,
                        cash_amount=Decimal(cash) if cash is not None else None,
                        needs_review=bool(review),
                        known_at=known_at,
                        source=source,
                    )
                )
        notices = (
            (
                Notice(
                    NoticeCode.UNKNOWN_SYMBOL,
                    f"unknown symbol(s): {', '.join(unknown)}",
                    symbols=tuple(unknown),
                ),
            )
            if unknown
            else ()
        )
        return ActionsResult(actions=tuple(out), as_of=moment, notices=notices)

    # --- intraday bars (FR-009, FR-009a) ---------------------------------------------------

    def _intraday_at(
        self, sid: int, interval: str, start_utc: datetime, end_utc: datetime, as_of: datetime
    ) -> list[dict[str, Any]]:
        """The intraday bars as they were at ``as_of`` (Rule 4), like ``_bars_at``."""
        out: list[dict[str, Any]] = []
        for start, o, h, lo, c, v, status, source, retrieved_at in self.repo.intraday_rows(
            sid, interval, start_utc, end_utc
        ):
            row = {
                "start_utc": start,
                "open": o,
                "high": h,
                "low": lo,
                "close": c,
                "volume": int(v),
                "source": source,
                "retrieved_at": retrieved_at,
                "quality_status": str(status),
            }
            if retrieved_at > as_of:
                old = self.store.one(
                    "SELECT old_values FROM bar_revision WHERE sid = ? AND interval = ? "
                    "AND start_utc = ? AND changed_at > ? ORDER BY changed_at LIMIT 1",
                    [sid, interval, start, as_of],
                )
                if old is None:
                    continue
                values = from_json(old[0])
                old_at = datetime.fromisoformat(values["retrieved_at"])
                if old_at > as_of:
                    continue
                row |= {k: Decimal(values[k]) for k in ("open", "high", "low", "close")}
                row |= {"volume": int(values["volume"]), "source": values["source"]}
                row["retrieved_at"] = old_at
            out.append(row)
        return out

    def get_intraday_bars(
        self,
        symbols: Sequence[str],
        start_utc: datetime,
        end_utc: datetime,
        *,
        interval: str,
        adjustment: Adjustment = _MISSING,
        as_of: datetime | None = None,
    ) -> BarsResult:
        """Intraday bars with the rules of the daily read: a required adjustment (Rule 1), no
        quarantined bar (Rule 2), STALE_DATA (Rule 3) and as-of (Rule 4)."""
        adj = to_adjustment(adjustment)
        if interval not in ("5m", "1h"):
            raise InvalidRequestError(f"unknown interval {interval!r}; allowed: 5m, 1h")
        start_utc, end_utc = require_aware(start_utc), require_aware(end_utc)
        if start_utc > end_utc:
            raise InvalidRequestError(f"start {start_utc} is after end {end_utc}")
        moment = self._as_of(as_of)
        try:
            last_closed: date | None = _last_closed(self.calendar, moment)
        except InvalidRequestError:
            last_closed = None
        end_day = to_eastern(end_utc).date()
        bars: list[Bar] = []
        notices: list[Notice] = []
        unknown: list[str] = []
        stale: list[str] = []
        last_dates: list[date] = []
        for symbol in symbols:
            ticker = symbol.upper()
            sid = self._sid(ticker, end_day)
            security = self.repo.get_security(sid) if sid is not None else None
            if sid is None or security is None:
                unknown.append(ticker)
                continue
            rows = self._intraday_at(sid, interval, start_utc, end_utc, moment)
            readable = [r for r in rows if r["quality_status"] in READABLE]
            held = [r for r in rows if r["quality_status"] == "quarantined"]
            if held:
                notices.append(
                    Notice(
                        NoticeCode.QUARANTINED_GAP,
                        f"{ticker}: {len(held)} quarantined {interval} bar(s) left out",
                        symbols=(ticker,),
                        dates=tuple(sorted({to_eastern(r["start_utc"]).date() for r in held})),
                    )
                )
            actions: list[AdjAction] = []
            if adj is not Adjustment.RAW:
                actions, action_notice = self._actions_at(ticker, sid, moment)
                if action_notice is not None:
                    notices.append(action_notice)
            days = [to_eastern(r["start_utc"]).date() for r in readable]
            price_bars = [
                PriceBar(d, r["open"], r["high"], r["low"], r["close"], r["volume"])
                for d, r in zip(days, readable, strict=True)
            ]
            adjusted = adjust(
                price_bars,
                actions,
                adj,
                as_of=moment,
                prev_close=self._prev_closes(sid, actions, moment),
            )
            for r, p in zip(readable, adjusted, strict=True):
                bars.append(
                    Bar(
                        symbol=ticker,
                        sid=sid,
                        session_date=p.day,
                        start_utc=r["start_utc"],
                        open=p.open,
                        high=p.high,
                        low=p.low,
                        close=p.close,
                        volume=p.volume,
                        source=r["source"],
                        retrieved_at=r["retrieved_at"],
                    )
                )
            last = max(days) if days else None
            delisted_on = security.delisted_on
            if delisted_on is None and last is not None:
                last_dates.append(last)
            if is_stale(last, last_closed, end_day, delisted_on):
                stale.append(ticker)
        if unknown:
            notices.append(
                Notice(
                    NoticeCode.UNKNOWN_SYMBOL,
                    f"unknown symbol(s): {', '.join(unknown)}",
                    symbols=tuple(unknown),
                )
            )
        if stale:
            notices.append(
                Notice(
                    NoticeCode.STALE_DATA,
                    f"no {interval} bar for the last closed session {last_closed}: "
                    f"{', '.join(stale)}",
                    symbols=tuple(stale),
                )
            )
        return BarsResult(
            bars=tuple(bars),
            adjustment=adj,
            as_of=moment,
            last_complete_session=min(last_dates) if last_dates else None,
            notices=tuple(notices),
        )

    # --- index membership and the universe (FR-001, FR-008a, FR-014, FR-015) -------------

    def _members(self, index_code: str, day: date) -> list[tuple[str, int]]:
        out = []
        for sid in self.repo.member_sids(index_code, day):
            ticker = self.repo.ticker_of(sid, day) or self.repo.ticker_of(sid)
            if ticker is not None:
                out.append((ticker, sid))
        return sorted(out)

    def get_index_members(self, index_code: str, on: date) -> MembersResult:
        """The members on ``on``; a date that is not a session gives the members of the last
        session before it (FR-014). Rule 5: SURVIVORSHIP_BIAS and HISTORY_NOT_AVAILABLE."""
        if index_code not in INDEX_CODES:
            raise InvalidRequestError(
                f"unknown index {index_code!r}; allowed: {', '.join(INDEX_CODES)}"
            )
        day = session_on_or_before(self.calendar, on)
        members = self._members(index_code, day)
        notices: list[Notice] = []
        bias = survivorship_notice(self.repo.coverage(), [index_code], on)
        if bias is not None:
            notices.append(bias)
        missing = [
            t
            for t, sid in members
            if (s := self.repo.get_security(sid)) is not None
            and s.history_status == "not_available"
        ]
        if missing:
            notices.append(
                Notice(
                    NoticeCode.HISTORY_NOT_AVAILABLE,
                    f"no source has history for {', '.join(missing)}",
                    symbols=tuple(missing),
                )
            )
        return MembersResult(index_code, on, tuple(t for t, _ in members), tuple(notices))

    def get_universe(self, name: str, on: date) -> MembersResult:
        """The configured universe on ``on`` (FR-001): index members, ETFs and the watchlist.
        Only the indexes give a SURVIVORSHIP_BIAS notice (FR-015, EC-11)."""
        if name != "default":
            raise InvalidRequestError(f"unknown universe {name!r}; allowed: default")
        day = session_on_or_before(self.calendar, on)
        indexes: list[str] = list(self.universe.indexes)
        members = {i: [t for t, _ in self._members(i, day)] for i in indexes}
        symbols = resolve_universe(members, indexes, self.universe.etfs, self.universe.watchlist)
        bias = survivorship_notice(self.repo.coverage(), indexes, on)
        return MembersResult(name, on, tuple(symbols), (bias,) if bias else ())


# --- module functions (the contract) -----------------------------------------------------------

_reader: MarketDataReader | None = None


def _default_reader() -> MarketDataReader:
    """Open the store of the configuration read-only, once for each process."""
    global _reader
    if _reader is None:
        import os
        from pathlib import Path

        from strikelens.calendar.xnys import XnysCalendar
        from strikelens.config.marketdata import load_config

        config = load_config(Path(os.environ.get("STRIKELENS_CONFIG", "config/marketdata.yaml")))
        clock = SystemClock()
        store = Store.open(Path(config.store.path), writer=False, clock=clock)
        _reader = MarketDataReader(
            store, XnysCalendar(config.extra_closures), clock, universe=config.universe
        )
    return _reader


def _calendar_reader() -> CalendarReader:
    """The reader of ``use_reader``, or a calendar from configuration with no store."""
    if _reader is not None:
        return _reader
    import os
    from pathlib import Path

    from strikelens.calendar.xnys import XnysCalendar
    from strikelens.config.marketdata import load_config

    config = load_config(Path(os.environ.get("STRIKELENS_CONFIG", "config/marketdata.yaml")))
    return CalendarReader(XnysCalendar(config.extra_closures))


@contextmanager
def use_reader(reader: MarketDataReader) -> Iterator[MarketDataReader]:
    """Make ``reader`` the default reader inside the block (tests, other features)."""
    global _reader
    previous, _reader = _reader, reader
    try:
        yield reader
    finally:
        _reader = previous


@contextmanager
def open_reader(
    store_path: Path | None = None, *, clock: Clock | None = None
) -> Iterator[MarketDataReader]:
    """Open a read-only reader for one block of work and close it at the end (FR-032c).

    Inside the block, the module functions use this reader. ``store_path`` defaults to the
    store of the configuration. A writer can open the file after the block.
    """
    import os

    from strikelens.calendar.xnys import XnysCalendar
    from strikelens.config.marketdata import load_config

    config = load_config(Path(os.environ.get("STRIKELENS_CONFIG", "config/marketdata.yaml")))
    path = Path(store_path) if store_path is not None else Path(config.store.path)
    used_clock = clock if clock is not None else SystemClock()
    store = Store.open(path, writer=False, clock=used_clock)
    reader = MarketDataReader(
        store, XnysCalendar(config.extra_closures), used_clock, universe=config.universe
    )
    try:
        with use_reader(reader):
            yield reader
    finally:
        store.close()


def get_daily_bars(
    symbols: Sequence[str],
    start: date,
    end: date,
    *,
    adjustment: Adjustment = _MISSING,
    as_of: datetime | None = None,
) -> BarsResult:
    return _default_reader().get_daily_bars(symbols, start, end, adjustment=adjustment, as_of=as_of)


def get_intraday_bars(
    symbols: Sequence[str],
    start_utc: datetime,
    end_utc: datetime,
    *,
    interval: str,
    adjustment: Adjustment = _MISSING,
    as_of: datetime | None = None,
) -> BarsResult:
    return _default_reader().get_intraday_bars(
        symbols, start_utc, end_utc, interval=interval, adjustment=adjustment, as_of=as_of
    )


def get_corporate_actions(
    symbols: Sequence[str], start: date, end: date, *, as_of: datetime | None = None
) -> ActionsResult:
    return _default_reader().get_corporate_actions(symbols, start, end, as_of=as_of)


def get_index_members(index_code: str, on: date) -> MembersResult:
    return _default_reader().get_index_members(index_code, on)


def get_universe(name: str, on: date) -> MembersResult:
    return _default_reader().get_universe(name, on)


def is_session(day: date) -> bool:
    return _calendar_reader().is_session(day)


def sessions(start: date, end: date) -> tuple[Session, ...]:
    return _calendar_reader().sessions(start, end)


def session_open_close(day: date) -> tuple[datetime, datetime]:
    return _calendar_reader().session_open_close(day)


def last_closed_session(now: datetime | None = None) -> date:
    return _calendar_reader().last_closed_session(now)
