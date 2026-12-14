"""Errors that more than one package uses."""

from __future__ import annotations


class InvalidRequestError(ValueError):
    """A bad argument: no time zone, start after end, a bad adjustment, an unknown index."""
