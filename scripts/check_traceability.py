"""Check that each test case in the feature files has exactly one test (tasks T006).

Rules (test-cases.md Conventions):
- Each @unit or @integration case has exactly one test with ``@pytest.mark.tc("TC-NNN")``
  in ``tests/unit`` or ``tests/integration`` (the folder of its layer).
- Each @api case is bound: a module in ``tests/contract`` binds its feature file. Each @ui
  case is bound by a module in ``tests/ui``.
- Each test in ``tests/unit`` and ``tests/integration`` has a ``tc`` marker.
  ``tc("support")`` is allowed for foundation support tests (T016a).

- Cases are keyed by (spec, TC ID), because spec 001 and spec 002 both use TC-001 and up.
  Tests of spec 002 are in the ``marketintel`` sub-folders of ``tests/unit``,
  ``tests/integration`` and ``tests/contract``. All other tests belong to spec 001.
- ``@lint`` and ``@manual`` cases need no test here (CI scripts and the quickstart check them).
- ``--spec 001|002`` limits the check to one spec.

Exit code 0 when all rules pass, 1 when a rule fails.
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAYER_DIRS = {"unit": "tests/unit", "integration": "tests/integration"}
TAG_LINE = re.compile(r"^\s*@(TC-\d+)\b(.*)$")
INTEL_FOLDER = "marketintel"  # test sub-folder of spec 002


Key = tuple[str, str]  # (spec number, TC ID)


def spec_of(feature: Path) -> str:
    """Return the spec number ("001") of a feature file in specs/NNN-name/features."""
    return feature.parent.parent.name.split("-")[0]


def read_cases(spec: str | None = None) -> dict[Key, tuple[str, Path]]:
    cases: dict[Key, tuple[str, Path]] = {}
    for feature in sorted(ROOT.glob("specs/*/features/*.feature")):
        if spec and spec_of(feature) != spec:
            continue
        for line in feature.read_text(encoding="utf-8").splitlines():
            m = TAG_LINE.match(line)
            if not m:
                continue
            tags = {t.lstrip("@") for t in m.group(2).split()}
            layer = next(
                (x for x in ("unit", "integration", "api", "ui", "lint", "manual") if x in tags),
                "?",
            )
            cases.setdefault((spec_of(feature), m.group(1)), (layer, feature))
    return cases


SCENARIO_LINE = re.compile(r"^\s*Scenario(?: Outline)?:\s*(.+?)\s*$")


def scenario_titles(spec: str | None = None) -> dict[Key, str]:
    """Return the scenario title of each case: the first Scenario line after its tag line."""
    titles: dict[Key, str] = {}
    for feature in sorted(ROOT.glob("specs/*/features/*.feature")):
        if spec and spec_of(feature) != spec:
            continue
        pending: str | None = None
        for line in feature.read_text(encoding="utf-8").splitlines():
            m = TAG_LINE.match(line)
            if m:
                pending = m.group(1)
                continue
            t = SCENARIO_LINE.match(line)
            if t and pending:
                titles.setdefault((spec_of(feature), pending), t.group(1))
                pending = None
    return titles


def tc_marks(node: ast.AST) -> list[str]:
    """Return the tc marker values of a test function or class."""
    out: list[str] = []
    for deco in getattr(node, "decorator_list", []):
        if (
            isinstance(deco, ast.Call)
            and isinstance(deco.func, ast.Attribute)
            and deco.func.attr == "tc"
        ):
            out += [
                a.value
                for a in deco.args
                if isinstance(a, ast.Constant) and isinstance(a.value, str)
            ]
    return out


def in_intel(path: Path) -> bool:
    return INTEL_FOLDER in path.relative_to(ROOT).parts


def read_tests(folder: Path, intel: bool) -> tuple[dict[str, list[str]], list[str]]:
    """Read the tests of one spec: the marketintel folders (intel) or the others."""
    found: dict[str, list[str]] = defaultdict(list)
    unmarked: list[str] = []
    for path in sorted(folder.rglob("test_*.py")):
        if in_intel(path) != intel:
            continue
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
                        isinstance(p, ast.ClassDef) and tc_marks(p) and node in ast.walk(p)
                        for p in ast.walk(tree)
                    )
                    if not parent_marked and not module_marks:
                        unmarked.append(where)
                for tc in marks:
                    found[tc].append(where)
    return found, unmarked


BIND_DIRS = {"api": "tests/contract", "ui": "tests/ui"}


def bound_features(intel: bool, layer: str = "api") -> tuple[set[str], set[tuple[str, str]]]:
    """Return the feature file names that the binding modules of one spec and layer bind.

    The @api scenarios are bound in ``tests/contract`` and the @ui scenarios in ``tests/ui``.
    Return the files that ``scenarios(file)`` binds whole, and the (file, title) pairs that
    ``@scenario(file, title)`` binds one by one.

    A binding path has the spec folder (``001-market-data-platform/features/x.feature``).
    A path of the other spec does not count.
    """
    names: set[str] = set()
    pairs: set[tuple[str, str]] = set()
    spec = "002" if intel else "001"
    for path in (ROOT / BIND_DIRS[layer]).rglob("test_*.py"):
        if in_intel(path) != intel:
            continue
        tree = ast.parse(path.read_text("utf-8"))
        consts = {
            n.value
            for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)
        }
        whole_call = any(
            isinstance(n, ast.Call) and getattr(n.func, "id", None) == "scenarios"
            for n in ast.walk(tree)
        )
        for ref in (c for c in consts if c.endswith(".feature")):
            m = re.match(r"(\d{3})-", ref)
            if m is not None and m.group(1) != spec:
                continue
            name = ref.rsplit("/", 1)[-1]
            if whole_call:
                names.add(name)
            pairs.update((name, c) for c in consts)
    return names, pairs


def check_spec(spec: str, intel: bool, cases: dict[Key, tuple[str, Path]]) -> list[str]:
    errors: list[str] = []
    for layer, folder in LAYER_DIRS.items():
        found, unmarked = read_tests(ROOT / folder, intel)
        errors += [f"[{spec}] test has no tc marker: {w}" for w in unmarked]
        for tc, where in found.items():
            if tc == "support":
                continue
            case = cases.get((spec, tc))
            if case is None:
                errors.append(f"[{spec}] {tc} is not in a feature file of spec {spec}: {where}")
            elif case[0] != layer:
                errors.append(f"[{spec}] {tc} is @{case[0]} but has a test in {folder}: {where}")
            elif len(where) > 1:
                errors.append(f"[{spec}] {tc} has {len(where)} tests: {where}")
        for (case_spec, tc), (case_layer, feature) in cases.items():
            if case_spec == spec and case_layer == layer and tc not in found:
                scope = f"{folder}/{INTEL_FOLDER}" if intel else folder
                errors.append(f"[{spec}] {tc} ({feature.name}, @{layer}) has no test in {scope}")
    bound = {layer: bound_features(intel, layer) for layer in BIND_DIRS}
    titles = scenario_titles(spec)
    for (case_spec, tc), (case_layer, feature) in cases.items():
        if case_spec != spec or case_layer not in bound:
            continue
        whole, pairs = bound[case_layer]
        if feature.name in whole or (feature.name, titles.get((spec, tc), "")) in pairs:
            continue
        errors.append(
            f"[{spec}] {tc} (@{case_layer}) is not bound: no module binds its scenario"
            f" in {feature.name}"
        )
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", choices=["001", "002"], help="check only this spec")
    args = parser.parse_args(argv)
    cases = read_cases(args.spec)
    errors: list[str] = []
    for spec, intel in (("001", False), ("002", True)):
        if args.spec in (None, spec):
            errors += check_spec(spec, intel, cases)
    for e in errors:
        print(e)
    print(f"traceability: {len(cases)} cases, {len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
