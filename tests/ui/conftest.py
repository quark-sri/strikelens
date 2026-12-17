"""UI layer: keep only the @ui scenarios (test-cases.md Conventions; review TA-11).

The @api scenarios of the same feature files run in tests/contract.
"""

from __future__ import annotations

import pytest


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    keep: list[pytest.Item] = []
    drop: list[pytest.Item] = []
    for item in items:
        is_scenario = "_pytest_bdd_example" in getattr(item, "fixturenames", ())
        in_ui = "tests/ui/" in str(item.path).replace("\\", "/")
        if not in_ui or not is_scenario or item.get_closest_marker("ui"):
            keep.append(item)
        else:
            drop.append(item)
    if drop:
        config.hook.pytest_deselected(items=drop)
        items[:] = keep
