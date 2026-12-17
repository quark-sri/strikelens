"""Steps for the api scenario of specs/002 features/view.feature (TC-185)."""

from __future__ import annotations

import shlex
from collections.abc import Sequence
from dataclasses import dataclass, field

import pytest
from pytest_bdd import given, parsers, then, when
from typer.testing import CliRunner, Result

from strikelens.cli import context as cli_context
from strikelens.cli.main import app
from tests.marketintel.conftest import INTEL_VAR, IntelCli


class FakeLauncher:
    """A server launcher that records its command and starts nothing."""

    def __init__(self) -> None:
        self.commands: list[list[str]] = []

    def __call__(self, command: Sequence[str]) -> int:
        self.commands.append(list(command))
        return 0


@dataclass
class ViewWorld:
    """The state of the TC-185 scenario."""

    launcher: FakeLauncher = field(default_factory=FakeLauncher)
    extra_args: list[str] = field(default_factory=list)
    result: Result | None = None


@pytest.fixture
def view_world() -> ViewWorld:
    return ViewWorld()


@given(
    parsers.parse("the view configuration {view} and a fake server launcher"),
)
def _view_config(intel_cli: IntelCli, view_world: ViewWorld, view: str) -> None:
    option = ""
    if ", and the option " in view:
        view, option = view.split(", and the option ", 1)
        view_world.extra_args = shlex.split(option.removesuffix(" is given").strip('"'))
    if view == "sets port 0":
        intel_cli.intel_data["view"] = {"port": 0}
    else:
        assert view == "is not set", view
        intel_cli.intel_data.pop("view", None)
    intel_cli.write_intel()


@when(parsers.parse('I run "{command}"'), target_fixture="ran")
def _run(intel_cli: IntelCli, view_world: ViewWorld, command: str) -> bool:
    argv = shlex.split(command)[1:] + view_world.extra_args

    def hook(app_ctx: cli_context.AppContext) -> None:
        app_ctx.clock = intel_cli.clock
        app_ctx.env = {"USER": "owner1", INTEL_VAR: str(intel_cli.intel_path)}
        app_ctx.view_launcher = view_world.launcher

    intel_cli.patch.setattr(cli_context, "context_hook", hook)
    view_world.result = CliRunner().invoke(
        app,
        [
            "--config",
            str(intel_cli.marketdata_path),
            "--intel-config",
            str(intel_cli.intel_path),
            "--log-dir",
            str(intel_cli.tmp / "logs"),
            *argv,
        ],
    )
    return True


@then(
    parsers.parse(
        'the launcher gets the view app, host "{host}" and port {port:d}; '
        'it prints "{address}"; exit code {code:d}; no store is opened as a writer'
    )
)
def _started(
    intel_cli: IntelCli, view_world: ViewWorld, host: str, port: int, address: str, code: int
) -> None:
    result = view_world.result
    assert result is not None
    assert result.exit_code == code, result.output
    assert len(view_world.launcher.commands) == 1
    command = view_world.launcher.commands[0]
    assert any(part.endswith("view/app.py") for part in command)
    assert command[command.index("--server.address") + 1] == host
    assert command[command.index("--server.port") + 1] == str(port)
    assert address in result.output
    assert not [p for p in intel_cli.tmp.rglob("*") if p.suffix in {".duckdb", ".lock"}]


@then(parsers.parse('exit code {code:d} and the message "{message}"'))
def _config_error(view_world: ViewWorld, code: int, message: str) -> None:
    result = view_world.result
    assert result is not None
    assert result.exit_code == code, result.output
    assert message in result.output
    assert view_world.launcher.commands == []


@then(
    parsers.parse('exit code {code:d} and a message that names "{name}" and "{reason}"'),
)
def _option_error(view_world: ViewWorld, code: int, name: str, reason: str) -> None:
    result = view_world.result
    assert result is not None
    assert result.exit_code == code, result.output
    assert name in result.output
    assert reason in result.output
    assert view_world.launcher.commands == []
