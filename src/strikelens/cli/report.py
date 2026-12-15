"""Text reports for the owner. Each report ends with the disclaimer (constitution)."""

from __future__ import annotations

from collections.abc import Iterable

DISCLAIMER = "Not investment advice."


def render_text(lines: Iterable[str]) -> str:
    """Join the report lines and add the disclaimer as the last line."""
    body = [line.rstrip() for line in lines]
    return "\n".join([*body, DISCLAIMER]) + "\n"
