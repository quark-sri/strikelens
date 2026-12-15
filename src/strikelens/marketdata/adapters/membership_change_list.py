"""Index change lists for the S&P 500 and the Nasdaq 100 (FR-013a, research R6).

The source is a local file or a URL from configuration. Both parsers read a JSON document with
today's list, the dated changes and the version. The vendor date format is different:

- ``sp500_changes``: one row for each change, dates like "September 21, 2020", one ``added``
  and one ``removed`` ticker (either can be empty).
- ``ndx_changes``: dates like "09/21/2020", ``added`` and ``removed`` are lists.

The real files are recorded in task T008; then the field names can change here, in one place.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime  # UTC only to make a date-only parse aware
from pathlib import Path
from typing import Any

import httpx

from strikelens.core.clock import Clock
from strikelens.marketdata.domain import MembershipChange, MembershipData, SourceUnavailable

DATE_FORMATS = {"sp500_changes": "%B %d, %Y", "ndx_changes": "%m/%d/%Y"}


def read_source(source: str, timeout: float = 30.0) -> str:
    """The text of a local file or a URL."""
    if source.startswith(("http://", "https://")):
        try:
            response = httpx.get(source, timeout=timeout, follow_redirects=True)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise SourceUnavailable(source, str(exc)) from exc
        return response.text
    return Path(source).read_text(encoding="utf-8")


def _tickers(value: Any) -> tuple[str, ...]:
    if value is None or value == "":
        return ()
    items = [value] if isinstance(value, str) else list(value)
    return tuple(str(t).strip().upper() for t in items if str(t).strip())


def parse_change_list(
    text: str, parser: str, index_code: str, *, source: str, retrieved_at: datetime
) -> MembershipData:
    fmt = DATE_FORMATS[parser]
    doc = json.loads(text)
    changes = tuple(
        MembershipChange(
            effective=datetime.strptime(row["date"].strip(), fmt).replace(tzinfo=UTC).date(),
            added=_tickers(row.get("added")),
            removed=_tickers(row.get("removed")),
        )
        for row in doc["changes"]
    )
    covers = doc.get("covers_from")
    return MembershipData(
        index_code=index_code,  # type: ignore[arg-type]
        kind="change_list",
        source=source,
        version=str(doc.get("version", "")),
        retrieved_at=retrieved_at,
        current=_tickers(doc["current"]),
        changes=changes,
        covers_from=date.fromisoformat(covers) if covers else None,
    )


class ChangeListMembership:
    """MembershipSource for ``sp500_changes`` and ``ndx_changes``."""

    def __init__(self, index_code: str, source: str, parser: str, *, clock: Clock):
        if parser not in DATE_FORMATS:
            raise ValueError(f"{parser!r} is not a change-list parser")
        self.index_code = index_code
        self.source = source
        self.parser = parser
        self.clock = clock

    def load(self) -> MembershipData:
        now = self.clock.now()
        return parse_change_list(
            read_source(self.source),
            self.parser,
            self.index_code,
            source=self.source,
            retrieved_at=now,
        )
