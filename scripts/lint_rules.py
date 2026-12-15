"""Lint cases that run as CI scripts (tasks T007).

- TC-057 (FR-034, constitution VII): no vendor module import outside
  ``marketdata/adapters/`` and ``calendar/``.
- TC-078 (FR-011): no fixed session time outside ``calendar/``.
- Package rules: no ``print(`` in ``src/``; no API key pattern in the repository files.

Usage: ``python scripts/lint_rules.py [vendor_imports|session_times|package_rules] [--root DIR]``.
With no check name, all checks run. Exit code 1 when a check finds a problem.
"""

from __future__ import annotations

import argparse
import ast
import re
import subprocess
import sys
from pathlib import Path

VENDOR_MODULES = {"httpx", "exchange_calendars", "pandas", "alpaca", "tiingo"}
ADAPTER_DIRS = ("strikelens/marketdata/adapters/", "strikelens/calendar/")
# Regular session and early close in ET and in UTC (EST and EDT).
SESSION_TIME = re.compile(
    r"""["'](0?9:30|16:00|4:00 ?PM|13:00|14:30|13:30|21:00|20:00|18:00|17:00)Z?["']"""
    r"""|\btime\(\s*(9|16|13|14|21|20)\s*,\s*(0|30)\s*[,)]"""
)
VENDOR_FIELDS = re.compile(r"""["'](splitFactor|divCash|adjClose|adjOpen|next_page_token)["']""")
KEY_PATTERNS = [
    re.compile(r"\bPK[A-Z0-9]{16,}\b"),  # Alpaca key ID
    re.compile(r"(?i)(api[_-]?(key|secret|token)\s*[=:]\s*)['\"][A-Za-z0-9/+]{20,}['\"]"),
]


def py_files(root: Path) -> list[Path]:
    return sorted((root / "src").rglob("*.py"))


def check_vendor_imports(root: Path) -> list[str]:
    errors: list[str] = []
    for path in py_files(root):
        rel = path.relative_to(root / "src").as_posix()
        if rel.startswith(ADAPTER_DIRS):
            continue
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names = [node.module]
            for name in names:
                if name.split(".")[0] in VENDOR_MODULES:
                    errors.append(f"{rel}:{node.lineno}: vendor import '{name}' outside adapters")
        for no, line in enumerate(path.read_text("utf-8").splitlines(), 1):
            if VENDOR_FIELDS.search(line):
                errors.append(f"{rel}:{no}: vendor field name outside adapters: {line.strip()}")
    return errors


def check_session_times(root: Path) -> list[str]:
    errors: list[str] = []
    for path in py_files(root):
        rel = path.relative_to(root / "src").as_posix()
        if rel.startswith("strikelens/calendar/"):
            continue
        for no, line in enumerate(path.read_text("utf-8").splitlines(), 1):
            if SESSION_TIME.search(line):
                errors.append(f"{rel}:{no}: fixed session time outside calendar/: {line.strip()}")
    return errors


def check_package_rules(root: Path) -> list[str]:
    errors: list[str] = []
    for path in py_files(root):
        rel = path.relative_to(root).as_posix()
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "print"
            ):
                errors.append(f"{rel}:{node.lineno}: print() in src (use the logger or typer)")
    try:
        listed = subprocess.run(
            ["git", "ls-files"], cwd=root, capture_output=True, text=True, check=True
        ).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        listed = []
    for name in listed:
        path = root / name
        if path.suffix not in {".py", ".yaml", ".yml", ".toml", ".json", ".md", ".env"}:
            continue
        try:
            text = path.read_text("utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for pattern in KEY_PATTERNS:
            if pattern.search(text):
                errors.append(f"{name}: text that looks like an API key")
    return errors


CHECKS = {
    "vendor_imports": check_vendor_imports,
    "session_times": check_session_times,
    "package_rules": check_package_rules,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("checks", nargs="*", help=f"one or more of: {', '.join(CHECKS)}")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    unknown = [c for c in args.checks if c not in CHECKS]
    if unknown:
        parser.error(f"unknown check: {', '.join(unknown)}")
    errors: list[str] = []
    for name in args.checks or list(CHECKS):
        errors += CHECKS[name](args.root)
    for e in errors:
        print(e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
