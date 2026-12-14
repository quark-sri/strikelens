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


def fetch_daily(
    primary: DailyBarSource,
    fallback: DailyBarSource | None,
    tickers: Sequence[str],
    sessions: Sequence[date],
) -> FetchResult:
    """Fetch the bars of ``tickers`` for ``sessions``.

    When the primary fails, or has no bar for a session, ask the fallback. Each bar keeps the
    name of the source that gave it. When both sources fail, raise ``SourceUnavailable``.
    No bar is ever made up.
    """
    result = FetchResult()
    if not tickers or not sessions:
        return result
    start, end = min(sessions), max(sessions)
    wanted = set(sessions)

    def in_range(bar: RawBar) -> bool:
        # A bar on a closed day inside the range is kept, so the closed-day check sees it.
        return bar.session_date is not None and start <= bar.session_date <= end

    got: list[RawBar] = []
    failed: list[str] = []
    # One request for all tickers. When it fails, ask for each ticker alone, so that one bad
    # ticker does not send the whole batch to the fallback.
    groups = [list(tickers)]
    while groups:
        group = groups.pop(0)
        try:
            got.extend(b for b in primary.daily_bars(group, start, end) if in_range(b))
            result.findings.extend(primary.take_findings())
        except SourceUnavailable:
            if len(group) > 1:
                groups.extend([t] for t in group)
            else:
                failed.extend(group)
    if failed and fallback is None:
        raise SourceUnavailable(primary.name, f"no data for {', '.join(failed)}")
    have = {(b.ticker, b.session_date) for b in got}
    missing_tickers = [t for t in tickers if any((t.upper(), d) not in have for d in sessions)]
    result.bars.extend(got)
    if not missing_tickers or fallback is None:
        return result
    have = {(b.ticker, b.session_date) for b in got}
    extra = [
        b
        for b in fallback.daily_bars(missing_tickers, start, end)
        if b.session_date in wanted and (b.ticker, b.session_date) not in have
    ]
    result.findings.extend(fallback.take_findings())
    result.bars.extend(extra)
    result.fallback_used += len(extra)
    return result
