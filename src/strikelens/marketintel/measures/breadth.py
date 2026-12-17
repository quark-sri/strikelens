"""Market breadth (spec FR-013 to FR-019, Terms "Advancing" and "New high"; research R4, R5;
data-model.md ``breadth``).

Two layers:
1. ``load_breadth_inputs`` reads the point-in-time members of one index on the data date and
   their split-adjusted closes through the spec 001 read API (one reader block, through
   ``series.load_closes``). It decides which closes are clean.
2. ``breadth_measures`` is pure: it gives the ``BreadthResult`` from the inputs.

Clean close. A member's close on a session is clean when the bar exists and no spec 001 notice
of kind STALE_DATA or QUARANTINED_GAP names the member (or names no symbol) for that session.
A notice with no dates names the LAST session of the read (the data date), because spec 001
gives STALE_DATA for "no bar for the last closed session" with no dates.

History rule (decisions Q20, the same rule as the regime). Averages and the high-low window use
the last N AVAILABLE clean closes; a session with no clean close is skipped.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, cast

import numpy as np
from numpy.typing import NDArray

from strikelens.config.marketintel import BreadthConfig
from strikelens.marketdata.api import Adjustment
from strikelens.marketintel.domain import BreadthResult, Notice, NoticeCode
from strikelens.marketintel.ports import MarketReaderFactory
from strikelens.marketintel.series import load_closes

__all__ = [
    "BreadthInputs",
    "MemberInput",
    "YearCoverage",
    "ad_line",
    "breadth_measures",
    "build_breadth_inputs",
    "coverage_by_year",
    "load_breadth_inputs",
]

FloatArray = NDArray[np.float64]

_BAD_CLOSE_CODES = frozenset({NoticeCode.STALE_DATA, NoticeCode.QUARANTINED_GAP})


@dataclass(frozen=True)
class MemberInput:
    """One member on the data date.

    ``close`` is the clean close of the data date, or None. ``prev_close`` is the clean close of
    the PREVIOUS SESSION of the calendar (not the last available one), or None.
    ``history`` holds the clean closes BEFORE the data date, oldest first, gaps skipped.
    ``has_bars`` is false when the member has no bar at all in the read window ("no bars from
    any source", FR-019).
    """

    symbol: str
    close: float | None
    prev_close: float | None
    history: FloatArray
    has_bars: bool = True


@dataclass(frozen=True)
class BreadthInputs:
    index_code: str
    data_date: date
    members: tuple[MemberInput, ...]
    notices: tuple[Notice, ...]  # spec 001 notices of the member list and of the bar read
    as_of: datetime


def load_breadth_inputs(
    factory: MarketReaderFactory,
    index_code: str,
    data_date: date,
    *,
    sessions: Sequence[date],
    as_of: datetime | None = None,
) -> BreadthInputs:
    """Read the members of ``index_code`` on ``data_date`` (FR-014) and their closes.

    ``sessions`` are the calendar sessions to read, oldest first, ending on ``data_date``. The
    caller gives enough sessions for the longest window plus one (default 253 available
    closes; give some more sessions for gaps). Each member keeps the closes of the company
    that was the member on that date (the spec 001 read API resolves the ticker).
    """
    days = tuple(sessions)
    if not days:
        raise ValueError("sessions must not be empty")
    # Step 1: the members. Step 2: the closes of the members.
    member_read = load_closes(
        [], days[-1:], factory=factory, as_of=as_of, members_of=(index_code, data_date)
    )
    symbols = member_read.members
    series = load_closes(symbols, days, factory=factory, as_of=as_of)
    return build_breadth_inputs(
        index_code,
        data_date,
        symbols,
        days,
        series.closes,
        notices=series.notices,
        member_notices=member_read.notices,
        as_of=series.as_of,
        last_read_session=days[-1],
    )


def build_breadth_inputs(
    index_code: str,
    data_date: date,
    symbols: Sequence[str],
    days: Sequence[date],
    closes: Mapping[str, FloatArray],
    *,
    notices: Sequence[Notice],
    member_notices: Sequence[Notice],
    as_of: datetime,
    last_read_session: date | None,
) -> BreadthInputs:
    """Pure part of ``load_breadth_inputs``: the inputs of one date from a series slice.

    ``days`` is the window of the date, oldest first, ending on ``data_date``. ``closes`` has
    the raw closes (NaN for no bar) of at least ``symbols``, aligned to ``days``. ``notices`` are
    the spec 001 notices of the bar read. A notice with no dates names ``last_read_session``,
    the last session of the READ (it counts only when that session is in the window; None: the
    read does not end on the data date of the notice, so a dateless notice is left out).
    """
    count = len(days)
    raw = (
        np.vstack([closes[s.upper()] for s in symbols])
        if symbols
        else np.empty((0, count), dtype=np.float64)
    )
    clean = ~np.isnan(raw)
    day_index = {day: i for i, day in enumerate(days)}
    member_set = {s.upper() for s in symbols}
    kept: list[Notice] = []
    for notice in notices:
        named = {x.upper() for x in notice.symbols}
        if named and not named & member_set:
            continue  # the notice names no member of this date
        if notice.code not in _BAD_CLOSE_CODES:
            kept.append(notice)
            continue
        if notice.dates:
            columns = [day_index[d] for d in notice.dates if d in day_index]
        else:
            columns = (
                [day_index[last_read_session]]
                if last_read_session is not None and last_read_session in day_index
                else []
            )
        if not columns:
            continue
        kept.append(notice)
        rows = [i for i, s in enumerate(symbols) if s.upper() in named] if named else None
        clean[np.ix_(rows if rows is not None else list(range(len(symbols))), columns)] = False
    members: list[MemberInput] = []
    for i, symbol in enumerate(symbols):
        row = raw[i]
        ok = clean[i]
        history = row[:-1][ok[:-1]]
        members.append(
            MemberInput(
                symbol=symbol,
                close=float(row[-1]) if ok[-1] else None,
                prev_close=float(row[-2]) if count >= 2 and ok[-2] else None,
                history=history.astype(np.float64),
                has_bars=bool(np.any(~np.isnan(row))),
            )
        )
    return BreadthInputs(
        index_code=index_code,
        data_date=data_date,
        members=tuple(members),
        notices=(*member_notices, *kept),
        as_of=as_of,
    )


def breadth_measures(
    inputs: BreadthInputs,
    *,
    config: BreadthConfig,
    prev_ad_line: int,
) -> BreadthResult:
    """The breadth result of one index on the data date.

    - ``members``: the count of point-in-time members. ``covered``: members with a clean close
      on the data date. ``coverage`` = covered / members (a ratio, 0.0 when members is 0).
    - Counts (FR-013, FR-013a): only members with a clean close today AND on the previous
      session. Up when close > prev_close, down when lower, unchanged when exactly equal.
      ``left_out_no_prev`` = covered members with no clean previous close.
      ``net_advances`` = advancing − declining. ``ad_line`` = ``prev_ad_line`` + net_advances.
    - Percent above each average N of ``config.sma`` (FR-016): over covered members with at
      least N available closes including the data date (history + today). Above means
      close > average (equal is not above). ``left_out_N`` = covered members with too little
      history. The percent is None when no member is measured. Values 0 to 100.
    - New highs and lows (FR-017): over covered members with at least
      ``config.high_low_window`` previous closes. The window is the last
      ``high_low_window`` closes of ``history`` (the data date is NOT in it). New high:
      close > max; new low: close < min (equal is neither). ``left_out_52w`` = covered members
      with fewer previous closes.
    - ``incomplete`` (FR-018): coverage < ``config.coverage_min_pct`` / 100 (the limit is
      inclusive: 0.950 is complete).
    - Survivorship (FR-019): add a ``SURVIVORSHIP_BIAS`` notice when the input notices have one,
      or when a member has no bars at all (``has_bars`` false) or is named in a
      HISTORY_NOT_AVAILABLE notice (counted once); the text names the count. Keep
      the STALE_DATA and QUARANTINED_GAP notices of the input in ``notices``.
    """
    total = len(inputs.members)
    covered_members = [m for m in inputs.members if m.close is not None]
    covered = len(covered_members)
    coverage = covered / total if total else 0.0

    advancing = declining = unchanged = left_out_no_prev = 0
    for m in covered_members:
        if m.prev_close is None:
            left_out_no_prev += 1
        elif m.close > m.prev_close:  # type: ignore[operator]
            advancing += 1
        elif m.close < m.prev_close:  # type: ignore[operator]
            declining += 1
        else:
            unchanged += 1
    net = advancing - declining

    pct: dict[int, float | None] = {}
    left_out: dict[int, int] = {}
    for n in config.sma:
        above = measured = 0
        for m in covered_members:
            if len(m.history) + 1 < n:
                continue
            measured += 1
            tail = m.history[len(m.history) - (n - 1) :] if n > 1 else m.history[:0]
            average = (float(tail.sum()) + float(m.close)) / n  # type: ignore[arg-type]
            if m.close > average:  # type: ignore[operator]
                above += 1
        pct[n] = 100.0 * above / measured if measured else None
        left_out[n] = covered - measured

    window = config.high_low_window
    highs = lows = left_out_52w = 0
    for m in covered_members:
        if len(m.history) < window:
            left_out_52w += 1
            continue
        recent = m.history[len(m.history) - window :]
        if m.close > float(recent.max()):  # type: ignore[operator]
            highs += 1
        elif m.close < float(recent.min()):  # type: ignore[operator]
            lows += 1

    notices = [n for n in inputs.notices if n.code in _BAD_CLOSE_CODES]
    bias = [n for n in inputs.notices if n.code == NoticeCode.SURVIVORSHIP_BIAS]
    no_history = {
        x.upper()
        for n in inputs.notices
        if n.code == NoticeCode.HISTORY_NOT_AVAILABLE
        for x in n.symbols
    }
    # A member counts once, when it has no bars or a notice says no source has its history.
    no_source = sum(1 for m in inputs.members if not m.has_bars or m.symbol.upper() in no_history)
    if bias or no_source:
        text = bias[0].text if bias else "The member history is not complete."
        if no_source:
            text += f" {no_source} members have no bars from any source."
        notices.append(Notice(NoticeCode.SURVIVORSHIP_BIAS, text))

    return BreadthResult(
        data_date=inputs.data_date,
        index_code=cast(Literal["SP500", "NDX", "R1000"], inputs.index_code),
        members=total,
        covered=covered,
        coverage=coverage,
        advancing=advancing,
        declining=declining,
        unchanged=unchanged,
        left_out_no_prev=left_out_no_prev,
        net_advances=net,
        ad_line=prev_ad_line + net,
        pct_above_20=pct.get(20),
        pct_above_50=pct.get(50),
        pct_above_200=pct.get(200),
        left_out_20=left_out.get(20, 0),
        left_out_50=left_out.get(50, 0),
        left_out_200=left_out.get(200, 0),
        new_highs=highs,
        new_lows=lows,
        left_out_52w=left_out_52w,
        incomplete=coverage < config.coverage_min_pct / 100,
        notices=tuple(notices),
    )


def ad_line(net_counts: Sequence[int]) -> list[int]:
    """The advance-decline line: the running sum of the daily net counts, oldest first
    (FR-015). The first value is the first net count."""
    return [int(v) for v in np.cumsum(np.asarray(net_counts, dtype=np.int64))]


@dataclass(frozen=True)
class YearCoverage:
    year: int
    on: date  # the session where the members were taken
    members: int
    with_bars: int
    coverage: float  # with_bars / members (0.0 when members is 0)


def coverage_by_year(
    factory: MarketReaderFactory,
    index_code: str,
    years: Sequence[int],
) -> tuple[YearCoverage, ...]:
    """For each year: the members of ``index_code`` on the last session of the year (or the last
    closed session, for the current year; a year after the last closed session is left out), and
    the share of them with at least one bar in that year (research R5, O-2;
    ``intel coverage``). One reader block for each year."""
    out: list[YearCoverage] = []
    for year in years:
        with factory() as reader:
            last_closed = reader.last_closed_session()
            if year > last_closed.year:
                continue  # no closed session yet in this year (for example, before the first close)
            if year == last_closed.year:
                on = last_closed
            else:
                on = reader.sessions(date(year, 1, 1), date(year, 12, 31))[-1].day
            symbols = reader.get_index_members(index_code, on).symbols
            with_bars = 0
            if symbols:
                bars = reader.get_daily_bars(
                    list(symbols), date(year, 1, 1), on, adjustment=Adjustment.SPLITS
                )
                with_bars = len({b.symbol for b in bars.bars} & {s.upper() for s in symbols})
        total = len(symbols)
        out.append(
            YearCoverage(
                year=year,
                on=on,
                members=total,
                with_bars=with_bars,
                coverage=with_bars / total if total else 0.0,
            )
        )
    return tuple(out)
