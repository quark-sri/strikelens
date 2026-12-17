"""Start the local view as a Streamlit child process (contracts/view.md rule 7, decision Q31)."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from strikelens.config.marketintel import ViewConfig

APP_PATH = Path(__file__).with_name("app.py")
PORT_ERROR = "--port: must be from 1 to 65535"

# Takes the command, runs the server until it ends and gives its exit code.
ServerLauncher = Callable[[Sequence[str]], int]


def resolve_address(view: ViewConfig, port_option: int | str | None) -> tuple[str, int]:
    """The host and port. The ``--port`` option wins over the file.

    The option is a whole number from 1 to 65535. Else this raises ``ValueError``.
    """
    if port_option is None:
        return view.host, view.port
    text = str(port_option)
    if not (text.isascii() and text.isdigit()):
        raise ValueError(PORT_ERROR)
    number = int(text)
    if not 1 <= number <= 65535:
        raise ValueError(PORT_ERROR)
    return view.host, number


def start_command(host: str, port: int) -> list[str]:
    """The command that starts the view app. It runs headless and sends no usage data."""
    return [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(APP_PATH),
        "--server.address",
        host,
        "--server.port",
        str(port),
        "--server.headless",
        "true",
        "--browser.gatherUsageStats",
        "false",
    ]


def run_server(command: Sequence[str], env: Mapping[str, str] | None = None) -> int:
    """Run the command until it ends or the owner presses Ctrl-C. Gives the exit code."""
    try:
        return subprocess.run(list(command), env=None if env is None else dict(env)).returncode
    except KeyboardInterrupt:
        return 0
