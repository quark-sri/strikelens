"""Quarantine items and owner decisions (FR-027, FR-029; data-model.md quality_item.status)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from strikelens.marketdata.domain import InvalidRequestError
from strikelens.marketdata.quality.checks import bar_value_checks
from strikelens.marketdata.store.repositories import Repository

Event = Literal["accept", "replace", "fix"]
MANUAL_SOURCE = "manual"


class InvalidTransitionError(InvalidRequestError):
    """The event is not allowed for the item status, or the note is missing."""


class ReplaceRejectedError(InvalidRequestError):
    """The replacement values fail a check (FR-029: the same checks as vendor data)."""

    def __init__(self, checks: list[str]) -> None:
        self.checks = checks
        super().__init__(f"the replacement fails the checks: {', '.join(checks)}")


TARGET = {"accept": "accepted", "replace": "replaced", "fix": "closed"}


def transition(status: str, event: Event, note: str | None) -> str:
    """Return the new status. Only an open item changes. The owner events need a note."""
    if status != "open":
        raise InvalidTransitionError(f"the item is {status}; only an open item can change")
    if event in ("accept", "replace") and not (note and note.strip()):
        raise InvalidTransitionError("a note is required")
    return TARGET[event]


class Quarantine:
    def __init__(self, repo: Repository) -> None:
        self.repo = repo

    def _item(self, item_id: int) -> dict[str, object]:
        item = self.repo.get_item(item_id)
        if item is None:
            raise InvalidRequestError(f"no quality item {item_id}")
        return item

    def accept(self, item_id: int, *, user: str, note: str | None) -> None:
        item = self._item(item_id)
        new_status = transition(str(item["status"]), "accept", note)
        with self.repo.store.transaction():
            self.repo.decide_item(item_id, new_status, decided_by=user, note=note)
            sid, day = _bar_key(item)
            if (
                day is not None
                and sid is not None
                and self.repo.open_bar_quarantines(sid, day) == 0
            ):
                self.repo.set_bar_status(sid, day, "accepted_by_owner", f"accepted: {note}")

    def replace(
        self,
        item_id: int,
        *,
        user: str,
        note: str | None,
        prices: tuple[Decimal, Decimal, Decimal, Decimal],
        volume: int,
    ) -> None:
        item = self._item(item_id)
        new_status = transition(str(item["status"]), "replace", note)
        sid, day = _bar_key(item)
        if sid is None or day is None:
            raise InvalidTransitionError("only a daily bar item can be replaced")
        failed = bar_value_checks(*prices, volume)
        if failed:
            raise ReplaceRejectedError([f.check_name for f in failed])
        with self.repo.store.transaction():
            self.repo.upsert_daily_bar(
                sid,
                day,
                prices,
                volume,
                source=MANUAL_SOURCE,
                retrieved_at=self.repo.store.clock.now(),
                run_id=None,
                quality_status="clean",
                quality_note=f"replaced: {note}",
            )
            self.repo.decide_item(item_id, new_status, decided_by=user, note=note)
            # The new bar replaces the old values: the other open items of this bar end.
            for other in self.repo.open_items(sid):
                if (
                    other["target"] == "daily_bar"
                    and other["target_key"].get("session_date") == day.isoformat()
                ):
                    self.repo.decide_item(
                        int(other["item_id"]), "closed", decided_by=None, note=None
                    )


def _bar_key(item: dict[str, object]) -> tuple[int | None, date | None]:
    if item["target"] != "daily_bar":
        return None, None
    key = item["target_key"]
    if not isinstance(key, dict) or "session_date" not in key:
        return None, None
    sid = item["sid"]
    return (int(sid) if isinstance(sid, int) else None), date.fromisoformat(key["session_date"])
