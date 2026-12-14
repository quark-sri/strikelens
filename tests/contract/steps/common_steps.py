"""Shared CLI steps for the api scenarios: write a configuration, run a command, check the exit."""

from __future__ import annotations

import copy
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
import yaml
from pytest_bdd import given, parsers, then, when
from typer.testing import CliRunner, Result

from strikelens.cli import context as cli_context
from strikelens.cli.main import app
from tests.fakes import FakeClock


@dataclass
class CliWorld:
    """The state of one api scenario."""

    tmp: Path
    config_data: dict[str, Any]
    hooks: list[Any] = field(default_factory=list)
    result: Result | None = None

    @property
    def config_path(self) -> Path:
        return self.tmp / "marketdata.yaml"

    @property
    def db_path(self) -> Path:
        return Path(self.config_data["store"]["path"])

    def write_config(self) -> None:
        self.config_path.write_text(yaml.safe_dump(self.config_data), encoding="utf-8")


@pytest.fixture
def world(tmp_path: Path, config_dict: dict[str, Any]) -> CliWorld:
    data = copy.deepcopy(config_dict)
    data["store"] = {"path": str(tmp_path / "marketdata.duckdb")}
    w = CliWorld(tmp=tmp_path, config_data=data)
    w.write_config()
    return w


def set_dotted(data: dict[str, Any], dotted: str, value: Any) -> None:
    node = data
    *parents, last = dotted.split(".")
    for key in parents:
        node = node[key]
    node[last] = value


@given(parsers.re(r'a configuration with "(?P<field>[\w.]+)" (?P<value>-?[\d.]+)$'))
def _config_value(world: CliWorld, field: str, value: str) -> None:
    number: float | int = float(value) if "." in value else int(value)
    set_dotted(world.config_data, field, number)
    world.write_config()


@given("no database file exists")
@then("no database file exists")
def _no_db(world: CliWorld) -> None:
    assert not world.db_path.exists()


def run_cli(
    world: CliWorld, command: str, monkeypatch: pytest.MonkeyPatch, clock: FakeClock
) -> None:
    """Run a CLI command in the test process with the frozen clock and the test hooks."""
    args = shlex.split(command)
    if args and args[0] == "strikelens":
        args = args[1:]

    def hook(app_ctx: cli_context.AppContext) -> None:
        app_ctx.clock = clock
        app_ctx.env = {"USER": "owner1"}
        for h in world.hooks:
            h(app_ctx)

    monkeypatch.setattr(cli_context, "context_hook", hook)
    world.result = CliRunner().invoke(
        app, ["--config", str(world.config_path), "--log-dir", str(world.tmp / "logs"), *args]
    )


@when(parsers.parse('I run "{command}"'))
def _run(world: CliWorld, command: str, monkeypatch: pytest.MonkeyPatch, clock: FakeClock) -> None:
    run_cli(world, command, monkeypatch, clock)


@then(parsers.parse("the exit code is {code:d}"))
def _exit_code(world: CliWorld, code: int) -> None:
    assert world.result is not None
    assert world.result.exit_code == code, world.result.output


@then(parsers.parse('the message names the file, "{field}" and "{text}"'))
def _message_names(world: CliWorld, field: str, text: str) -> None:
    assert world.result is not None
    out = world.result.output
    assert str(world.config_path) in out
    assert field in out
    assert text in out
