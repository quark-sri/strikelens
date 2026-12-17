"""View settings of spec 002 (tasks T091; features/view.feature, TC-174 and TC-188)."""

from __future__ import annotations

from typing import Any

import pytest
import yaml

from strikelens.config.marketdata import ConfigError
from strikelens.config.marketintel import MarketIntelConfig, ViewConfig, parse_config
from strikelens.view.server import resolve_address, start_command

SOURCE = "marketintel.yaml"
PORT_RANGE = "must be from 1 to 65535"


def _view(text: str | None) -> ViewConfig:
    """Parse configuration text in memory. ``None`` means no ``view`` section."""
    data: dict[str, Any] = yaml.safe_load(text) if text else {}
    config: MarketIntelConfig = parse_config(data or {}, source=SOURCE)
    return config.view


@pytest.mark.tc("TC-174")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("text", "option", "host", "port"),
    [
        pytest.param(None, None, "127.0.0.1", 8502, id="not-set"),
        pytest.param("view: {host: '0.0.0.0', port: 9000}", None, "0.0.0.0", 9000, id="file"),
        pytest.param(None, 8600, "127.0.0.1", 8600, id="option"),
        pytest.param("view: {port: 9000}", 8600, "127.0.0.1", 8600, id="option-wins"),
    ],
)
def test_address_is_local_and_option_wins(
    text: str | None, option: int | None, host: str, port: int
) -> None:
    address = resolve_address(_view(text), option)
    assert address == (host, port)
    command = start_command(*address)
    assert command[command.index("--server.address") + 1] == host
    assert command[command.index("--server.port") + 1] == str(port)
    assert command[1:4] == ["-m", "streamlit", "run"]
    assert command[4].endswith("app.py")


@pytest.mark.tc("TC-188")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("text", "option", "expected"),
    [
        pytest.param("view: {port: 1}", None, ("127.0.0.1", 1), id="port-1"),
        pytest.param("view: {port: 65535}", None, ("127.0.0.1", 65535), id="port-65535"),
        pytest.param(
            "view: {port: 65536}", None, f"={SOURCE}: view.port: {PORT_RANGE}", id="port-65536"
        ),
        pytest.param("view: {port: abc}", None, f"^{SOURCE}: view.port: ", id="port-text"),
        pytest.param(None, 0, "--port: must be from 1 to 65535", id="option-0"),
        pytest.param(None, 65536, "--port: must be from 1 to 65535", id="option-65536"),
        pytest.param(None, "abc", "--port: must be from 1 to 65535", id="option-text"),
        pytest.param("view: {host: localhost}", None, ("localhost", 8502), id="localhost"),
        pytest.param("view: {host: '::1'}", None, ("::1", 8502), id="ipv6"),
        pytest.param("view: {host: my host}", None, f"^{SOURCE}: view.host: ", id="host-bad"),
    ],
)
def test_view_host_and_port_values_are_checked(
    text: str | None, option: int | str | None, expected: tuple[str, int] | str
) -> None:
    """A good value loads; a bad file value is a ConfigError; a bad option is a ValueError.

    An expected text that starts with "=" is the whole message; "^" is its start.
    """
    if isinstance(expected, tuple):
        assert resolve_address(_view(text), option) == expected
    elif option is not None:
        with pytest.raises(ValueError, match=expected):
            resolve_address(_view(text), option)
    else:
        with pytest.raises(ConfigError) as caught:
            _view(text)
        if expected.startswith("="):
            assert str(caught.value) == expected[1:]
        else:
            assert str(caught.value).startswith(expected[1:])
