"""Check that each test case in the feature files has exactly one test (tasks T006).

Rules (test-cases.md Conventions):
- Each @unit or @integration case has exactly one test with ``@pytest.mark.tc("TC-NNN")``
  in ``tests/unit`` or ``tests/integration`` (the folder of its layer).
- Each @api case is bound: a module in ``tests/contract`` binds its feature file.
- Each test in ``tests/unit`` and ``tests/integration`` has a ``tc`` marker.
  ``tc("support")`` is allowed for foundation support tests (T016a).

Exit code 0 when all rules pass, 1 when a rule fails.
"""

from __future__ import annotations

import ast
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAYER_DIRS = {"unit": "tests/unit", "integration": "tests/integration"}
TAG_LINE = re.compile(r"^\s*@(TC-\d+)\b(.*)$")


def read_cases() -> dict[str, tuple[str, Path]]:
    cases: dict[str, tuple[str, Path]] = {}
    for feature in sorted(ROOT.glob("specs/*/features/*.feature")):
        for line in feature.read_text(encoding="utf-8").splitlines():
            m = TAG_LINE.match(line)
            if not m:
                continue
            tags = {t.lstrip("@") for t in m.group(2).split()}
            layer = next(
                (x for x in ("unit", "integration", "api", "ui", "lint", "manual") if x in tags),
                "?",
            )
            cases.setdefault(m.group(1), (layer, feature))
    return cases


def tc_marks(node: ast.AST) -> list[str]:
    """Return the tc marker values of a test function or class."""
    out: list[str] = []
    for deco in getattr(node, "decorator_list", []):
        if (
            isinstance(deco, ast.Call)
            and isinstance(deco.func, ast.Attribute)
            and deco.func.attr == "tc"
        ):
            out += [a.value for a in deco.args if isinstance(a, ast.Constant)]
    return out


def read_tests(folder: Path) -> tuple[dict[str, list[str]], list[str]]:
    found: dict[str, list[str]] = defaultdict(list)
    unmarked: list[str] = []
    for path in sorted(folder.rglob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        module_marks: list[str] = []
        for stmt in tree.body:
            if isinstance(stmt, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "pytestmark" for t in stmt.targets
            ):
                module_marks += [
                    c.value
                    for c in ast.walk(stmt.value)
                    if isinstance(c, ast.Constant) and isinstance(c.value, str)
                ]
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef | ast.ClassDef) and node.name.startswith(
                ("test_", "Test")
            ):
                marks = tc_marks(node)
                where = f"{path.relative_to(ROOT)}::{node.name}"
                if isinstance(node, ast.FunctionDef) and not marks:
                    parent_marked = any(
                        isinstance(p, ast.ClassDef)
                        and tc_marks(p)
                        and node in ast.walk(p)
                        for p in ast.walk(tree)
                    )
                    if not parent_marked and not module_marks:
                        unmarked.append(where)
                for tc in marks:
                    found[tc].append(where)
    return found, unmarked


def bound_features() -> set[str]:
    names: set[str] = set()
    for path in (ROOT / "tests/contract").rglob("test_*.py"):
        names |= set(re.findall(r"""["']([\w-]+\.feature)["']""", path.read_text("utf-8")))
    return names


def main() -> int:
    cases = read_cases()
    errors: list[str] = []
    for layer, folder in LAYER_DIRS.items():
        found, unmarked = read_tests(ROOT / folder)
        errors += [f"test has no tc marker: {w}" for w in unmarked]
        for tc, where in found.items():
            if tc == "support":
                continue
            if tc not in cases:
                errors.append(f"{tc} is not in a feature file: {where}")
            elif cases[tc][0] != layer:
                errors.append(f"{tc} is @{cases[tc][0]} but has a test in {folder}: {where}")
            elif len(where) > 1:
                errors.append(f"{tc} has {len(where)} tests: {where}")
        for tc, (case_layer, feature) in cases.items():
            if case_layer == layer and tc not in found:
                errors.append(f"{tc} ({feature.name}, @{layer}) has no test in {folder}")
    bound = bound_features()
    for tc, (case_layer, feature) in cases.items():
        if case_layer in ("api", "ui") and feature.name not in bound:
            errors.append(f"{tc} (@{case_layer}) is not bound: no module binds {feature.name}")
    for e in errors:
        print(e)
    print(f"traceability: {len(cases)} cases, {len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
