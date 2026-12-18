"""Steps for the api scenario of specs/002 features/schedule.feature (TC-139)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, then, when
from typer.testing import Result

from strikelens.marketintel.domain import RunKind, RunResult, RunTrigger
from strikelens.marketintel.store.db import IntelStore
from tests.marketintel.builders import IntelStoreBuilder, spec001_store
from tests.marketintel.conftest import IntelCli


class ScheduleWorld:
    """The state of the TC-139 scenario."""

    result: Result | None = None


@pytest.fixture
def schedule_world() -> ScheduleWorld:
    return ScheduleWorld()


@given(parsers.parse('the after-close job of "{day}" is recorded as done'))
def _after_close_done(intel_cli: IntelCli, day: str) -> None:
    done = date.fromisoformat(day)
    spec001_store(intel_cli.tmp, intel_cli.clock, {"SPY": [(date(2026, 3, 6), Decimal("100"))]})
    store = IntelStore.open(
        Path(intel_cli.tmp / "marketintel.duckdb"), writer=True, clock=intel_cli.clock
    )
    try:
        IntelStoreBuilder(store, intel_cli.clock).run(
            kind=RunKind.ANALYSIS,
            trigger=RunTrigger.SCHEDULE,
            data_date=done,
            result=RunResult.OK,
        )
    finally:
        store.close()


@when(
    parsers.parse('I run "{command}" at "{moment}" with the stop condition max_checks {count:d}'),
    target_fixture="ran",
)
def _run(
    intel_cli: IntelCli,
    schedule_world: ScheduleWorld,
    command: str,
    moment: str,
    count: int,
) -> bool:
    intel_cli.clock.set(datetime.fromisoformat(moment).astimezone(UTC))
    intel_cli.max_checks = count
    schedule_world.result = intel_cli.run(command)
    return True


@then(parsers.parse('it prints "{text}"'))
def _prints(schedule_world: ScheduleWorld, text: str) -> None:
    result = schedule_world.result
    assert result is not None
    assert result.exit_code == 0, result.output
    assert text in result.output
