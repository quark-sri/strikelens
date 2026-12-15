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
- Catch-up (FR-050a). The dates to analyze are each session after the latest snapshot of the
  configuration version (or, when the version has no snapshot, each session after the warm-up)
  up to the data date, in date order. The data date itself is always analyzed again, so a
  re-run checks its fingerprint.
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
    Notice,
    NoticeCode,
    Reason,
    Regime,
    RegimeChange,
    RunKind,
    RunResult,
    RunTrigger,
)
from strikelens.marketintel.measures.regime import RawSession, classify_vol, replay, trend_rule
from strikelens.marketintel.measures.stats import rolling_realized_vol, rolling_sma
from strikelens.marketintel.ports import CancelToken, MarketReaderFactory
from strikelens.marketintel.series import CloseSeries, load_closes
from strikelens.marketintel.store import repositories as repo
from strikelens.marketintel.store.db import IntelStore
from strikelens.marketintel.store.repositories import SnapshotKey

__all__ = ["SERIES_FLOOR", "WARM_UP_SESSIONS", "AnalysisDeps", "AnalysisOutcome", "run_analysis"]

WARM_UP_SESSIONS = 252  # spec "Default limits", decisions Q3
SERIES_FLOOR = date.fromisoformat(CALENDAR_START)  # the series starts at the first bar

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
) -> str:
    """Hash the close values, the notice codes and dates and the VIX window (see the docstring)."""
    digest = hashlib.sha256()
    digest.update(np.round(closes, 6).tobytes())
    notice_part = sorted((n.code.value, sorted(d.isoformat() for d in n.dates)) for n in notices)
    digest.update(json.dumps(notice_part).encode())
    vix_part = None if vix_window is None else [repr(round(v, 6)) for v in vix_window]
    digest.update(json.dumps(vix_part).encode())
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
        latest_row = store.one(
            "SELECT max(data_date) FROM snapshot WHERE config_version = ?", [deps.config_version]
        )
        vix_rows = repo.vix_values(store, _VIX_CODE) if deps.config.regime.use_vix else []
    latest: date | None = latest_row[0] if latest_row else None
    vix = [(r["session_date"], float(r["close"])) for r in vix_rows if r["session_date"] <= day]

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
    end = len(sessions) - 1
    first = window.first
    if first is None or end < first:
        return _short_history(run_id, day, len(window.valid))

    raw = [window.raw(i) for i in range(first, end + 1)]
    todo = [i for i in range(first, end + 1) if i == end or latest is None or sessions[i] > latest]
    written: list[SnapshotKey] = []
    skipped: list[date] = []
    final_regime: Regime | None = None
    final_change: RegimeChange | None = None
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
        fingerprint = _fingerprint(
            closes=window.raw_closes[: i + 1], notices=notices, vix_window=vix_window
        )
        with deps.open_store() as store:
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

    with deps.open_store() as store:
        latest_snap = repo.latest_snapshot(store, day, deps.config_version)
    if not written:
        outcome_result = RunResult.NO_CHANGE
    elif final_regime is None or final_regime.stale:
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
