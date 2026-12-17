"""Errors that more than one package uses."""

from __future__ import annotations

from pathlib import Path


class InvalidRequestError(ValueError):
    """A bad argument: no time zone, start after end, a bad adjustment, an unknown index."""


class ConfigError(Exception):
    """A configuration value is not valid. The CLI exits with code 3."""

    def __init__(self, source: Path | str, field: str, reason: str) -> None:
        self.source = str(source)
        self.field = field
        self.reason = reason
        super().__init__(f"{self.source}: {field}: {reason}")
