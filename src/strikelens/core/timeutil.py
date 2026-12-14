"""Time rules (FR-012, constitution V): store UTC, show US Eastern time, reject naive times."""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from strikelens.core.errors import InvalidRequestError

EASTERN = ZoneInfo("America/New_York")


class NaiveDatetimeError(InvalidRequestError):
    """A datetime has no time zone. The system never guesses one."""


def require_aware(value: datetime, name: str = "datetime") -> datetime:
    """Return ``value`` in UTC. Raise ``NaiveDatetimeError`` when it has no time zone."""
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        raise NaiveDatetimeError(f"{name} has no time zone: {value.isoformat()}")
    return value.astimezone(UTC)


def to_eastern(value: datetime) -> datetime:
    return require_aware(value).astimezone(EASTERN)


def format_eastern(value: datetime) -> str:
    """For reports, for example ``2026-12-14 17:42 ET``."""
    return to_eastern(value).strftime("%Y-%m-%d %H:%M ET")
