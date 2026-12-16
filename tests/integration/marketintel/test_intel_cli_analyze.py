"""``intel analyze`` and ``intel regime`` on the CLI frame (tasks T028).

US1 has no api scenario for these commands. These are support tests.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from strikelens.calendar.xnys import XnysCalendar
from strikelens.marketintel.jobs.analysis import WARM_UP_SESSIONS
from strikelens.marketintel.store.db import IntelStore
from tests.marketintel.builders import spec001_store
from tests.marketintel.conftest import IntelCli

pytestmark = [pytest.mark.integration, pytest.mark.tc("support")]

LAST = date(2026, 3, 10)
DISCLAIMER = "Not investment advice."


def _build(cli: IntelCli, closes: list[Decimal]) -> None:
    """Write a spec 001 store with SPY closes on the sessions that end at LAST."""
    days = [s.day for s in XnysCalendar().sessions(date(2024, 1, 1), LAST)][-len(closes) :]
    cli.intel_data["regime"] = {"use_vix": False}
    cli.intel_data[
        "breadth_indexes"
    ] = []  # these tests are about the regime; the store has no members
    cli.write_intel()
    spec001_store(cli.tmp, cli.clock, {"SPY": list(zip(days, closes, strict=True))})


def _rising(count: int) -> list[Decimal]:
    return [Decimal("100") + Decimal("0.5") * i for i in range(count)]


def test_analyze_writes_a_snapshot_and_prints_the_regime(intel_cli: IntelCli) -> None:
    _build(intel_cli, _rising(WARM_UP_SESSIONS + 10))
    result = intel_cli.run("intel analyze")
    assert result.exit_code == 0, result.output
    assert "Data date 2026-03-10" in result.output
    assert "Trend     uptrend" in result.output
    assert "Posture   not available" in result.output
    assert "Section   regime: ok" in result.output
    assert "Revision  1" in result.output
    assert result.output.rstrip().splitlines()[-1] == DISCLAIMER
    assert (intel_cli.tmp / "marketintel.duckdb").exists()


def test_second_analyze_prints_no_change(intel_cli: IntelCli) -> None:
    _build(intel_cli, _rising(WARM_UP_SESSIONS + 10))
    assert intel_cli.run("intel analyze").exit_code == 0
    second = intel_cli.run("intel analyze")
    assert second.exit_code == 0, second.output
    assert "no change" in second.output
    assert "Revision  1" in second.output


def test_analyze_on_a_closed_day_prints_market_closed(intel_cli: IntelCli) -> None:
    _build(intel_cli, _rising(WARM_UP_SESSIONS + 10))
    result = intel_cli.run("intel analyze --date 2026-03-08")  # a Sunday
    assert result.exit_code == 0, result.output
    assert "market closed" in result.output


def test_analyze_with_a_short_history_gives_exit_1(intel_cli: IntelCli) -> None:
    _build(intel_cli, _rising(40))  # inside the warm-up: no snapshot
    result = intel_cli.run("intel analyze")
    assert result.exit_code == 1, result.output
    assert "not available" in result.output
    assert "SHORT_HISTORY" in result.output
    assert result.output.rstrip().splitlines()[-1] == DISCLAIMER


def test_analyze_with_a_busy_store_exits_4(intel_cli: IntelCli) -> None:
    _build(intel_cli, _rising(WARM_UP_SESSIONS + 10))
    holder = IntelStore.open(
        intel_cli.tmp / "marketintel.duckdb", writer=True, clock=intel_cli.clock
    )
    try:
        result = intel_cli.run("intel analyze")
    finally:
        holder.close()
    assert result.exit_code == 4, result.output
    assert intel_cli.sleeper.sleeps == [1, 2, 4, 8]


def test_regime_prints_reasons_and_inputs(intel_cli: IntelCli) -> None:
    _build(intel_cli, _rising(WARM_UP_SESSIONS + 10))
    intel_cli.run("intel analyze")
    result = intel_cli.run("intel regime")
    assert result.exit_code == 0, result.output
    assert "Data date 2026-03-10  revision 1" in result.output
    assert "Reasons" in result.output
    assert "limit" in result.output
    assert "Inputs" in result.output
    assert "sma200:" in result.output
    assert result.output.rstrip().splitlines()[-1] == DISCLAIMER


def test_regime_without_a_snapshot_exits_1(intel_cli: IntelCli) -> None:
    result = intel_cli.run("intel regime")
    assert result.exit_code == 1
    assert "no snapshot" in result.output


def test_regime_history_lists_a_change(intel_cli: IntelCli) -> None:
    # 279 rising closes, then three at 150: the trend changes on the last session.
    _build(intel_cli, _rising(279) + [Decimal("150")] * 3)
    assert intel_cli.run("intel analyze").exit_code == 0
    result = intel_cli.run("intel regime --history 2026-01-01 2026-03-31")
    assert result.exit_code == 0, result.output
    assert "2026-03-10  uptrend" in result.output
    assert "sideways" in result.output
    assert result.output.rstrip().splitlines()[-1] == DISCLAIMER
    empty = intel_cli.run("intel regime --history 2025-01-01 2025-02-01")
    assert "no regime change" in empty.output


def test_regime_reads_the_store_read_only(intel_cli: IntelCli) -> None:
    _build(intel_cli, _rising(WARM_UP_SESSIONS + 10))
    intel_cli.run("intel analyze")
    path = intel_cli.tmp / "marketintel.duckdb"
    before = path.stat().st_mtime_ns
    intel_cli.run("intel regime --json")
    assert path.stat().st_mtime_ns == before


def test_analyze_prints_the_breadth_status_when_an_index_has_no_members(
    intel_cli: IntelCli,
) -> None:
    _build(intel_cli, _rising(WARM_UP_SESSIONS + 10))
    intel_cli.intel_data["breadth_indexes"] = ["SP500"]  # the real reader gives no members
    intel_cli.write_intel()
    result = intel_cli.run("intel analyze")
    assert "Section   breadth: not_available" in result.output
    assert result.exit_code == 1  # partial


def test_coverage_with_a_bad_index_is_a_usage_error(intel_cli: IntelCli) -> None:
    _build(intel_cli, _rising(10))
    result = intel_cli.run("intel coverage --index DAX")
    assert result.exit_code == 64
