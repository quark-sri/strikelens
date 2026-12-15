"""Support tests for ``strikelens data backfill`` (tasks T046) with fake sources."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from strikelens.cli import context as cli_context
from strikelens.cli.main import app
from strikelens.cli.wiring import Sources
from strikelens.marketdata.store.db import Store
from tests.fakes import FakeCalendar, FakeClock, FakeDailyBarSource
from tests.ingest_support import bars_for

CAL = FakeCalendar.regular(date(2026, 3, 2), date(2026, 3, 13))


@pytest.fixture
def cli(
    tmp_path: Path, config_dict: dict[str, Any], clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> tuple[CliRunner, list[str], Path]:
    data = dict(config_dict)
    db = tmp_path / "md.duckdb"
    data["store"] = {"path": str(db)}
    cfg = tmp_path / "marketdata.yaml"
    cfg.write_text(yaml.safe_dump(data), encoding="utf-8")
    days = [s.day for s in CAL.sessions(date(2026, 3, 2), date(2026, 3, 10))]
    source = FakeDailyBarSource("fake", bars_for("AAA", days), clock=clock, calendar=CAL)

    def hook(app_ctx: cli_context.AppContext) -> None:
        app_ctx.clock = clock
        app_ctx.calendar = CAL
        app_ctx.sources_factory = lambda _: Sources(source, None, None, None, None, None)

    monkeypatch.setattr(cli_context, "context_hook", hook)
    base = ["--config", str(cfg), "--log-dir", str(tmp_path / "logs"), "data", "backfill"]
    return CliRunner(), base, db


@pytest.mark.tc("support")
def test_backfill_prints_run_and_counts(cli: tuple[CliRunner, list[str], Path]) -> None:
    runner, base, _ = cli
    result = runner.invoke(app, [*base, "--symbols", "AAA", "--from", "2026-03-02"])
    assert result.exit_code == 0, result.output
    assert "Result   succeeded" in result.output
    assert "added         7" in result.output
    assert result.output.rstrip().endswith("Not investment advice.")
    again = runner.invoke(app, [*base, "--resume"])
    assert again.exit_code == 0 and "nothing to resume" in again.output


@pytest.mark.tc("support")
def test_backfill_exit_codes_for_lock_and_bad_date(
    cli: tuple[CliRunner, list[str], Path], clock: FakeClock
) -> None:
    runner, base, db = cli
    assert runner.invoke(app, [*base, "--from", "2026-13-01"]).exit_code == 64
    with Store.open(db, writer=True, clock=clock):
        result = runner.invoke(app, [*base, "--symbols", "AAA"])
    assert result.exit_code == 4
    assert "store locked" in result.output
