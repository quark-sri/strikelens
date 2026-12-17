"""Lint cases that run as CI scripts (tasks T007).

- TC-057 (FR-034, constitution VII): no vendor module import outside
  ``marketdata/adapters/`` and ``calendar/``.
- TC-078 (FR-011): no fixed session time outside ``calendar/``.
- TC-150 (FR-001, FR-035b, FR-047): import rules of ``strikelens.marketintel``.
- TC-151 (FR-054): no fixed session time in ``strikelens.marketintel``.
- TC-177 (FR-062): import rules of ``strikelens.view``.
- Package rules: no ``print(`` in ``src/``; no API key pattern in the repository files.

Usage: ``python scripts/lint_rules.py [CHECK ...] [--root DIR]``. CHECK is one of the names in
``CHECKS`` (vendor_imports, session_times, package_rules, marketintel_imports,
marketintel_session_times, view_imports).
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
INTEL_DIR = "strikelens/marketintel/"
ADAPTER_DIRS = (
    "strikelens/marketdata/adapters/",
    "strikelens/calendar/",
    f"{INTEL_DIR}adapters/",
)
# TC-150: HTTP and parsing modules only in marketintel/adapters/.
INTEL_HTTP_MODULES = {"httpx", "respx", "requests"}
# TC-150: a module name part that shows an order, broker, risk or AI module.
INTEL_FORBIDDEN_PARTS = ("order", "broker", "execution", "risk", "anthropic", "openai")
INTEL_SPEC001_API = "strikelens.marketdata.api"
INTEL_REFRESH_JOB = "strikelens.marketdata.ingest.refresh"
INTEL_REFRESH_USER = "strikelens/cli/intel_schedule.py"
INTEL_CONFIG = "strikelens/config/marketintel.py"
# TC-150: the only strikelens modules that marketintel code may import.
INTEL_ALLOWED = (
    "strikelens.marketintel",
    "strikelens.config.marketintel",
    INTEL_SPEC001_API,
    "strikelens.calendar",
    "strikelens.core",
)
# TC-177: the only strikelens modules that view code may import.
VIEW_DIR = "strikelens/view/"
VIEW_ALLOWED = (
    "strikelens.marketintel.api",
    "strikelens.marketintel.domain",
    "strikelens.marketdata.api",
    "strikelens.config",
    "strikelens.core",
    "strikelens.view",
)
VIEW_BANNED_MODULES = {"duckdb", "httpx", "requests"}
VIEW_READ_APIS = ("strikelens.marketintel.api", "strikelens.marketdata.api")
# Only these files import the read APIs. data.py reads. context.py builds the sources (wiring).
VIEW_API_USERS = ("strikelens/view/data.py",)
# Other view files may import this type from a read API.
VIEW_API_TYPES = ("strikelens.marketdata.api.Notice",)
# Regular session and early close in ET and in UTC (EST and EDT).
QUOTED_TIME = r"""["'](0?9:30|16:00|4:00 ?PM|13:00|14:30|13:30|21:00|20:00|18:00|17:00)Z?["']"""
SESSION_QUOTED = re.compile(QUOTED_TIME)
SESSION_TIME = re.compile(QUOTED_TIME + r"""|\btime\(\s*(9|16|13|14|21|20)\s*,\s*(0|30)\s*[,)]""")
SESSION_HOURS = {9, 13, 14, 16, 18, 17, 20, 21}
SESSION_MINUTES = {0, 30}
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
        if rel.startswith(("strikelens/calendar/", INTEL_DIR)):
            continue  # the marketintel package has its own check (TC-151)
        for no, line in enumerate(path.read_text("utf-8").splitlines(), 1):
            if SESSION_TIME.search(line):
                errors.append(f"{rel}:{no}: fixed session time outside calendar/: {line.strip()}")
    return errors


def int_value(node: ast.expr | None) -> int | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, int):
        return node.value
    return None


def session_call_lines(tree: ast.AST) -> list[int]:
    """Return the lines of ``time(h, m)`` and ``timedelta(hours=h, minutes=m)`` session calls."""
    lines: list[int] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
        keywords = {k.arg: k.value for k in node.keywords if k.arg}
        if name == "time":
            hour = int_value(node.args[0]) if node.args else int_value(keywords.get("hour"))
            minute = (
                int_value(node.args[1]) if len(node.args) > 1 else int_value(keywords.get("minute"))
            )
        elif name == "timedelta":
            hour = int_value(keywords.get("hours"))
            minute = int_value(keywords.get("minutes"))
        else:
            continue
        if hour in SESSION_HOURS and minute in SESSION_MINUTES:
            lines.append(node.lineno)
    return lines


def check_marketintel_session_times(root: Path) -> list[str]:
    """TC-151: no literal session time in the marketintel package."""
    errors: list[str] = []
    for path in py_files(root):
        rel = path.relative_to(root / "src").as_posix()
        if not rel.startswith(INTEL_DIR):
            continue
        text = path.read_text("utf-8")
        source = text.splitlines()
        found = {no for no, line in enumerate(source, 1) if SESSION_QUOTED.search(line)}
        found |= set(session_call_lines(ast.parse(text)))
        for no in sorted(found):
            errors.append(
                f"{rel}:{no}: fixed session time in marketintel (use the calendar): "
                f"{source[no - 1].strip()}"
            )
    return errors


def module_package(rel: str) -> list[str]:
    """Return the package path of a file. ``rel`` is the path below ``src/``."""
    parts = rel.removesuffix(".py").split("/")
    return parts if parts[-1] == "__init__" and parts.pop() else parts[:-1]


def imported_modules(node: ast.AST, rel: str) -> list[tuple[str, list[str]]]:
    """Return (module, full names) for an import statement, with relative imports resolved.

    The full names are the module itself for ``import X`` and ``X.Y`` for ``from X import Y``.
    """
    if isinstance(node, ast.Import):
        return [(a.name, [a.name]) for a in node.names]
    if not isinstance(node, ast.ImportFrom):
        return []
    if node.level:
        package = module_package(rel)
        keep = len(package) - (node.level - 1)
        if keep < 0:
            return []
        base = ".".join(package[:keep])
        module = f"{base}.{node.module}" if node.module else base
    elif node.module:
        module = node.module
    else:
        return []
    return [(module, [module if a.name == "*" else f"{module}.{a.name}" for a in node.names])]


def is_allowed_intel_import(name: str) -> bool:
    """TC-150: a ``strikelens.*`` name that marketintel code may import."""
    if name == "strikelens" or not name.startswith("strikelens."):
        return True  # the bare package and non-project modules
    return any(name == a or name.startswith(f"{a}.") for a in INTEL_ALLOWED)


def intel_scope(rel: str) -> str | None:
    """Return "package", "config" or "cli" for the files that TC-150 scans."""
    if rel.startswith(INTEL_DIR):
        return "package"
    if rel == INTEL_CONFIG:
        return "config"
    if rel.startswith("strikelens/cli/intel") and rel.endswith(".py"):
        return "cli"
    return None


def check_marketintel_imports(root: Path) -> list[str]:
    """TC-150: import rules of the marketintel package, its config and the intel CLI files."""
    errors: list[str] = []
    for path in py_files(root):
        rel = path.relative_to(root / "src").as_posix()
        scope = intel_scope(rel)
        if scope is None:
            continue
        in_adapters = rel.startswith(f"{INTEL_DIR}adapters/")
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            for module, full_names in imported_modules(node, rel):
                where = f"{rel}:{node.lineno}"
                if module.split(".")[0] in INTEL_HTTP_MODULES and not in_adapters:
                    errors.append(f"{where}: HTTP module '{module}' outside marketintel/adapters/")
                parts_names = [module, *(full_names if module.startswith("strikelens") else [])]
                for mod in parts_names:
                    parts = [p.lower() for p in mod.split(".")]
                    if any(f in p for p in parts for f in INTEL_FORBIDDEN_PARTS):
                        errors.append(f"{where}: order, broker, risk or AI module '{mod}'")
                        break
                for name in full_names:
                    is_refresh = name == INTEL_REFRESH_JOB or name.startswith(
                        f"{INTEL_REFRESH_JOB}."
                    )
                    if is_refresh:
                        if rel != INTEL_REFRESH_USER:
                            errors.append(
                                f"{where}: spec 001 refresh job '{name}' "
                                f"(only {INTEL_REFRESH_USER} may import it)"
                            )
                    elif scope == "cli":
                        if name.startswith("strikelens.marketdata.") and not (
                            name == INTEL_SPEC001_API or name.startswith(f"{INTEL_SPEC001_API}.")
                        ):
                            errors.append(f"{where}: spec 001 store or ingest import '{name}'")
                    elif not is_allowed_intel_import(name):
                        errors.append(
                            f"{where}: import '{name}' is not on the allow-list "
                            f"({', '.join(INTEL_ALLOWED)})"
                        )
    return errors


def is_under(name: str, prefix: str) -> bool:
    return name == prefix or name.startswith(f"{prefix}.")


def check_view_imports(root: Path) -> list[str]:
    """TC-177: the view package imports only the read APIs, config, core and itself."""
    errors: list[str] = []
    for path in py_files(root):
        rel = path.relative_to(root / "src").as_posix()
        if not rel.startswith(VIEW_DIR):
            continue
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            for module, full_names in imported_modules(node, rel):
                where = f"{rel}:{node.lineno}"
                if module.split(".")[0] in VIEW_BANNED_MODULES:
                    errors.append(f"{where}: module '{module}' in the view")
                for name in full_names:
                    if name == "strikelens" or not name.startswith("strikelens."):
                        continue
                    if not any(is_under(name, a) for a in VIEW_ALLOWED):
                        errors.append(
                            f"{where}: import '{name}' is not on the allow-list "
                            f"({', '.join(VIEW_ALLOWED)})"
                        )
                    elif (
                        any(is_under(name, a) for a in VIEW_READ_APIS)
                        and rel not in VIEW_API_USERS
                        and name not in VIEW_API_TYPES
                    ):
                        errors.append(f"{where}: read API '{name}' (only {VIEW_API_USERS[0]} may)")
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
    "marketintel_imports": check_marketintel_imports,
    "marketintel_session_times": check_marketintel_session_times,
    "view_imports": check_view_imports,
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
