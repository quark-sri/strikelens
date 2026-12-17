"""Use the spec 002 fixtures (tests/marketintel/conftest.py) in this test folder."""

from pathlib import Path

import pytest

from tests.marketintel.conftest import *  # noqa: F403

EXAMPLE_CONFIG = Path(__file__).resolve().parents[3] / "config" / "marketdata.example.yaml"


@pytest.fixture(autouse=True)
def _marketdata_config(monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the spec 001 calendar at the example file: usable_from reads its closures."""
    monkeypatch.setenv("STRIKELENS_CONFIG", str(EXAMPLE_CONFIG))
