"""Real time ports of spec 002: a thread step runner and a sleeper (decisions Q18, Q19).

A step runs in a daemon worker thread. At the time-out the runner sets the cancel token and
does not wait for the worker. The store-open helpers check the token, so a late worker opens
no connection.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

from strikelens.core.logging import get_logger
from strikelens.marketintel.ports import CancelToken, StepResult

__all__ = ["RealSleeper", "ThreadStepRunner"]

log = get_logger(__name__)


class RealSleeper:
    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


class _Worker[T]:
    """One step in one daemon thread. ``done`` is set when the step ends."""

    def __init__(self, name: str, step: Callable[[CancelToken], T]) -> None:
        self.name = name
        self.token = CancelToken()
        self.done = threading.Event()
        self._lock = threading.Lock()
        self._timed_out = False
        self.value: T | None = None
        self.error: str | None = None
        self._step = step
        self._thread = threading.Thread(target=self._work, name=f"step-{name}", daemon=True)

    def start(self) -> None:
        log.info("step_start", step=self.name)
        self._thread.start()

    def _work(self) -> None:
        try:
            self.value = self._step(self.token)
        except BaseException as exc:
            self.error = f"{type(exc).__name__}: {exc}"
        finally:
            with self._lock:
                self.done.set()
                late = self._timed_out
            outcome = "failed" if self.error is not None else "ok"
            if late:
                # The runner already logged step_end with outcome timed_out.
                log.warning("step_late_end", step=self.name, outcome=outcome, error=self.error)
            elif self.error is not None:
                log.warning("step_end", step=self.name, outcome="failed", error=self.error)
            else:
                log.info("step_end", step=self.name, outcome="ok")

    def expire(self) -> bool:
        """Cancel the step after its time-out. Return False when the step already ended."""
        with self._lock:
            if self.done.is_set():
                return False
            self._timed_out = True
        self.token.cancel()
        return True


class ThreadStepRunner:
    """Fits ``StepRunner``."""

    def run[T](
        self,
        name: str,
        step: Callable[[CancelToken], T],
        *,
        timeout_seconds: float,
    ) -> StepResult[T]:
        worker = _Worker(name, step)
        worker.start()
        if not worker.done.wait(timeout_seconds) and worker.expire():
            log.warning("step_end", step=name, outcome="timed_out", timeout=timeout_seconds)
            return StepResult(name=name, outcome="timed_out")
        if worker.error is not None:
            return StepResult(name=name, outcome="failed", error=worker.error)
        return StepResult(name=name, outcome="ok", value=worker.value)

    def start_background[T](
        self,
        name: str,
        step: Callable[[CancelToken], T],
        *,
        timeout_seconds: float,
    ) -> None:
        worker = _Worker(name, step)
        worker.start()

        def watch() -> None:
            if not worker.done.wait(timeout_seconds) and worker.expire():
                log.warning("step_end", step=name, outcome="timed_out", timeout=timeout_seconds)

        threading.Thread(target=watch, name=f"watchdog-{name}", daemon=True).start()
