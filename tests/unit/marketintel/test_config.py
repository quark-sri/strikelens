"""Configuration rules of spec 002 (tasks T009; features/config.feature)."""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from strikelens.config.marketdata import ConfigError
from strikelens.config.marketintel import (
    MarketIntelConfig,
    config_version,
    fed_calendar_path,
    load_config,
    load_fed_calendar,
    parse_config,
    parse_fed_calendar,
)

EXAMPLE = Path("config/marketintel.example.yaml")
SOURCE = Path("config/marketintel.yaml")
Data = dict[str, Any]
Change = Callable[[Data], None]


def example() -> Data:
    """The example configuration text, read into memory."""
    data = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def tickers(data: Data) -> set[str]:
    """The universe of the test: each ticker of the example, plus IGV."""
    cross = data["cross_asset"]
    found = {data["benchmark"], "IGV", *data["sectors"], *data["industries"]}
    found |= {cross["bonds"]["etf"], cross["gold"]["etf"]}
    found |= {cross["credit_stress"]["numerator"], cross["credit_stress"]["denominator"]}
    return found


UNIVERSE = tickers(example())


def parse(data: Data) -> MarketIntelConfig:
    return parse_config(data, source=SOURCE, universe=UNIVERSE)


def _industry(d: Data) -> None:
    d["industries"] = [*d["industries"], "ZZZZ"]


def _weights(*weights: float) -> Change:
    def change(d: Data) -> None:
        d["rotation"]["periods"] = dict(zip((21, 63, 126, 252), weights, strict=True))

    return change


def _set(section: str, key: str, value: Any) -> Change:
    def change(d: Data) -> None:
        d[section][key] = value

    return change


def _both(d: Data) -> None:
    d["cross_asset"]["oil"] = {"etf": "USO", "series": "DCOILWTICO"}


def _both_pct(d: Data) -> None:
    d["sentiment"].update(greed_pct=90, fear_pct=90)


def _low_high(d: Data) -> None:
    d["regime"].update(vol_low_pct=75, vol_high_pct=75)


def _dollar_series(d: Data) -> None:
    d["cross_asset"]["dollar"] = {"series": "XYZ"}


def _release_time(d: Data) -> None:
    d["macro"]["series"][4]["release_time"] = "8:30"


@pytest.mark.tc("TC-140")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("change", "field"),
    [
        pytest.param(_industry, "industries", id="industry-not-in-universe"),
        pytest.param(_weights(0.4, 0.2, 0.2, 0.19), "rotation.periods", id="sum-0.99"),
        pytest.param(_low_high, "regime.vol_low_pct", id="vol-limits-equal"),
        pytest.param(_release_time, "macro.series.4.release_time", id="release-time"),
        pytest.param(_both, "cross_asset.oil", id="oil-etf-and-series"),
        pytest.param(_set("breadth", "high_low_window", 0), "breadth.high_low_window", id="win-0"),
        pytest.param(_set("posture", "risk_on_total", 0), "posture.risk_on_total", id="on-0"),
        pytest.param(_set("posture", "risk_off_total", 0), "posture.risk_off_total", id="off-0"),
        pytest.param(_set("posture", "min_inputs", 0), "posture.min_inputs", id="min-0"),
        pytest.param(_set("posture", "min_inputs", 6), "posture.min_inputs", id="min-6"),
        pytest.param(_weights(0.4, 0.2, 0.4, 0.0), "rotation.periods", id="weight-0"),
        pytest.param(_weights(0.4, 0.2, 0.2, 0.200000002), "rotation.periods", id="sum-1+2e-9"),
        pytest.param(_both_pct, "sentiment.greed_pct", id="greed-fear-equal"),
        pytest.param(_dollar_series, "cross_asset.dollar", id="series-not-in-macro"),
    ],
)
def test_bad_value_stops_the_load(change: Change, field: str) -> None:
    data = example()
    change(data)
    with pytest.raises(ConfigError) as caught:
        parse(data)
    assert field in str(caught.value)
    assert str(caught.value).startswith(f"{SOURCE}: ")


@pytest.mark.tc("TC-145")
@pytest.mark.unit
@pytest.mark.parametrize(
    "change",
    [
        pytest.param(_set("posture", "min_inputs", 1), id="min-1"),
        pytest.param(_set("posture", "min_inputs", 5), id="min-5"),
        pytest.param(_weights(0.4, 0.2, 0.2, 0.2000000005), id="sum-1+5e-10"),
    ],
)
def test_valid_side_of_limit_loads(change: Change) -> None:
    data = example()
    change(data)
    assert isinstance(parse(data), MarketIntelConfig)


def _confirm_5(d: Data) -> None:
    d["regime"]["confirm_sessions"] = 5


def _add_igv(d: Data) -> None:
    d["industries"] = [*d["industries"], "IGV"]


def _store_path(d: Data) -> None:
    d["store"]["path"] = "elsewhere/intel.duckdb"


def _cpi_time(d: Data) -> None:
    for item in d["macro"]["series"]:
        if item["id"] == "CPIAUCSL":
            item["release_time"] = "09:00"


FED_CHANGE = "fed-calendar"  # a row that changes the Fed calendar file, not marketintel.yaml


@pytest.mark.tc("TC-143")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("change", "changes"),
    [
        pytest.param(_confirm_5, True, id="confirm-sessions"),
        pytest.param(_add_igv, True, id="add-IGV"),
        pytest.param(_store_path, False, id="store-path"),
        pytest.param(_cpi_time, False, id="release-time"),
        pytest.param(_set("schedule", "check_seconds", 30), False, id="check-seconds"),
        pytest.param(_set("posture", "risk_on_total", 3), True, id="risk-on-3"),
        pytest.param(_set("brief", "minutes_before_open", 60), False, id="brief-minutes"),
        pytest.param(FED_CHANGE, False, id="fed-calendar-file"),
        pytest.param(_set("view", "port", 9000), False, id="view-port"),
        pytest.param(_set("view", "host", "0.0.0.0"), False, id="view-host"),
    ],
)
def test_only_result_fields_change_version(
    change: Change | str, changes: bool, tmp_path: Path
) -> None:
    """The version comes from the loader of the config file; the Fed file lies next to it."""
    config_file = tmp_path / "marketintel.yaml"
    fed_file = fed_calendar_path(config_file)
    data = example()
    config_file.write_text(yaml.safe_dump(data), encoding="utf-8")
    fed_file.write_text("meetings:\n  - {start: 2027-01-26, end: 2027-01-27}\n", encoding="utf-8")
    before = config_version(load_config(config_file))
    if change == FED_CHANGE:
        fed_file.write_text(
            "meetings:\n  - {start: 2027-03-16, end: 2027-03-17}\n", encoding="utf-8"
        )
        assert load_fed_calendar(fed_file).meetings[0].start.isoformat() == "2027-03-16"
    else:
        assert callable(change)
        changed = copy.deepcopy(data)
        change(changed)
        config_file.write_text(yaml.safe_dump(changed), encoding="utf-8")
    assert (config_version(load_config(config_file)) != before) is changes


@pytest.mark.tc("support")
@pytest.mark.unit
def test_list_order_keeps_version() -> None:
    base = example()
    changed = copy.deepcopy(base)
    changed["breadth_indexes"] = list(reversed(changed["breadth_indexes"]))
    changed["sectors"] = list(reversed(changed["sectors"]))
    changed["industries"] = list(reversed(changed["industries"]))
    changed["breadth"]["sma"] = list(reversed(changed["breadth"]["sma"]))
    changed["cross_asset_periods"] = list(reversed(changed["cross_asset_periods"]))
    changed["macro"]["series"] = list(reversed(changed["macro"]["series"]))
    changed["macro"]["spreads"] = list(reversed(changed["macro"]["spreads"]))
    assert changed != base
    assert config_version(parse(base)) == config_version(parse(changed))


@pytest.mark.tc("TC-144")
@pytest.mark.unit
def test_fed_meeting_end_before_start_stops_the_load() -> None:
    text = "meetings:\n  - {start: 2027-01-27, end: 2027-01-26, statement_time: '14:00'}\n"
    data = yaml.safe_load(text)
    with pytest.raises(ConfigError) as caught:
        parse_fed_calendar(data, source="fed_calendar.yaml")
    assert "fed_calendar.yaml: meetings.0.end" in str(caught.value)
