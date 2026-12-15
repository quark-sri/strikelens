"""Steps for the api scenarios of specs/002 features/config.feature (TC-141, TC-142)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from pytest_bdd import given, parsers, then, when

from strikelens.cli import context as cli_context
from strikelens.config.marketintel import MarketIntelConfig, load_config
from tests.contract.steps.common_steps import CliWorld, run_cli, world  # noqa: F401
from tests.fakes import FakeClock

EXAMPLE = Path("config/marketintel.example.yaml")
INTEL_VAR = "STRIKELENS_INTEL_CONFIG"


class IntelWorld:
    """The state of the TC-142 scenario."""

    loaded: MarketIntelConfig | None = None


@pytest.fixture
def intel() -> IntelWorld:
    return IntelWorld()


@given(parsers.parse('a configuration file with "{field}" {value:d}'))
def _intel_file(world: CliWorld, field: str, value: int) -> None:  # noqa: F811
    data: dict[str, Any] = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    data["posture"][field] = value
    data["store"] = {"path": str(world.tmp / "marketintel.duckdb")}
    path = world.tmp / "marketintel.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    world.intel_path = path  # type: ignore[attr-defined]

    def hook(app_ctx: cli_context.AppContext) -> None:
        app_ctx.env = {**app_ctx.env, INTEL_VAR: str(path)}

    world.hooks.append(hook)


@when(parsers.parse('I run "{command}"'), target_fixture="ran")
def _run_intel(
    world: CliWorld,  # noqa: F811
    command: str,
    monkeypatch: pytest.MonkeyPatch,
    clock: FakeClock,
) -> bool:
    run_cli(world, command, monkeypatch, clock)
    assert world.result is not None
    return True


@then(
    parsers.re(
        r'the exit code is (?P<code>\d+) and the output is "<intel config path>: '
        r'(?P<text>[^"]+)", with the path that the CLI fixture sets'
    )
)
def _exit_and_output(world: CliWorld, code: str, text: str) -> None:  # noqa: F811
    assert world.result is not None
    path = world.intel_path  # type: ignore[attr-defined]
    assert world.result.exit_code == int(code), world.result.output
    assert f"{path}: {text}" in world.result.output
    assert "Traceback" not in world.result.output


@when(parsers.parse('I load "{name}"'))
def _load_example(intel: IntelWorld, name: str) -> None:
    intel.loaded = load_config(Path(name))


# The spec table "Default limits", as (path, value) pairs.
TABLE: list[tuple[str, Any]] = [
    ("regime.sma_short", 50),
    ("regime.sma_long", 200),
    ("regime.slope_sessions", 20),
    ("regime.rv_sessions", 20),
    ("regime.vol_percentile_window", 756),
    ("regime.vol_low_pct", 25),
    ("regime.vol_high_pct", 75),
    ("regime.use_vix", True),
    ("regime.confirm_sessions", 3),
    ("breadth.coverage_min_pct", 95),
    ("breadth.high_low_window", 252),
    ("rotation.periods", {21: 0.40, 63: 0.20, 126: 0.20, 252: 0.20}),
    ("rotation.momentum_sessions", 10),
    ("rotation.rank_change_sessions", 5),
    ("cross_asset_periods", (21, 63)),
    ("posture.breadth_on_pct", 60),
    ("posture.breadth_off_pct", 40),
    ("posture.risk_on_total", 2),
    ("posture.risk_off_total", -2),
    ("posture.min_inputs", 3),
    ("sentiment.percentile_window", 252),
    ("sentiment.pc_ma", 10),
    ("sentiment.fear_pct", 90),
    ("sentiment.greed_pct", 10),
    ("sentiment.min_history", 126),
    ("macro.inversion_confirm_sessions", 5),
    ("brief.minutes_before_open", 90),
    ("brief.wait_minutes", 30),
    ("schedule.check_seconds", 60),
    ("schedule.timeout_minutes.sources_refresh", 10),
    ("schedule.timeout_minutes.marketdata_refresh", 30),
    ("schedule.timeout_minutes.analysis", 60),
]


def _dig(node: Any, dotted: str) -> Any:
    for key in dotted.split("."):
        node = getattr(node, key)
    return node


@then('each value equals the spec table "Default limits"')
def _equals_table(intel: IntelWorld) -> None:
    config = intel.loaded
    assert config is not None
    for dotted, expected in TABLE:
        assert _dig(config, dotted) == expected, dotted
    assert tuple(config.breadth.sma) == (20, 50, 200)
    # The code default equals the example file.
    assert config == MarketIntelConfig()
