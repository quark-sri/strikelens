"""Steps for the api scenarios of specs/002 features/boundaries.feature (TC-153)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, then, when
from typer.testing import Result

from strikelens.calendar.xnys import XnysCalendar
from strikelens.marketdata.store.db import Store
from strikelens.marketdata.store.repositories import Repository
from tests.marketintel.builders import spec001_store
from tests.marketintel.conftest import IntelCli

BAR_DAY = date(2018, 6, 1)
MEMBER_FROM = date(2017, 1, 3)


class CoverageWorld:
    """The state of the TC-153 scenario."""

    result: Result | None = None


@pytest.fixture
def coverage_world() -> CoverageWorld:
    return CoverageWorld()


@given(
    parsers.parse("members of {index} in {year:d} with {with_bars:d} of {members:d} that have bars")
)
def _members(intel_cli: IntelCli, index: str, year: int, with_bars: int, members: int) -> None:
    assert year == BAR_DAY.year
    symbols = [f"M{i:03d}" for i in range(members)]
    bars = {s: [(BAR_DAY, Decimal("10"))] for s in symbols[:with_bars]}
    spec001_store(intel_cli.tmp, intel_cli.clock, bars)
    calendar = XnysCalendar()
    retrieved = calendar.open_close_utc(BAR_DAY)[1]
    store = Store.open(intel_cli.tmp / "marketdata.duckdb", writer=True, clock=intel_cli.clock)
    try:
        repo = Repository(store)
        rows = []
        for symbol in symbols:
            sid = repo.ensure_security(
                symbol,
                security_type="stock",
                name=symbol,
                source="test",
                retrieved_at=retrieved,
                valid_from=MEMBER_FROM,
            )
            rows.append((sid, MEMBER_FROM, None))
        repo.replace_membership(index, rows, source="test", retrieved_at=retrieved)
    finally:
        store.close()


@when(parsers.parse('I run "{command}"'), target_fixture="ran")
def _run(intel_cli: IntelCli, coverage_world: CoverageWorld, command: str) -> bool:
    coverage_world.result = intel_cli.run(command)
    return True


@then(parsers.parse('the line of {year:d} shows "{text}"'))
def _line_of_year(coverage_world: CoverageWorld, year: int, text: str) -> None:
    result = coverage_world.result
    assert result is not None
    assert result.exit_code == 0, result.output
    lines = [line for line in result.output.splitlines() if str(year) in line]
    assert any(text in line for line in lines), result.output
