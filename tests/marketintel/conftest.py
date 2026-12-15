"""Fixtures of spec 002 tests (tasks T006). The default time is 2026-03-10T21:30:00Z."""

from __future__ import annotations

import copy
import shlex
import shutil
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner, Result

from strikelens.cli import context as cli_context
from strikelens.cli.main import app
from strikelens.marketdata.ports import TradingCalendar
from strikelens.marketintel.store.db import IntelStore, StoreBusyError
from tests.fakes import FakeCalendar, FakeClock
from tests.marketintel.fakes import (
    FakeMarketReader,
    FakeSleeper,
    FakeStepRunner,
    FakeStoreLockHolder,
)

INTEL_VAR = "STRIKELENS_INTEL_CONFIG"
INTEL_NOW = datetime(2026, 3, 10, 21, 30, tzinfo=UTC)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(INTEL_NOW)


@pytest.fixture
def fake_reader(clock: FakeClock) -> FakeMarketReader:
    """An empty fake spec 001 reader with weekday sessions from 2024-01-01 to 2026-12-31."""
    from datetime import date

    calendar = FakeCalendar.regular(date(2024, 1, 1), date(2026, 12, 31))
    return FakeMarketReader(calendar, clock)


@pytest.fixture
def fake_sleeper(clock: FakeClock) -> FakeSleeper:
    return FakeSleeper(clock)


@pytest.fixture
def fake_runner(clock: FakeClock, fake_sleeper: FakeSleeper) -> FakeStepRunner:
    """A step runner that shares its background queue with ``fake_sleeper``."""
    return FakeStepRunner(clock, timeline=fake_sleeper.timeline)


@pytest.fixture
def intel_store_path(tmp_path: Path) -> Path:
    return tmp_path / "marketintel.duckdb"


@pytest.fixture
def intel_store(intel_store_path: Path, clock: FakeClock) -> Iterator[IntelStore]:
    """A writer intel store with the shared clock. It is closed at the end of the test."""
    store = IntelStore.open(intel_store_path, writer=True, clock=clock)
    try:
        yield store
    finally:
        store.close()


@pytest.fixture
def lock_holder(clock: FakeClock) -> FakeStoreLockHolder:
    """Another process that holds the store in windows. Use ``holder.check`` as the busy hook."""
    return FakeStoreLockHolder(clock, error=StoreBusyError)


REPO_ROOT = Path(__file__).resolve().parents[2]
GUARDED_DIRS = ("data", "reports")


def _listing() -> dict[Path, tuple[int, int]]:
    """Each file under the guarded folders with its modification time and size."""
    found: dict[Path, tuple[int, int]] = {}
    for name in GUARDED_DIRS:
        folder = REPO_ROOT / name
        if folder.exists():
            for p in folder.rglob("*"):
                if p.is_file():
                    info = p.stat()
                    found[p] = (info.st_mtime_ns, info.st_size)
    return found


@dataclass
class IntelCli:
    """The CLI frame of spec 002 tests. Set ``calendar`` or ``max_checks`` before ``run``."""

    tmp: Path
    clock: FakeClock
    sleeper: FakeSleeper
    runner: FakeStepRunner
    intel_data: dict[str, Any]
    patch: pytest.MonkeyPatch
    calendar: TradingCalendar | None = None  # None: the real XNYS calendar
    max_checks: int | None = None

    @property
    def marketdata_path(self) -> Path:
        return self.tmp / "marketdata.yaml"

    @property
    def intel_path(self) -> Path:
        return self.tmp / "marketintel.yaml"

    @property
    def fed_calendar_path(self) -> Path:
        return self.tmp / "fed_calendar.yaml"

    def write_intel(self) -> None:
        self.intel_path.write_text(yaml.safe_dump(self.intel_data), encoding="utf-8")

    def run(self, args: str | list[str]) -> Result:
        """Run ``strikelens <args>`` with the injected ports. Returns the typer result."""
        argv = shlex.split(args) if isinstance(args, str) else list(args)
        if argv and argv[0] == "strikelens":
            argv = argv[1:]

        def hook(app_ctx: cli_context.AppContext) -> None:
            app_ctx.clock = self.clock
            app_ctx.env = {"USER": "owner1", INTEL_VAR: str(self.intel_path)}
            if self.calendar is not None:
                app_ctx.calendar = self.calendar
            app_ctx.sleeper = self.sleeper
            app_ctx.step_runner = self.runner
            app_ctx.max_checks = self.max_checks

        self.patch.setattr(cli_context, "context_hook", hook)
        return CliRunner().invoke(
            app,
            [
                "--config",
                str(self.marketdata_path),
                "--intel-config",
                str(self.intel_path),
                "--log-dir",
                str(self.tmp / "logs"),
                *argv,
            ],
        )


@pytest.fixture
def intel_cli(
    tmp_path: Path,
    config_dict: dict[str, Any],
    clock: FakeClock,
    fake_sleeper: FakeSleeper,
    fake_runner: FakeStepRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[IntelCli]:
    """Temporary config files, injected ports, and a guard for ``data/`` and ``reports/``."""
    before = _listing()
    market = copy.deepcopy(config_dict)
    market["store"] = {"path": str(tmp_path / "marketdata.duckdb")}
    (tmp_path / "marketdata.yaml").write_text(yaml.safe_dump(market), encoding="utf-8")
    intel: dict[str, Any] = yaml.safe_load(
        (REPO_ROOT / "config" / "marketintel.example.yaml").read_text(encoding="utf-8")
    )
    intel["store"] = {"path": str(tmp_path / "marketintel.duckdb")}
    intel.setdefault("brief", {})["output_dir"] = str(tmp_path / "briefs")
    shutil.copyfile(
        REPO_ROOT / "config" / "fed_calendar.example.yaml", tmp_path / "fed_calendar.yaml"
    )
    cli = IntelCli(tmp_path, clock, fake_sleeper, fake_runner, intel, monkeypatch)
    cli.write_intel()
    monkeypatch.setenv("STRIKELENS_CONFIG", str(cli.marketdata_path))
    monkeypatch.setenv(INTEL_VAR, str(cli.intel_path))
    yield cli
    after = _listing()
    changed = sorted(p for p in after.keys() | before.keys() if after.get(p) != before.get(p))
    assert not changed, f"the test changed files under data/ or reports/: {changed}"
