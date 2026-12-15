"""Shared test frame (tasks T004).

- A frozen UTC clock. The default time is 2026-03-10T22:00:00Z (test-cases.md Conventions).
- No real HTTP call: each test runs inside a respx router that has no routes, so an
  unmocked request fails (constitution IV).
- pytest-bdd tags become a few registered markers, so ``--strict-markers`` works.
- A temporary DuckDB store and a loaded test configuration.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import respx

from tests.fakes import FakeClock

DEFAULT_NOW = datetime(2026, 3, 10, 22, 0, tzinfo=UTC)
LAYERS = {"unit", "integration", "api", "ui", "lint", "manual", "slow"}
SOURCE_TAGS = ("research-", "assumption-", "contracts-", "source-ports", "cli")
REQ_TAG = re.compile(r"^(FR-|SC-|US\d|EC-|constitution)")


def pytest_bdd_apply_tag(tag: str, function: Callable[..., Any]) -> bool | None:
    """Map a Gherkin tag to a registered marker (test-cases.md Conventions)."""
    if tag.startswith("TC-"):
        marker = pytest.mark.tc(tag)
    elif REQ_TAG.match(tag):
        marker = pytest.mark.req(tag)
    elif tag in LAYERS:
        marker = getattr(pytest.mark, tag)
    elif tag.startswith("proposal-"):
        return True  # an owner decision; no marker
    elif tag.startswith(SOURCE_TAGS):
        return True  # the source of the expected value (research, contract); no marker
    else:
        marker = getattr(pytest.mark, "area_" + tag.replace("-", "_"))
    marker(function)
    return True


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(DEFAULT_NOW)


@pytest.fixture(autouse=True)
def _block_http() -> Iterator[respx.MockRouter]:
    """Each request that a test does not mock fails."""
    with respx.mock(assert_all_called=False, assert_all_mocked=True) as router:
        yield router


@pytest.fixture
def http(_block_http: respx.MockRouter) -> respx.MockRouter:
    """The respx router of the test, for recorded vendor responses."""
    return _block_http


@pytest.fixture
def config_dict() -> dict[str, Any]:
    """The example configuration as a dict, for tests that change one value."""
    import yaml

    root = Path(__file__).resolve().parents[1]
    data: dict[str, Any] = yaml.safe_load(
        (root / "config" / "marketdata.example.yaml").read_text(encoding="utf-8")
    )
    return data


@pytest.fixture
def config(config_dict: dict[str, Any], tmp_path: Path) -> Any:
    """A validated test configuration with the store in a temporary folder."""
    from strikelens.config.marketdata import MarketDataConfig

    data = dict(config_dict)
    data["store"] = {"path": str(tmp_path / "marketdata.duckdb")}
    return MarketDataConfig.model_validate(data)


@pytest.fixture
def store(config: Any, clock: FakeClock) -> Iterator[Any]:
    """A writable store in a temporary DuckDB file."""
    from strikelens.marketdata.store.db import Store

    st = Store.open(Path(config.store.path), writer=True, clock=clock)
    try:
        yield st
    finally:
        st.close()
