"""Support test (tasks T016a): each text report ends with the disclaimer.

TC-185 checks each report.
"""

from __future__ import annotations

import pytest

from strikelens.cli.report import DISCLAIMER, render_text


@pytest.mark.tc("support")
def test_renderer_ends_with_disclaimer() -> None:
    text = render_text(["AAPL  (sid 101, stock, NASDAQ)", "Gaps          0"])
    assert text.splitlines()[-1] == DISCLAIMER == "Not investment advice."
    assert render_text([]).strip() == DISCLAIMER
