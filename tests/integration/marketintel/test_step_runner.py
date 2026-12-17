"""The real step runner stops a hanging step (tasks T013; features/schedule.feature)."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from strikelens.marketintel.ports import CancelToken, StepCancelled
from strikelens.marketintel.runtime import ThreadStepRunner
from strikelens.marketintel.store.db import IntelStore
from tests.fakes import FakeClock

TIME_OUT = 0.1  # seconds: the scale of the scenario


@pytest.mark.tc("TC-170")
@pytest.mark.integration
def test_real_step_runner_stops_a_hanging_step_after_its_time_out(
    tmp_path: Path, clock: FakeClock
) -> None:
    path = tmp_path / "intel.duckdb"
    release = threading.Event()
    tokens: list[CancelToken] = []
    errors: list[BaseException] = []
    stores: list[IntelStore] = []
    threads: list[threading.Thread] = []

    def step(token: CancelToken) -> None:
        tokens.append(token)
        threads.append(threading.current_thread())
        release.wait(10)  # the step hangs until the test sets the event
        try:
            # The store open checks the token first, as in production.
            stores.append(IntelStore.open(path, writer=True, clock=clock, cancel=token))
        except StepCancelled as exc:
            errors.append(exc)

    began = time.monotonic()
    result = ThreadStepRunner().run("hang", step, timeout_seconds=TIME_OUT)
    elapsed = time.monotonic() - began

    # The runner gives timed_out within 1 second, and the token is set.
    assert result.outcome == "timed_out"
    assert elapsed < 1
    assert tokens[0].cancelled

    # The step gets StepCancelled when it tries to open the store, and the worker ends.
    release.set()
    threads[0].join(2)
    assert not threads[0].is_alive()
    assert len(errors) == 1
    assert isinstance(errors[0], StepCancelled)
    assert stores == []

    # The intel file is free: a writer opens it at once.
    with IntelStore.open(path, writer=True, clock=clock) as store:
        assert store.writer
