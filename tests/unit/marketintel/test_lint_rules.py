"""Tests of the lint script for TC-150 and TC-151 (support tests)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

pytestmark = [pytest.mark.unit, pytest.mark.tc("support")]


def load_lint() -> ModuleType:
    path = Path(__file__).resolve().parents[3] / "scripts" / "lint_rules.py"
    spec = importlib.util.spec_from_file_location("lint_rules_under_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


lint = load_lint()


def write(root: Path, rel: str, text: str) -> None:
    path = root / "src" / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, "utf-8")


CLEAN = "from strikelens.marketdata.api import X\nfrom strikelens.core import Y\n"


def test_clean_tree_gives_no_message(tmp_path: Path) -> None:
    write(tmp_path, "strikelens/marketintel/a.py", CLEAN)
    write(tmp_path, "strikelens/marketintel/adapters/h.py", "import httpx\n")
    write(tmp_path, "strikelens/config/marketintel.py", "from strikelens.calendar import c\n")
    write(
        tmp_path,
        "strikelens/cli/intel_schedule.py",
        "from strikelens.marketdata.ingest.refresh import run\n",
    )
    write(tmp_path, "strikelens/cli/intel.py", "from strikelens.marketintel.x import y\n")
    assert lint.check_marketintel_imports(tmp_path) == []
    assert lint.check_marketintel_session_times(tmp_path) == []


@pytest.mark.parametrize(
    ("rel", "code"),
    [
        ("strikelens/marketintel/a.py", "from strikelens import marketdata\n"),
        ("strikelens/marketintel/a.py", "import strikelens.marketdata.store\n"),
        ("strikelens/marketintel/a.py", "from strikelens.marketdata.store import S\n"),
        ("strikelens/marketintel/sub/a.py", "from ...marketdata import store\n"),
        ("strikelens/marketintel/a.py", "from strikelens.config import marketdata\n"),
        ("strikelens/marketintel/a.py", "import httpx\n"),
        ("strikelens/marketintel/a.py", "from strikelens.risk import engine\n"),
        ("strikelens/marketintel/a.py", "import anthropic\n"),
        ("strikelens/marketintel/a.py", "from strikelens.marketdata.ingest.refresh import r\n"),
        ("strikelens/config/marketintel.py", "from strikelens.marketdata.store import S\n"),
        ("strikelens/cli/intel.py", "from strikelens.marketdata.store import S\n"),
        ("strikelens/cli/intel.py", "from strikelens.marketdata.ingest.refresh import r\n"),
        ("strikelens/cli/intel_x.py", "import strikelens.broker\n"),
    ],
)
def test_import_violation_is_found(tmp_path: Path, rel: str, code: str) -> None:
    write(tmp_path, rel, code)
    errors = lint.check_marketintel_imports(tmp_path)
    assert errors
    assert all(e.startswith(rel) for e in errors)


def test_relative_import_is_resolved(tmp_path: Path) -> None:
    write(tmp_path, "strikelens/marketintel/sub/__init__.py", "from . import b\nfrom .. import c\n")
    assert lint.check_marketintel_imports(tmp_path) == []
    write(tmp_path, "strikelens/marketintel/sub/d.py", "from ... import marketdata\n")
    assert lint.check_marketintel_imports(tmp_path)


@pytest.mark.parametrize(
    "code",
    [
        'x = "09:30"\n',
        "from datetime import time\nx = time(9, 30)\n",
        "from datetime import time\nx = time(hour=16, minute=0)\n",
        "import datetime\nx = datetime.time(16, 0)\n",
        "from datetime import timedelta\nx = timedelta(hours=9, minutes=30)\n",
    ],
)
def test_session_time_is_found(tmp_path: Path, code: str) -> None:
    write(tmp_path, "strikelens/marketintel/a.py", code)
    assert lint.check_marketintel_session_times(tmp_path)


def test_other_time_values_pass(tmp_path: Path) -> None:
    code = "from datetime import time, timedelta\na = time(7, 15)\nb = timedelta(hours=2)\n"
    write(tmp_path, "strikelens/marketintel/a.py", code)
    assert lint.check_marketintel_session_times(tmp_path) == []
