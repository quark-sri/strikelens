"""Primary-to-fallback flow for daily bars (FR-021b)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

from strikelens.marketdata.domain import RawBar, SourceFinding, SourceUnavailable
from strikelens.marketdata.ports import DailyBarSource


@dataclass
class FetchResult:
    bars: list[RawBar] = field(default_factory=list)
    fallback_used: int = 0
    findings: list[SourceFinding] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)  # tickers that both sources failed


def fetch_daily(
    primary: DailyBarSource,
    fallback: DailyBarSource | None,
    tickers: Sequence[str],
    sessions: Sequence[date],
) -> FetchResult:
    """Fetch the bars of ``tickers`` for ``sessions``.

    When the primary fails, or has no bar for a session, ask the fallback. Each bar keeps the
    name of the source that gave it. A ticker that both sources fail is in ``failed``. When
    each ticker failed, raise ``SourceUnavailable``. No bar is ever made up.
    """
    result = FetchResult()
    if not tickers or not sessions:
        return result
    start, end = min(sessions), max(sessions)
    wanted = set(sessions)

    def in_range(bar: RawBar) -> bool:
        # A bar on a closed day inside the range is kept, so the closed-day check sees it.
        return bar.session_date is not None and start <= bar.session_date <= end

    got, failed = _ask(primary, tickers, start, end, result)
    got = [b for b in got if in_range(b)]
    have = {(b.ticker, b.session_date) for b in got}
    missing = [t for t in tickers if any((t.upper(), d) not in have for d in sessions)]
    result.bars.extend(got)
    if fallback is not None and missing:
        extra, failed = _ask(fallback, missing, start, end, result)
        extra = [
            b for b in extra if b.session_date in wanted and (b.ticker, b.session_date) not in have
        ]
        result.bars.extend(extra)
        result.fallback_used += len(extra)
    else:
        failed = [t for t in failed if t in missing]
    result.failed = failed
    if failed and len(failed) == len(tickers):
        source = fallback.name if fallback is not None else primary.name
        raise SourceUnavailable(source, f"no source answered for {', '.join(failed)}")
    return result


def _ask(
    source: DailyBarSource, tickers: Sequence[str], start: date, end: date, result: FetchResult
) -> tuple[list[RawBar], list[str]]:
    """One request for all tickers. When it fails, ask for each ticker alone, so that one bad
    ticker does not fail the others. Return the bars and the tickers that failed."""
    got: list[RawBar] = []
    failed: list[str] = []
    groups = [list(tickers)]
    while groups:
        group = groups.pop(0)
        try:
            got.extend(source.daily_bars(group, start, end))
            result.findings.extend(source.take_findings())
        except SourceUnavailable:
            if len(group) > 1:
                groups.extend([t] for t in group)
            else:
                failed.extend(group)
    return got, failed
