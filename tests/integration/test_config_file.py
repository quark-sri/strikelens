"""Configuration file load (tasks T010; features/config.feature)."""

from __future__ import annotations

import copy
import hashlib
from pathlib import Path
from typing import Any

import pytest
import yaml

from strikelens.config.marketdata import config_version, load_config


@pytest.mark.tc("TC-001")
def test_non_default_file_loads_with_stable_version(
    config_dict: dict[str, Any], tmp_path: Path
) -> None:
    data = copy.deepcopy(config_dict)
    data["quality"]["large_move_pct"] = 30
    data["quality"]["stale_price_sessions"] = 7
    data["history"]["daily_years"] = 12
    path = tmp_path / "marketdata.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    before = hashlib.sha256(path.read_bytes()).hexdigest()

    first = load_config(path)
    second = load_config(path)

    assert (first.quality.large_move_pct, first.quality.stale_price_sessions) == (30, 7)
    assert first.history.daily_years == 12
    v1, v2 = config_version(first), config_version(second)
    assert v1 == v2
    assert len(v1) == 64
    assert all(c in "0123456789abcdef" for c in v1)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
