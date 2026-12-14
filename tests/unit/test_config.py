"""Configuration rules (tasks T009; features/config.feature)."""

from __future__ import annotations

import copy
import logging
from pathlib import Path
from typing import Any

import pytest
import structlog

from strikelens.config.marketdata import (
    ConfigError,
    MarketDataConfig,
    config_version,
    load_secrets,
    parse_config,
)

SOURCE = Path("config/marketdata.yaml")


def load(data: dict[str, Any]) -> MarketDataConfig:
    """Validate the configuration from memory; the unit layer uses no file."""
    return parse_config(data, source=SOURCE)


def set_path(data: dict[str, Any], dotted: str, value: Any) -> dict[str, Any]:
    out = copy.deepcopy(data)
    node = out
    *parents, last = dotted.split(".")
    for key in parents:
        node = node[key]
    node[last] = value
    return out


@pytest.mark.tc("TC-002")
def test_changed_value_gives_new_version(config_dict: dict[str, Any]) -> None:
    a = load(config_dict)
    b = load(set_path(config_dict, "quality.large_move_pct", 30))
    assert config_version(a) != config_version(b)


@pytest.mark.tc("TC-003")
def test_unknown_key_stops_start_up(config_dict: dict[str, Any]) -> None:
    data = set_path(config_dict, "quality.large_move_percent", 20)
    with pytest.raises(ConfigError) as err:
        load(data)
    text = str(err.value)
    assert str(SOURCE) in text
    assert "quality.large_move_percent" in text
    assert "not allowed" in text


@pytest.mark.tc("TC-005")
def test_primary_and_fallback_differ(config_dict: dict[str, Any]) -> None:
    data = set_path(config_dict, "sources.fallback", "alpaca")
    with pytest.raises(ConfigError) as err:
        load(data)
    assert "sources.fallback" in str(err.value)


@pytest.mark.tc("TC-006")
@pytest.mark.parametrize(
    ("field", "value", "ok"),
    [
        ("quality.large_move_pct", -0.5, False),
        ("quality.large_move_pct", 0, False),
        ("quality.large_move_pct", 0.01, True),
        ("quality.large_move_confirm_tolerance_pct", 0, False),
        ("quality.large_move_confirm_tolerance_pct", 0.01, True),
        ("quality.cross_check.tolerance_pct", -0.5, False),
        ("quality.cross_check.tolerance_pct", 0, False),
        ("quality.cross_check.tolerance_pct", 0.01, True),
    ],
)
def test_percent_limits_greater_than_zero(
    config_dict: dict[str, Any], field: str, value: float, ok: bool
) -> None:
    data = set_path(config_dict, field, value)
    if ok:
        load(data)
    else:
        with pytest.raises(ConfigError) as err:
            load(data)
        assert field in str(err.value)


@pytest.mark.tc("TC-007")
@pytest.mark.parametrize(("count", "ok"), [(50, True), (51, False)])
def test_watchlist_size_limit(
    config_dict: dict[str, Any], count: int, ok: bool
) -> None:
    data = set_path(config_dict, "universe.watchlist_max", 50)
    data = set_path(data, "universe.watchlist", [f"W{i:03d}" for i in range(count)])
    if ok:
        load(data)
    else:
        with pytest.raises(ConfigError) as err:
            load(data)
        assert "universe.watchlist" in str(err.value)


@pytest.mark.tc("TC-008")
@pytest.mark.parametrize(("years", "ok"), [(0, False), (1, True), (20, True), (21, False)])
def test_history_length_limits(
    config_dict: dict[str, Any], years: int, ok: bool
) -> None:
    data = set_path(config_dict, "history.daily_years", years)
    if ok:
        assert load(data).history.daily_years == years
    else:
        with pytest.raises(ConfigError) as err:
            load(data)
        assert "history.daily_years" in str(err.value)


@pytest.mark.tc("TC-009")
def test_missing_secret_is_named_and_no_value_shown(caplog: pytest.LogCaptureFixture) -> None:
    env = {"TIINGO_API_TOKEN": "tok-test-123", "ALPACA_API_SECRET_KEY": "sec-test-456"}
    caplog.set_level(logging.DEBUG)
    with structlog.testing.capture_logs() as logs, pytest.raises(ConfigError) as err:
        load_secrets(env)
    assert "ALPACA_API_KEY_ID" in str(err.value)
    assert "tok-test-123" not in str(err.value)
    assert "tok-test-123" not in caplog.text
    assert "tok-test-123" not in repr(logs)


@pytest.mark.tc("TC-150")
@pytest.mark.parametrize(("count", "ok"), [(10, True), (11, False)])
def test_cross_check_sample_fits_fallback_limit(
    config_dict: dict[str, Any], count: int, ok: bool
) -> None:
    data = set_path(config_dict, "sources.tiingo.rate_limit_per_day", 10)
    data = set_path(data, "quality.cross_check.sample", [f"S{i:03d}" for i in range(count)])
    if ok:
        load(data)
    else:
        with pytest.raises(ConfigError) as err:
            load(data)
        assert "quality.cross_check.sample" in str(err.value)
