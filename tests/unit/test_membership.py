"""Membership build rules (tasks T077; features/membership.feature)."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from strikelens.marketdata.domain import MembershipChange, MembershipData
from strikelens.marketdata.ingest.membership import load_change_list
from strikelens.marketdata.membership import (
    COUNT_LIMITS,
    MembershipBuildError,
    build_periods,
    members_on,
    merge_snapshot,
    session_on_or_before,
    survivorship_notice,
)
from strikelens.marketdata.store.db import Store
from strikelens.marketdata.store.repositories import Repository
from tests.fakes import FakeCalendar

D = date.fromisoformat
CAL = FakeCalendar.regular(D("2016-12-01"), D("2026-12-31"))
FROM = D("2016-12-15")


def change(
    day: str, added: tuple[str, ...] = (), removed: tuple[str, ...] = ()
) -> MembershipChange:
    return MembershipChange(D(day), added, removed)


def members(current: list[str], changes: list[MembershipChange], day: str) -> list[str]:
    periods = build_periods("SP500", current, changes, CAL, history_from=FROM)
    return members_on(periods, session_on_or_before(CAL, D(day)))


@pytest.mark.tc("TC-110")
@pytest.mark.parametrize(
    ("day", "abc", "xyz"),
    [
        ("2020-09-18", True, False),
        ("2020-09-21", False, True),
        ("2022-03-18", False, True),
        ("2022-03-21", True, True),
    ],
)
def test_change_list_periods_with_re_add(day: str, abc: bool, xyz: bool) -> None:
    changes = [change("2020-09-21", ("XYZ",), ("ABC",)), change("2022-03-21", ("ABC",))]
    got = members(["XYZ", "ABC"], changes, day)
    assert ("ABC" in got, "XYZ" in got) == (abc, xyz)


@pytest.mark.tc("TC-180")
@pytest.mark.parametrize("day", ["2020-09-19", "2020-09-20"])
def test_members_on_a_non_session_date(day: str) -> None:
    changes = [change("2020-09-21", ("XYZ",), ("ABC",)), change("2022-03-21", ("ABC",))]
    assert (
        members(["XYZ", "ABC"], changes, day)
        == members(["XYZ", "ABC"], changes, "2020-09-18")
        == ["ABC"]
    )


def _count_case(index_code: str, count: int) -> None:
    low, high = COUNT_LIMITS[index_code]
    base = low + 2
    current = [f"T{i:03d}" for i in range(base)]
    if count >= base:
        c = change("2021-06-21", removed=tuple(f"X{i:03d}" for i in range(count - base)))
    else:
        c = change("2021-06-21", added=tuple(current[: base - count]))
    build_periods(index_code, current, [c], CAL, history_from=FROM, limits=(low, high))


@pytest.mark.tc("TC-111")
@pytest.mark.parametrize(("count", "ok"), [(499, False), (500, True), (505, True), (506, False)])
def test_sp500_member_count(count: int, ok: bool) -> None:
    if ok:
        _count_case("SP500", count)
        return
    with pytest.raises(MembershipBuildError) as err:
        _count_case("SP500", count)
    assert "2021-06-18" in str(err.value) and f"{count} members" in str(err.value)


@pytest.mark.tc("TC-112")
@pytest.mark.parametrize(("count", "ok"), [(99, False), (100, True), (103, True), (104, False)])
def test_ndx_member_count(count: int, ok: bool) -> None:
    if ok:
        _count_case("NDX", count)
        return
    with pytest.raises(MembershipBuildError) as err:
        _count_case("NDX", count)
    assert "2021-06-18" in str(err.value) and f"{count} members" in str(err.value)


@pytest.mark.tc("TC-178")
def test_inconsistent_change_list_stores_nothing(store: Store) -> None:
    repo = Repository(store)
    data = MembershipData(
        "SP500",
        "change_list",
        "fixture",
        "v1",
        datetime(2026, 3, 10, tzinfo=UTC),
        current=("AAA",),
        changes=(change("2021-06-21", ("QQQX",)),),
    )
    with pytest.raises(MembershipBuildError) as err:
        load_change_list(repo, data, CAL, history_from=FROM, limits=None)
    assert "2021-06-21" in str(err.value) and "QQQX" in str(err.value)
    assert store.query("SELECT count(*) FROM index_membership") == [(0,)]
    assert store.query("SELECT count(*) FROM security") == [(0,)]
    assert repo.coverage() == {}


@pytest.mark.tc("TC-188")
def test_weekend_change_applies_on_next_session() -> None:
    periods = build_periods(
        "SP500", ["XYZ"], [change("2020-09-19", ("XYZ",))], CAL, history_from=FROM
    )
    assert [(p.ticker, p.start, p.end) for p in periods] == [("XYZ", D("2020-09-21"), None)]


def _known(ticker: str) -> bool:
    return ticker != "ZZZQ"


@pytest.mark.tc("TC-179")
def test_same_snapshot_twice_changes_nothing() -> None:
    first = merge_snapshot([], ["AAA", "DDD"], _known)
    assert (first.open, first.close) == (("AAA", "DDD"), ())
    again = merge_snapshot(first.open, ["AAA", "DDD"], _known)
    assert again.changes_nothing


@pytest.mark.tc("TC-189")
def test_unknown_snapshot_ticker_is_left_out() -> None:
    merge = merge_snapshot([], ["AAA", "ZZZQ"], _known)
    assert merge.open == ("AAA",)
    assert merge.unknown == ("ZZZQ",)


COVERAGE = {"SP500": D("2016-12-15"), "R1000": D("2026-12-15")}


@pytest.mark.tc("TC-195")
@pytest.mark.parametrize(
    ("index", "day", "notice"),
    [
        ("SP500", "2016-12-14", True),
        ("SP500", "2016-12-15", False),
        ("R1000", "2026-12-14", True),
        ("R1000", "2026-12-15", False),
    ],
)
def test_survivorship_notice_at_full_history_start(index: str, day: str, notice: bool) -> None:
    found = survivorship_notice(COVERAGE, [index], D(day))
    assert (found is not None) is notice
    if found is not None:
        assert found.code == "SURVIVORSHIP_BIAS" and index in found.text


@pytest.mark.tc("TC-177")
@pytest.mark.parametrize(
    ("indexes", "day", "named"),
    [
        (["SP500", "R1000"], "2026-12-14", "R1000"),
        (["SP500", "R1000"], "2026-12-15", None),
        (["SP500"], "2026-12-14", None),
    ],
)
def test_universe_with_r1000_warns(indexes: list[str], day: str, named: str | None) -> None:
    found = survivorship_notice(COVERAGE, indexes, D(day))
    if named is None:
        assert found is None
    else:
        assert found is not None and named in found.text and "SP500" not in found.text
