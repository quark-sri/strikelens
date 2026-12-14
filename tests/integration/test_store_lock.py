"""Support test (tasks T016a): a second writer fails on the lock file. TC-165 checks the CLI."""

from __future__ import annotations

from pathlib import Path

import pytest

from strikelens.marketdata.store.db import Store, StoreLockedError
from tests.fakes import FakeClock


@pytest.mark.tc("support")
def test_second_writer_fails_on_lock(tmp_path: Path, clock: FakeClock) -> None:
    path = tmp_path / "marketdata.duckdb"
    first = Store.open(path, writer=True, clock=clock)
    try:
        with pytest.raises(StoreLockedError):
            Store.open(path, writer=True, clock=clock)
    finally:
        first.close()
    second = Store.open(path, writer=True, clock=clock)  # the lock is free again
    second.close()
