"""Support test for the ``intel_cli`` fixture (tasks T020)."""

from __future__ import annotations

import pytest

from strikelens.cli.context import echo_out
from tests.marketintel.conftest import IntelCli

pytestmark = [pytest.mark.integration, pytest.mark.tc("support")]


def test_report_output_ends_with_disclaimer(capsys: pytest.CaptureFixture[str]) -> None:
    # No intel command prints a report yet. Test the shared output function.
    echo_out(["a line"])
    assert capsys.readouterr().out.rstrip().splitlines()[-1] == "Not investment advice."


def test_bad_value_gives_exit_3_with_file_field_reason(intel_cli: IntelCli) -> None:
    intel_cli.intel_data["posture"]["min_inputs"] = 9
    intel_cli.write_intel()
    result = intel_cli.run(["intel", "analyze"])
    assert result.exit_code == 3
    assert f"{intel_cli.intel_path}: posture.min_inputs: must be from 1 to 5" in result.output
    assert "Traceback" not in result.output


def test_injected_ports_reach_the_context(intel_cli: IntelCli) -> None:
    from strikelens.cli import context as cli_context

    seen: list[cli_context.AppContext] = []
    intel_cli.max_checks = 3
    assert (
        intel_cli.run("intel analyze").exit_code == 2
    )  # no spec 001 history: the analysis step fails
    hook = cli_context.context_hook
    assert hook is not None
    app_ctx = cli_context.AppContext(config_path=intel_cli.marketdata_path, log_dir=intel_cli.tmp)
    hook(app_ctx)
    seen.append(app_ctx)
    assert seen[0].sleeper is intel_cli.sleeper
    assert seen[0].step_runner is intel_cli.runner
    assert seen[0].max_checks == 3
    assert seen[0].clock is intel_cli.clock
