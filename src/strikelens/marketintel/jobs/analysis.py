"""The daily analysis job (plan.md Key Design Points 5, 5a and 5b; FR-004, FR-007, FR-007b,
FR-010a, FR-050a, FR-060).

US1 builds the regime section only. Later stories add their sections to ``analyze_date``.

Rules:
- Series start (research R4, FR-010a, SC-005). The window does NOT depend on the asked date. The
  replay starts at the FIRST stored benchmark session: the job reads the benchmark bars once from
  ``SERIES_FLOOR`` to the data date D and takes the calendar sessions from the first bar to D.
  The warm-up is the first ``WARM_UP_SESSIONS`` AVAILABLE closes. The regime is a replay
  (``measures.regime.replay``) of the raw states of the sessions after the warm-up up to D. It
  never reads a stored regime row (FR-010a, TC-014). The rolling arrays are made once; the result
  for a date d uses the series up to d. So a daily run, a catch-up and a re-run of d give the same
  regime, reasons, regime start and fingerprint.
- Gaps (decisions Q20). A gap is a session with no clean benchmark bar (no bar, or a stale or
  quarantined bar). The averages, the slope and the realized volatility use the last N AVAILABLE
  closes: the gap is skipped (log returns run between consecutive available closes). While a gap
  date is inside a window of a session (the long average with the slope, or the volatility
  window), the raw session has the notice INPUT_MISSING with the gap dates. Only a bad bar ON the
  session makes it stale (FR-012). When a measure of a session after the warm-up is not
  computable, the session is stale and has the notice SHORT_HISTORY.
- Raw state of a session: ``trend_rule`` on the close, the sma_short, the sma_long and the
  sma_long ``slope_sessions`` available closes before; ``classify_vol`` on the realized-volatility
  values up to the session and the VIX closes (intel store ``vix_value``, index ``VIX``) up to the
  session, or None when the VIX has no value on that session. A session is stale when its
  benchmark close is NaN or a spec 001 notice (STALE_DATA, QUARANTINED_GAP) names the benchmark on
  that date (FR-012). The notices of the data date go to the regime and the snapshot (FR-006).
- Short history. A data date inside the warm-up gives the result ``partial``, no regime (not
  available), the notice SHORT_HISTORY and NO snapshot.
- Catch-up (FR-050a, TC-023). The dates to analyze are each session after the warm-up up to the
  data date that has NO snapshot of the configuration version (a hole in the middle is filled
  too), in date order. One store query gives the stored snapshot dates. The data date itself
  is always analyzed again, so a re-run checks its fingerprint.
- Fingerprint (data-model.md ``snapshot.input_fingerprint``). A SHA-256 hash of: the benchmark
  close VALUES of the series up to the date (rounded to 6 decimals), the notice codes and dates,
  and, when the VIX is used, the VIX values of the percentile window of the date.
  The same fingerprint as the LATEST revision of (date, version) → write nothing (FR-007).
  Another fingerprint → the next revision (FR-007b). Earlier revisions stay.
- Snapshot write: ``repositories.write_snapshot`` (one transaction): the ``regime`` row (data-model
  ``regime``; ``inputs`` and ``reasons`` as JSON), and a ``regime_change`` row when the replay has a
  change ON the data date (``old_regime``/``new_regime`` text "uptrend, low"). ``sections``:
  ``{"regime": "ok" | "stale" | "not_available"}``. ``source_as_of`` = the ``as_of`` of the spec 001
  read. ``created_at`` comes from the store clock. ``macro_point_in_time`` true (no macro in US1).
- Run record (FR-004). One ``intel_run`` row of kind ``analysis`` for the call: start before the
  first read, end after the last write, both from the clock. ``data_date`` = the asked date.
  Result: ``no_change`` when nothing was written; ``partial`` when the regime of the data date is
  stale or not available; ``failed`` (and the error raised again) on an exception; else ``ok``.
  ``counts``: ``written``, ``skipped`` and ``notices``.
- Short connections (KDP 5b, FR-060). Each read opens a reader with ``deps.reader_factory`` and
  closes it at the end of the read. The intel store opens through ``deps.open_store`` for each
  write or read and closes at once. No connection stays open across a date.
- Cancel. Call ``cancel.check()`` before each date when a token is given.

Breadth (US2, FR-013 to FR-019):
- For each snapshot date d and each index of ``config.breadth_indexes``, in config order:
  ``measures.breadth.build_breadth_inputs`` (window: the last ``BREADTH_READ_SESSIONS`` calendar
  sessions up to d) and ``breadth_measures``. The reads are batched (SC-008): for each index ONE
  reader block gets the members of every date to analyze. Each ticker is read for each membership
  RUN (see ``_BreadthBatch``): one ``load_closes`` call for each run end date, ending on that
  date. The spec 001 API resolves a ticker on the end of the read, so the ticker has the company
  that was the member during the run. Known limit: a ticker that changes company on the same
  session where it stays a member is not seen (decisions.md Q27). A dateless stale notice counts
  only for the read that ends on the last date of the run.
- A-D line (FR-015, research R4): ``prev_ad_line`` = the sum of the stored ``net_advances`` of the
  index over all EARLIER snapshot dates of the configuration version (the latest revision of each
  date). The first snapshot date after the warm-up has ``prev_ad_line`` 0. A hole that is filled
  later, or an earlier date with a new revision, changes the line of every later date. So the
  job walks the stored dates in order with the running sum of the stored nets. The first date
  whose stored ``ad_line - net_advances`` differs from the running sum, or the first hole, starts
  the stale range: the job analyzes each later date up to the data date, in date order. A date
  whose inputs and ``prev_ad_line`` are unchanged is skipped (same fingerprint); the others get
  a new revision (FR-007b, TC-023).
- Fingerprint: also hashes, for each index, the member symbols and their clean close values in
  the read window (so late member bars give a new revision, FR-007b, TC-101), the notice codes
  and ``prev_ad_line`` (so a stale line is corrected). A close notice (STALE_DATA,
  QUARANTINED_GAP) with no dates is left out of the hash: it names the last session of one read,
  and its effect is already in the close values.
- Past date (FR-015). A run for a date before the latest stored snapshot date goes on up to the
  latest stored date: the later stored dates are analyzed again in date order, so their A-D lines
  are corrected in the same call. The run record keeps the asked date.
- Snapshot: one ``breadth`` row for each index (data-model ``breadth``; ``notices`` as JSON).
  ``sections["breadth"]``: ``incomplete`` when any index is incomplete, else ``ok``;
  ``not_available`` when an index has no members.
- Result: ``partial`` also when the breadth section is not ``ok``.
"""

from __future__ import annotations

import hashlib
import json
import math
from bisect import bisect_right
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime

import numpy as np
from numpy.typing import NDArray
from ulid import ULID

from strikelens.calendar.xnys import CALENDAR_START
from strikelens.config.marketintel import MarketIntelConfig
from strikelens.core.clock import Clock
from strikelens.marketintel.domain import (
    BreadthResult,
    Notice,
    NoticeCode,
    Reason,
    Regime,
    RegimeChange,
    RunKind,
    RunResult,
    RunTrigger,
)
from strikelens.marketintel.measures.breadth import (
    BreadthInputs,
    breadth_measures,
    build_breadth_inputs,
)
from strikelens.marketintel.measures.regime import RawSession, classify_vol, replay, trend_rule
from strikelens.marketintel.measures.stats import rolling_realized_vol, rolling_sma
from strikelens.marketintel.ports import CancelToken, MarketReaderFactory
from strikelens.marketintel.series import CloseSeries, load_closes
from strikelens.marketintel.store import repositories as repo
from strikelens.marketintel.store.db import IntelStore
from strikelens.marketintel.store.repositories import SnapshotKey

__all__ = [
    "BREADTH_READ_SESSIONS",
    "SERIES_FLOOR",
    "WARM_UP_SESSIONS",
    "AnalysisDeps",
    "AnalysisOutcome",
    "run_analysis",
]

WARM_UP_SESSIONS = 252  # spec "Default limits", decisions Q3
SERIES_FLOOR = date.fromisoformat(CALENDAR_START)  # the series starts at the first bar
BREADTH_READ_SESSIONS = 300  # 253 available closes (252 previous + today) plus room for gaps

_STALE_CODES = (NoticeCode.STALE_DATA, NoticeCode.QUARANTINED_GAP)
_VIX_CODE = "VIX"


@dataclass(frozen=True)
class AnalysisDeps:
    config: MarketIntelConfig
    config_version: str
    reader_factory: MarketReaderFactory
    open_store: Callable[[], AbstractContextManager[IntelStore]]  # a writer store for one step
    clock: Clock


@dataclass(frozen=True)
class AnalysisOutcome:
    run_id: str
    result: RunResult
    data_date: date
    written: tuple[SnapshotKey, ...]  # the snapshots that this call wrote, catch-up included
    skipped: tuple[date, ...]  # dates with the same fingerprint (FR-007)
    regime: Regime | None  # the regime of the data date
    change: RegimeChange | None  # the regime change ON the data date, if any
    revision: int | None  # the latest revision of the data date after the call
    notices: tuple[Notice, ...] = ()  # the notices when there is no regime (short history)


def _notices_on(notices: Sequence[Notice], day: date, benchmark: str) -> tuple[Notice, ...]:
    """The notices of one session: those that name its date, and the dateless notices that name
    the benchmark or no symbol (FR-006). A dateless STALE_DATA is left out: the job makes a
    STALE_DATA notice with the date for each session that has no bar (FR-012)."""
    return tuple(
        n
        for n in notices
        if day in n.dates
        or (
            not n.dates
            and n.code is not NoticeCode.STALE_DATA
            and (not n.symbols or benchmark in n.symbols)
        )
    )


def _is_stale_notice(notice: Notice, benchmark: str) -> bool:
    return notice.code in _STALE_CODES and (not notice.symbols or benchmark in notice.symbols)


def _fingerprint(
    *,
    closes: NDArray[np.float64],
    notices: Sequence[Notice],
    vix_window: Sequence[float] | None,
    breadth: Sequence[BreadthInputs] = (),
    prev_ad_lines: Sequence[int] = (),
) -> str:
    """Hash the close values, the notice codes and dates and the VIX window (see the docstring)."""
    digest = hashlib.sha256()
    digest.update(np.round(closes, 6).tobytes())
    notice_part = sorted((n.code.value, sorted(d.isoformat() for d in n.dates)) for n in notices)
    digest.update(json.dumps(notice_part).encode())
    vix_part = None if vix_window is None else [repr(round(v, 6)) for v in vix_window]
    digest.update(json.dumps(vix_part).encode())
    for inputs in breadth:
        digest.update(inputs.index_code.encode())
        for m in inputs.members:
            digest.update(
                json.dumps([m.symbol, m.close, m.prev_close, m.has_bars], default=repr).encode()
            )
            digest.update(np.round(m.history, 6).tobytes())
        # A close notice with no dates names the last session of one read. It is left out, so a
        # date that is analyzed again later (without that notice) keeps its fingerprint. The
        # effect of the notice is in the close values.
        codes = sorted(
            (n.code.value, sorted(d.isoformat() for d in n.dates))
            for n in inputs.notices
            if n.dates or n.code not in _STALE_CODES
        )
        digest.update(json.dumps(codes).encode())
    digest.update(json.dumps(list(prev_ad_lines)).encode())
    return digest.hexdigest()


def _reasons_json(reasons: Sequence[Reason]) -> list[dict[str, object]]:
    return [asdict(r) for r in reasons]


def _label(state: tuple[object, object]) -> str:
    return f"{state[0]}, {state[1]}"


def _num(value: float) -> float | None:
    return None if math.isnan(value) else float(value)


class _Window:
    """The raw state of each session of the series. The arrays are made once.

    The measures run on the compressed array of AVAILABLE closes (decisions Q20) and map back to
    the sessions.
    """

    def __init__(
        self,
        deps: AnalysisDeps,
        series: CloseSeries,
        vix: list[tuple[date, float]],
    ) -> None:
        cfg = deps.config.regime
        self.cfg = cfg
        self.series = series
        self.vix_dates = [d for d, _ in vix]
        self.vix_closes = [v for _, v in vix]
        self.benchmark = deps.config.benchmark.upper()
        self.raw_closes: NDArray[np.float64] = series.closes[self.benchmark]
        stale_days = {
            d for n in series.notices if _is_stale_notice(n, self.benchmark) for d in n.dates
        }
        self.closes = self.raw_closes.copy()
        for i, day in enumerate(series.sessions):
            if day in stale_days:
                self.closes[i] = np.nan
        self.valid = [i for i, c in enumerate(self.closes) if not np.isnan(c)]
        self.gaps = [i for i, c in enumerate(self.closes) if np.isnan(c)]
        self.pos = {i: p for p, i in enumerate(self.valid)}
        comp = self.closes[self.valid]
        self.sma_short = rolling_sma(comp, cfg.sma_short)
        self.sma_long = rolling_sma(comp, cfg.sma_long)
        self.rv = rolling_realized_vol(comp, cfg.rv_sessions)
        self.rv_ok = [float(v) for v in self.rv if not np.isnan(v)]
        self.rv_first = int(np.argmax(~np.isnan(self.rv))) if self.rv_ok else 0
        self.span = max(cfg.sma_long - 1 + cfg.slope_sessions, cfg.rv_sessions, cfg.sma_short - 1)
        # The first index after the warm-up, or None when the series is too short.
        self.first: int | None = (
            self.valid[WARM_UP_SESSIONS] if len(self.valid) > WARM_UP_SESSIONS else None
        )

    def vix_on(self, day: date) -> tuple[date, float] | None:
        """The last VIX value on or before ``day``."""
        k = bisect_right(self.vix_dates, day)
        return None if k == 0 else (self.vix_dates[k - 1], self.vix_closes[k - 1])

    def vix_window(self, day: date) -> list[float]:
        """The VIX values of the percentile window of ``day``."""
        k = bisect_right(self.vix_dates, day)
        return self.vix_closes[max(0, k - self.cfg.vol_percentile_window) : k]

    def _gap_notice(self, i: int, p: int) -> tuple[Notice, ...]:
        lo = p - self.span
        if lo < 0:
            return ()
        left = bisect_right(self.gaps, self.valid[lo])
        right = bisect_right(self.gaps, i)
        days = tuple(self.series.sessions[g] for g in self.gaps[left:right] if g < i)
        if not days:
            return ()
        text = f"{len(days)} session(s) have no clean {self.benchmark} bar. The measures skip them."
        return (
            Notice(code=NoticeCode.INPUT_MISSING, text=text, symbols=(self.benchmark,), dates=days),
        )

    def raw(self, i: int) -> RawSession:
        day = self.series.sessions[i]
        day_notices = _notices_on(self.series.notices, day, self.benchmark)
        close = float(self.closes[i])
        if np.isnan(close):
            if not any(n.code in _STALE_CODES for n in day_notices):
                missing = Notice(
                    code=NoticeCode.STALE_DATA,
                    text=f"{self.benchmark} has no clean bar on {day}.",
                    symbols=(self.benchmark,),
                    dates=(day,),
                )
                day_notices = (missing, *day_notices)
            return RawSession(session=day, trend=None, vol=None, stale=True, notices=day_notices)
        p = self.pos[i]
        gap = self._gap_notice(i, p)
        prev = p - self.cfg.slope_sessions
        s_short = float(self.sma_short[p])
        s_long = float(self.sma_long[p])
        s_prev = float(self.sma_long[prev]) if prev >= 0 else math.nan
        k = p - self.rv_first + 1 if self.rv_ok and p >= self.rv_first else 0
        if math.isnan(s_short) or math.isnan(s_long) or math.isnan(s_prev) or k <= 0:
            short = Notice(
                code=NoticeCode.SHORT_HISTORY,
                text="The measures of this session are not computable from the available closes.",
            )
            return RawSession(
                session=day, trend=None, vol=None, stale=True, notices=(short, *gap, *day_notices)
            )
        trend = trend_rule(close, s_short, s_long, s_prev)
        vix_today = self.vix_on(day) if self.cfg.use_vix else None
        vix_series: list[float] | None = None
        if vix_today is not None and vix_today[0] == day:
            vix_series = self.vix_closes[: bisect_right(self.vix_dates, day)]
        vol = classify_vol(self.rv_ok[:k], vix_series, config=self.cfg)
        inputs: dict[str, float | None] = {
            "close": close,
            "sma50": s_short,
            "sma200": s_long,
            "slope200": s_long - s_prev,
            "rv20": self.rv_ok[k - 1],
            "rv_pct": vol.rv_pct,
            "vix": vix_series[-1] if vix_series else None,
            "vix_pct": vol.vix_pct,
        }
        return RawSession(
            session=day,
            trend=trend.state,
            vol=vol.state,
            reasons=(*trend.reasons, *vol.reasons),
            notices=(*vol.notices, *gap, *day_notices),
            inputs=inputs,
        )


def _regime_rows(
    regime: Regime | None, change: RegimeChange | None
) -> tuple[dict[str, str], dict[str, list[dict[str, object]]]]:
    sections = {"regime": "not_available"}
    results: dict[str, list[dict[str, object]]] = {}
    if regime is not None:
        sections = {"regime": "stale" if regime.stale else "ok"}
        results["regime"] = [
            {
                "trend_state": regime.trend.value,
                "trend_pending": regime.trend_pending.value if regime.trend_pending else None,
                "trend_pending_count": regime.trend_pending_count,
                "vol_state": regime.vol.value,
                "vol_pending": regime.vol_pending.value if regime.vol_pending else None,
                "vol_pending_count": regime.vol_pending_count,
                "regime_start": regime.start,
                "stale": regime.stale,
                "inputs": dict(regime.inputs),
                "reasons": _reasons_json(regime.reasons),
            }
        ]
    if change is not None:
        results["regime_change"] = [
            {
                "old_regime": _label(change.old),
                "new_regime": _label(change.new),
                "reasons": _reasons_json(change.reasons),
            }
        ]
    return sections, results


class _BreadthBatch:
    """The breadth inputs of all dates to analyze, with few reads (SC-008).

    For each index: ONE reader block gets the members of each date. A membership RUN is a
    maximal sequence of dates to analyze where a ticker is a member and each date follows the
    one before it in the calendar. A ticker that leaves and comes back, or a gap in the dates,
    starts a new run. Each run is read with its end on the last date of the run. The runs that
    end on the same date share ONE ``load_closes`` call. The spec 001 API resolves a ticker on the
    end of the read, so the ticker has the company that was the member during the run. Each date
    slices its window from the series of the run that holds it.

    Known limit (decisions.md Q27): a ticker that changes company on the SAME session where it
    stays a member (A leaves and B joins with the same ticker) is not seen. The grouped read
    cannot tell it without the spec 001 security IDs.
    """

    def __init__(
        self,
        deps: AnalysisDeps,
        sessions: Sequence[date],
        todo: Sequence[int],
        as_of: datetime,
    ) -> None:
        self.sessions = sessions
        self.end = len(sessions) - 1
        self.low = max(0, todo[0] + 1 - BREADTH_READ_SESSIONS)
        self.members: dict[str, dict[int, tuple[tuple[str, ...], tuple[Notice, ...]]]] = {}
        # index -> date position -> ticker -> the end of its run
        self.run_end: dict[str, dict[int, dict[str, int]]] = {}
        # index -> end of the runs -> ticker -> closes from ``low`` to that end
        self.closes: dict[str, dict[int, dict[str, NDArray[np.float64]]]] = {}
        self.group_notices: dict[str, dict[int, tuple[Notice, ...]]] = {}
        self.as_of = as_of
        for index in deps.config.breadth_indexes:
            with deps.reader_factory() as reader:
                found = {i: reader.get_index_members(index, sessions[i]) for i in todo}
            self.members[index] = {
                i: (tuple(r.symbols), tuple(Notice.from_marketdata(n) for n in r.notices))
                for i, r in found.items()
            }
            runs: list[tuple[str, list[int]]] = []
            open_runs: dict[str, list[int]] = {}
            previous: int | None = None
            for i in todo:  # ascending
                follows = previous is not None and previous == i - 1
                now: dict[str, list[int]] = {}
                for symbol in {x.upper() for x in self.members[index][i][0]}:
                    run = open_runs.get(symbol) if follows else None
                    if run is None:
                        run = []
                        runs.append((symbol, run))
                    run.append(i)
                    now[symbol] = run
                open_runs, previous = now, i
            groups: dict[int, list[str]] = {}
            self.run_end[index] = {i: {} for i in todo}
            for symbol, run in runs:
                groups.setdefault(run[-1], []).append(symbol)
                for i in run:
                    self.run_end[index][i][symbol] = run[-1]
            self.closes[index] = {}
            self.group_notices[index] = {}
            for last, tickers in sorted(groups.items()):
                series = load_closes(
                    sorted(tickers),
                    sessions[self.low : last + 1],
                    factory=deps.reader_factory,
                    as_of=as_of,
                )
                self.as_of = series.as_of
                # A notice with no dates names the last session of the read: it counts only for
                # a read that ends on the last session of all reads.
                self.group_notices[index][last] = tuple(
                    n
                    for n in series.notices
                    if n.dates or last == self.end or n.code not in _STALE_CODES
                )
                self.closes[index][last] = series.closes

    def inputs(self, index: str, i: int) -> BreadthInputs:
        symbols, member_notices = self.members[index][i]
        start = max(self.low, i + 1 - BREADTH_READ_SESSIONS)
        lo, hi = start - self.low, i + 1 - self.low
        ends = self.run_end[index][i]
        notices: list[Notice] = []
        for last in sorted(set(ends.values())):
            notices += [n for n in self.group_notices[index][last] if n not in notices]
        return build_breadth_inputs(
            index,
            self.sessions[i],
            symbols,
            self.sessions[start : i + 1],
            {s.upper(): self.closes[index][ends[s.upper()]][s.upper()][lo:hi] for s in symbols},
            notices=notices,
            member_notices=member_notices,
            as_of=self.as_of,
            last_read_session=self.sessions[self.end],
        )


def _breadth_rows(result: BreadthResult) -> dict[str, object]:
    row = asdict(result)
    row["notices"] = [n.to_json() for n in result.notices]
    return row


def _breadth_section(results: Sequence[BreadthResult]) -> str | None:
    if not results:
        return None
    if any(r.members == 0 for r in results):
        return "not_available"
    return "incomplete" if any(r.incomplete for r in results) else "ok"


def run_analysis(
    deps: AnalysisDeps,
    data_date: date | None = None,
    *,
    trigger: RunTrigger = RunTrigger.MANUAL,
    cancel: CancelToken | None = None,
) -> AnalysisOutcome:
    """Run the daily analysis for ``data_date`` (default: the last closed session of the reader
    at the clock time). See the module docstring for the rules."""
    run_id = str(ULID.from_datetime(deps.clock.now()))
    with deps.open_store() as store:
        repo.start_run(
            store,
            run_id=run_id,
            kind=RunKind.ANALYSIS,
            trigger=trigger,
            config_version=deps.config_version,
            data_date=data_date,
        )
    try:
        outcome = _analyze(deps, run_id, data_date, cancel)
    except BaseException:
        with deps.open_store() as store:
            repo.end_run(store, run_id, result=RunResult.FAILED, counts={}, data_date=data_date)
        raise
    with deps.open_store() as store:
        repo.end_run(
            store,
            run_id,
            result=outcome.result,
            counts={
                "written": len(outcome.written),
                "skipped": len(outcome.skipped),
                "notices": len(outcome.regime.notices) if outcome.regime else len(outcome.notices),
            },
            data_date=outcome.data_date,
        )
    return outcome


def _short_history(run_id: str, day: date, have: int) -> AnalysisOutcome:
    """The data date is inside the warm-up: partial, no regime, no snapshot."""
    notice = Notice(
        code=NoticeCode.SHORT_HISTORY,
        text=f"Only {have} closes exist up to {day}. The warm-up needs {WARM_UP_SESSIONS + 1}.",
        dates=(day,),
    )
    return AnalysisOutcome(
        run_id, RunResult.PARTIAL, day, (), (), None, None, None, notices=(notice,)
    )


def _analyze(
    deps: AnalysisDeps, run_id: str, asked: date | None, cancel: CancelToken | None
) -> AnalysisOutcome:
    as_of: datetime = deps.clock.now()
    with deps.reader_factory() as reader:
        day = asked if asked is not None else reader.last_closed_session(as_of)
        all_sessions = [s.day for s in reader.sessions(SERIES_FLOOR, day)]
    if day not in all_sessions:
        return AnalysisOutcome(run_id, RunResult.MARKET_CLOSED, day, (), (), None, None, None)

    with deps.open_store() as store:
        stored = repo.snapshot_dates(store, deps.config_version)
        lines = {
            index: repo.stored_ad_lines(store, deps.config_version, index)
            for index in deps.config.breadth_indexes
        }
        vix_rows = repo.vix_values(store, _VIX_CODE) if deps.config.regime.use_vix else []
    nets: dict[str, dict[date, int]] = {
        index: {d: net for d, (net, _) in rows.items()} for index, rows in lines.items()
    }
    # A run for a past date goes on up to the latest stored date: the later lines may be stale.
    latest_stored = max(stored, default=day) if deps.config.breadth_indexes else day
    if latest_stored > day:
        with deps.reader_factory() as reader:
            all_sessions = [s.day for s in reader.sessions(SERIES_FLOOR, latest_stored)]
    vix = [
        (r["session_date"], float(r["close"]))
        for r in vix_rows
        if r["session_date"] <= max(day, latest_stored)
    ]

    # One read of the benchmark bars. The series starts at the first stored bar.
    full = load_closes(
        [deps.config.benchmark], all_sessions, factory=deps.reader_factory, as_of=as_of
    )
    raw_closes = full.closes[deps.config.benchmark.upper()]
    present = np.flatnonzero(~np.isnan(raw_closes))
    if present.size == 0:
        return _short_history(run_id, day, 0)
    start_at = int(present[0])
    series = replace(
        full,
        sessions=full.sessions[start_at:],
        closes={k: v[start_at:] for k, v in full.closes.items()},
    )
    sessions = series.sessions
    window = _Window(deps, series, vix)
    position = {d: i for i, d in enumerate(sessions)}
    stop = len(sessions) - 1  # the last date of the run: the data date or the latest stored date
    end = position.get(day, -1)  # the data date
    first = window.first
    if first is None or end < first:
        return _short_history(run_id, day, len(window.valid))

    raw = [window.raw(i) for i in range(first, stop + 1)]
    holes = [i for i in range(first, end + 1) if sessions[i] not in stored]
    # The A-D line of a date is the sum of the nets before it. Walk the stored dates in order.
    # A date whose stored line does not fit the running sum is stale, for example when an
    # earlier date got a new revision. A hole changes the line of every later date. From the
    # first stale date or hole, each later date is analyzed again; the fingerprint skips the
    # dates that do not change.
    after = holes[0] if holes else end
    for stored_lines in lines.values():
        running = 0
        for d in sorted(stored_lines):
            net, line = stored_lines[d]
            at = position.get(d)
            if at is not None and at > end:
                break
            if at is not None and at >= first and (line is None or line - net != running):
                after = min(after, at)
                break
            running += net
    if not deps.config.breadth_indexes:
        after = end
    hole_set = set(holes)
    # Dates after the data date are only stored dates: they get a new revision when their line
    # is stale now. No new snapshot is made for them.
    todo = [
        i
        for i in range(first, stop + 1)
        if i == end
        or (i < end and (i in hole_set or i >= after))
        or (i > end and bool(deps.config.breadth_indexes) and sessions[i] in stored)
    ]
    batch = _BreadthBatch(deps, sessions, todo, as_of) if deps.config.breadth_indexes else None
    written: list[SnapshotKey] = []
    skipped: list[date] = []
    final_regime: Regime | None = None
    final_change: RegimeChange | None = None
    final_breadth: str | None = None
    confirm = deps.config.regime.confirm_sessions
    for i in todo:
        if cancel is not None:
            cancel.check()
        session = sessions[i]
        result = replay(raw[: i - first + 1], confirm_sessions=confirm)
        regime = result.regime
        change = next((c for c in result.changes if c.data_date == session), None)
        if i == end:
            final_regime, final_change = regime, change
        notices = _notices_on(series.notices, session, deps.config.benchmark.upper())
        if regime is not None:
            notices = (*regime.notices, *(n for n in notices if n not in regime.notices))
        vix_window = window.vix_window(session) if deps.config.regime.use_vix else None
        breadth_inputs = (
            [batch.inputs(index, i) for index in deps.config.breadth_indexes]
            if batch is not None
            else []
        )
        prev_lines = [
            sum(v for d, v in nets[inputs.index_code].items() if d < session)
            for inputs in breadth_inputs
        ]
        fingerprint = _fingerprint(
            closes=window.raw_closes[: i + 1],
            notices=notices,
            vix_window=vix_window,
            breadth=breadth_inputs,
            prev_ad_lines=prev_lines,
        )
        with deps.open_store() as store:
            breadth_results = [
                breadth_measures(
                    inputs,
                    config=deps.config.breadth,
                    prev_ad_line=prev,
                )
                for inputs, prev in zip(breadth_inputs, prev_lines, strict=True)
            ]
            section = _breadth_section(breadth_results)
            if i == end:
                final_breadth = section
            current = repo.latest_snapshot(store, session, deps.config_version)
            if current is not None and current["input_fingerprint"] == fingerprint:
                skipped.append(session)
                continue
            key = SnapshotKey(
                session,
                deps.config_version,
                repo.next_revision(store, session, deps.config_version),
            )
            sections, rows = _regime_rows(regime, change)
            if section is not None:
                sections["breadth"] = section
                rows["breadth"] = [_breadth_rows(r) for r in breadth_results]
            repo.write_snapshot(
                store,
                key,
                input_fingerprint=fingerprint,
                run_id=run_id,
                source_as_of=series.as_of,
                macro_point_in_time=True,
                sections=sections,
                notices=[n.to_json() for n in notices],
                results=rows,
            )
            written.append(key)
            for result_row in breadth_results:
                nets[result_row.index_code][session] = result_row.net_advances

    with deps.open_store() as store:
        latest_snap = repo.latest_snapshot(store, day, deps.config_version)
    if not written:
        outcome_result = RunResult.NO_CHANGE
    elif final_regime is None or final_regime.stale or final_breadth not in (None, "ok"):
        outcome_result = RunResult.PARTIAL
    else:
        outcome_result = RunResult.OK
    return AnalysisOutcome(
        run_id=run_id,
        result=outcome_result,
        data_date=day,
        written=tuple(written),
        skipped=tuple(skipped),
        regime=final_regime,
        change=final_change,
        revision=int(latest_snap["revision"]) if latest_snap else None,
    )
