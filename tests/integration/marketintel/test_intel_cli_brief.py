"""``intel brief show`` on the CLI frame (tasks T044). These are support tests."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from strikelens.config.marketintel import config_version, load_config
from strikelens.marketintel.store.db import IntelStore
from tests.marketintel.builders import IntelStoreBuilder, spec001_store
from tests.marketintel.conftest import IntelCli

pytestmark = [pytest.mark.integration, pytest.mark.tc("support")]

DAY = date(2026, 3, 10)


def _store(cli: IntelCli, versions: int) -> None:
    cli.clock.set(datetime(2026, 3, 10, 14, 0, tzinfo=UTC))
    spec001_store(cli.tmp, cli.clock, {})
    version = config_version(load_config(cli.intel_path))
    with IntelStore.open(cli.tmp / "marketintel.duckdb", writer=True, clock=cli.clock) as store:
        builder = IntelStoreBuilder(store, cli.clock)
        for number in range(1, versions + 1):
            builder.brief(
                DAY,
                number,
                data_date=date(2026, 3, 9),
                config_version=version,
                content=f"Brief v{number}\n\nNot investment advice.",
            )


def test_show_prints_the_chosen_version(intel_cli: IntelCli) -> None:
    _store(intel_cli, 2)
    result = intel_cli.run("intel brief show --version 1")
    assert result.exit_code == 0, result.output
    assert result.output.rstrip("\n") == "Brief v1\n\nNot investment advice."
    latest = intel_cli.run("intel brief show --day 2026-03-10")
    assert latest.output.startswith("Brief v2")


def test_show_a_missing_version_exits_with_1(intel_cli: IntelCli) -> None:
    _store(intel_cli, 1)
    result = intel_cli.run("intel brief show --version 2")
    assert result.exit_code == 1, result.output
    assert "version 2" in result.output


def test_show_with_no_brief_exits_with_1(intel_cli: IntelCli) -> None:
    intel_cli.clock.set(datetime(2026, 3, 10, 14, 0, tzinfo=UTC))
    result = intel_cli.run("intel brief show")
    assert result.exit_code == 1, result.output
    assert "no stored brief" in result.output
