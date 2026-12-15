"""Point-in-time index membership rules (FR-001, FR-013 to FR-015). Pure functions, no store."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from itertools import groupby

from strikelens.marketdata.domain import MembershipChange, Notice, NoticeCode
from strikelens.marketdata.ports import TradingCalendar

INDEX_CODES = ("SP500", "NDX", "R1000")
# The member-count range of research R6. Configuration can widen it (Q22).
COUNT_LIMITS: dict[str, tuple[int, int]] = {"SP500": (500, 505), "NDX": (100, 103)}


class MembershipBuildError(Exception):
    """The change list is not consistent, or a member count is out of range (FR-013a, FR-013d).
    The build stops and stores nothing."""


@dataclass(frozen=True)
class Period:
    """A period of one ticker in an index: ``start`` inclusive, ``end`` exclusive (data-model 7)."""

    ticker: str
    start: date
    end: date | None


def next_session(calendar: TradingCalendar, day: date) -> date:
    """``day`` when it is a session, else the next session (FR-013e)."""
    sessions = calendar.sessions(day, day + timedelta(days=14))
    if not sessions:
        raise MembershipBuildError(f"no session in the 14 days from {day}")
    return sessions[0].day


def session_on_or_before(calendar: TradingCalendar, day: date) -> date:
    """``day`` when it is a session, else the last session before it (FR-014)."""
    sessions = calendar.sessions(day - timedelta(days=14), day)
    return sessions[-1].day if sessions else day


def _previous_session(calendar: TradingCalendar, day: date) -> date:
    return session_on_or_before(calendar, day - timedelta(days=1))


def _check_count(count: int, limits: tuple[int, int] | None, where: str, index_code: str) -> None:
    if limits is not None and not limits[0] <= count <= limits[1]:
        raise MembershipBuildError(
            f"{index_code} has {count} members {where}; the expected range is "
            f"{limits[0]} to {limits[1]}"
        )


def build_periods(
    index_code: str,
    current: Iterable[str],
    changes: Sequence[MembershipChange],
    calendar: TradingCalendar,
    *,
    history_from: date,
    limits: tuple[int, int] | None = None,
) -> list[Period]:
    """Build the periods backward from today's list and the dated changes (FR-013a).

    Before the session of a change, an added ticker was not a member and a removed ticker was.
    A change that does not agree with the members after it stops the build (FR-013d). The
    member count after each change and today must be inside ``limits``.
    """
    members = {t.upper() for t in current}
    _check_count(len(members), limits, "in the current list", index_code)
    ends: dict[str, date | None] = dict.fromkeys(members)
    periods: list[Period] = []
    dated = sorted(
        ((next_session(calendar, c.effective), c) for c in changes),
        key=lambda pair: pair[0],
        reverse=True,
    )
    for day, group in groupby(dated, key=lambda pair: pair[0]):
        for _, change in group:
            for ticker in (t.upper() for t in change.added):
                if ticker not in members:
                    raise MembershipBuildError(
                        f"change on {change.effective}: {ticker} was added, but it is not a "
                        "member after that date"
                    )
                members.remove(ticker)
                end = ends.pop(ticker)
                if end is None or end > day:
                    periods.append(Period(ticker, day, end))
            for ticker in (t.upper() for t in change.removed):
                if ticker in members:
                    raise MembershipBuildError(
                        f"change on {change.effective}: {ticker} was removed, but it is still "
                        "a member after that date"
                    )
                members.add(ticker)
                ends[ticker] = day
        before = _previous_session(calendar, day)
        _check_count(len(members), limits, f"on {before}", index_code)
    for ticker in members:
        end = ends[ticker]
        if end is None or end > history_from:
            periods.append(Period(ticker, history_from, end))
    return sorted(periods, key=lambda p: (p.ticker, p.start))


def members_on(periods: Iterable[Period], day: date) -> list[str]:
    """The tickers whose period contains ``day``."""
    return sorted({p.ticker for p in periods if p.start <= day and (p.end is None or day < p.end)})


@dataclass(frozen=True)
class SnapshotMerge:
    """The change that one snapshot makes to the open periods (FR-013b, FR-013f)."""

    close: tuple[str, ...] = ()
    open: tuple[str, ...] = ()
    unknown: tuple[str, ...] = field(default=())

    @property
    def changes_nothing(self) -> bool:
        return not self.close and not self.open


def merge_snapshot(
    open_tickers: Iterable[str], snapshot: Iterable[str], known: Callable[[str], bool]
) -> SnapshotMerge:
    """Close the periods of members that left, open periods for new members. A ticker that the
    system does not know is left out with a warning. The same snapshot again changes nothing."""
    now_open = {t.upper() for t in open_tickers}
    wanted = {t.upper() for t in snapshot}
    unknown = sorted(t for t in wanted if t not in now_open and not known(t))
    keep = wanted - set(unknown)
    return SnapshotMerge(
        close=tuple(sorted(now_open - keep)),
        open=tuple(sorted(keep - now_open)),
        unknown=tuple(unknown),
    )


def survivorship_notice(
    coverage: Mapping[str, date], indexes: Iterable[str], day: date
) -> Notice | None:
    """FR-015, Q31: one notice that names each used index whose full history starts after
    ``day``. An index with no coverage record has no full history."""
    missing = [i for i in indexes if i not in coverage or day < coverage[i]]
    if not missing:
        return None
    return Notice(
        NoticeCode.SURVIVORSHIP_BIAS,
        f"membership history is not complete on {day} for {', '.join(missing)}: "
        "results can have survivorship bias",
    )


def resolve_universe(
    members: Mapping[str, Sequence[str]],
    indexes: Sequence[str],
    etfs: Sequence[str],
    watchlist: Sequence[str],
) -> list[str]:
    """FR-001: the members of the configured indexes, then the ETFs, then the watchlist, with
    no duplicates. ETFs need no membership record (EC-11)."""
    out: dict[str, None] = {}
    for ticker in sorted({t.upper() for i in indexes for t in members.get(i, ())}):
        out.setdefault(ticker, None)
    for ticker in (*etfs, *watchlist):
        out.setdefault(ticker.upper(), None)
    return list(out)
