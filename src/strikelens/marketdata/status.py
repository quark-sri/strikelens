"""Data status of one symbol and summary of the universe for the owner (FR-030, FR-031)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any

from strikelens.core.timeutil import format_eastern
from strikelens.marketdata.api import is_stale
from strikelens.marketdata.membership import survivorship_notice
from strikelens.marketdata.store.repositories import Repository


@dataclass
class SymbolStatus:
    symbol: str
    sid: int
    security_type: str
    exchange: str | None
    first_bar: date | None
    last_bar: date | None
    history_status: str
    delisted_on: date | None
    last_refresh_at: datetime | None
    last_refresh_et: str | None
    last_run_id: str | None
    source: str | None
    gaps: int
    open_items: list[dict[str, Any]] = field(default_factory=list)
    actions: list[dict[str, Any]] = field(default_factory=list)
    indexes: list[dict[str, Any]] = field(default_factory=list)
    notices: list[dict[str, Any]] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


def action_text(action_type: str, split_from: int | None, split_to: int | None) -> str:
    """``split 4:1`` for split_from 1 and split_to 4 (new shares : old shares)."""
    if action_type in ("split", "reverse_split") and split_from and split_to:
        return f"{action_type.replace('_', ' ')} {split_to}:{split_from}"
    return action_type.replace("_", " ")


def symbol_status(repo: Repository, ticker: str, today: date) -> SymbolStatus | None:
    """The status of one symbol, or None when the store does not track it."""
    ticker = ticker.upper()
    sid = repo.resolve(ticker, today) or repo.resolve_latest(ticker)
    security = repo.get_security(sid) if sid is not None else None
    if sid is None or security is None:
        return None
    store = repo.store
    first, last = store.one(
        "SELECT min(session_date), max(session_date) FROM daily_bar WHERE sid = ?", [sid]
    ) or (None, None)
    source_row = (
        store.one("SELECT source FROM daily_bar WHERE sid = ? AND session_date = ?", [sid, last])
        if last is not None
        else None
    )
    run = store.one(
        "SELECT run_id, ended_at FROM ingestion_run WHERE run_type IN ('backfill', 'refresh') "
        "AND ended_at IS NOT NULL ORDER BY ended_at DESC LIMIT 1"
    )
    items = repo.open_items(sid)
    gaps = sum(1 for i in items if i["check_name"] == "gap")
    open_items = [
        {
            "item_id": i["item_id"],
            "date": i["target_key"].get("session_date") or i["target_key"].get("ex_date"),
            "check": i["check_name"],
            "severity": i["severity"],
            "reason": i["reason"],
        }
        for i in items
        if i["check_name"] != "gap"
    ]
    actions = [
        {
            "action_type": str(kind),
            "ex_date": ex,
            "split_from": s_from,
            "split_to": s_to,
            "cash_amount": str(cash) if cash is not None else None,
            "text": action_text(str(kind), s_from, s_to),
        }
        for kind, ex, s_from, s_to, cash in store.query(
            "SELECT action_type, ex_date, split_from, split_to, cash_amount "
            "FROM corporate_action WHERE sid = ? ORDER BY ex_date",
            [sid],
        )
    ]
    indexes = [
        {"index": str(code), "since": start}
        for code, start in store.query(
            "SELECT index_code, min(start_date) FROM index_membership WHERE sid = ? "
            "AND start_date <= ? AND (end_date IS NULL OR ? < end_date) "
            "GROUP BY index_code ORDER BY index_code",
            [sid, today, today],
        )
    ]
    notice = survivorship_notice(repo.coverage(), [i["index"] for i in indexes], today)
    notices = [{"code": str(notice.code), "text": notice.text}] if notice else []
    if security.history_status == "not_available":
        notices.append(
            {"code": "HISTORY_NOT_AVAILABLE", "text": f"no source has history for {ticker}"}
        )
    ended = run[1] if run else None
    return SymbolStatus(
        symbol=ticker,
        sid=sid,
        security_type=security.security_type,
        exchange=security.exchange,
        first_bar=first,
        last_bar=last,
        history_status=security.history_status,
        delisted_on=security.delisted_on,
        last_refresh_at=ended,
        last_refresh_et=format_eastern(ended) if ended else None,
        last_run_id=run[0] if run else None,
        source=str(source_row[0]) if source_row else None,
        gaps=gaps,
        open_items=open_items,
        actions=actions,
        indexes=indexes,
        notices=notices,
    )


def status_lines(s: SymbolStatus) -> list[str]:
    """The text layout of contracts/cli.md (the disclaimer is added by the report helper)."""
    head = f"{s.symbol}  (sid {s.sid}, {s.security_type}"
    head += f", {s.exchange})" if s.exchange else ")"
    history = f"{s.first_bar or '-'} → {s.last_bar or '-'}   {s.history_status}"
    if s.delisted_on:
        history += f"   delisted {s.delisted_on}"
    refresh = (
        f"{s.last_refresh_et}  (run {s.last_run_id})   source {s.source or '-'}"
        if s.last_refresh_et
        else f"-   source {s.source or '-'}"
    )
    quarantine = f"{len(s.open_items)} open"
    quarantine += "".join(f"   {i['date'] or '-'} {i['reason']}" for i in s.open_items)
    splits = [f"{a['text']} {a['ex_date']}" for a in s.actions if a["split_from"]]
    dividends = sum(1 for a in s.actions if a["action_type"] == "cash_dividend")
    actions = " · ".join([*splits, *([f"{dividends} cash dividends"] if dividends else [])])
    indexes = " · ".join(f"{i['index']} (since {i['since']})" for i in s.indexes)
    lines = [
        head,
        f"History       {history}",
        f"Last refresh  {refresh}",
        f"Gaps          {s.gaps}",
        f"Quarantine    {quarantine}",
        f"Actions       {actions or '-'}",
        f"Indexes       {indexes or '-'}",
    ]
    lines += [f"Notices       {n['code']}: {n['text']}" for n in s.notices]
    return lines


# --- universe summary (FR-031) ------------------------------------------------------------------


@dataclass(frozen=True)
class SummaryRow:
    """One listed symbol: its last readable bar and the checks of its open items."""

    symbol: str
    last_bar: date | None
    open_checks: frozenset[str]
    open_severities: frozenset[str]
    delisted_on: date | None = None


def summary_counts(rows: Iterable[SummaryRow], last_closed: date) -> dict[str, int]:
    """Current and stale follow FR-032b and do not overlap. Gaps, quarantine and stale price
    are flags; a symbol can have several (Q13)."""
    counts = dict.fromkeys(
        ("symbols", "current", "stale", "with_gaps", "with_quarantine", "with_stale_price"), 0
    )
    for r in rows:
        counts["symbols"] += 1
        stale = is_stale(r.last_bar, last_closed, last_closed, r.delisted_on)
        counts["stale" if stale else "current"] += 1
        counts["with_gaps"] += "gap" in r.open_checks
        counts["with_quarantine"] += "quarantine" in r.open_severities
        counts["with_stale_price"] += "stale_price" in r.open_checks
    return counts


def summary_rows(repo: Repository, today: date) -> list[SummaryRow]:
    """The listed securities with one query for the bars and one for the items."""
    store = repo.store
    last = {
        int(sid): day
        for sid, day in store.query(
            "SELECT sid, max(session_date) FROM daily_bar WHERE quality_status <> 'quarantined' "
            "GROUP BY sid"
        )
    }
    checks: dict[int, set[str]] = {}
    severities: dict[int, set[str]] = {}
    for sid, check, severity in store.query(
        "SELECT sid, check_name, severity FROM quality_item WHERE status = 'open' "
        "AND sid IS NOT NULL"
    ):
        checks.setdefault(int(sid), set()).add(str(check))
        severities.setdefault(int(sid), set()).add(str(severity))
    rows = []
    for security in repo.securities():
        if security.delisted_on is not None and security.delisted_on < today:
            continue
        rows.append(
            SummaryRow(
                symbol=repo.ticker_of(security.sid) or str(security.sid),
                last_bar=last.get(security.sid),
                open_checks=frozenset(checks.get(security.sid, ())),
                open_severities=frozenset(severities.get(security.sid, ())),
                delisted_on=security.delisted_on,
            )
        )
    return rows


def last_runs(
    repo: Repository, run_types: Sequence[str] | None = None
) -> dict[str, dict[str, Any]]:
    """The last run of each type: result, end time and data date."""
    out: dict[str, dict[str, Any]] = {}
    for run in repo.runs():
        if run_types is None or run.run_type in run_types:
            out[run.run_type] = {
                "run_id": run.run_id,
                "result": run.result,
                "ended_at": run.ended_at,
                "data_date": run.data_date,
            }
    return out


def summary_lines(counts: Mapping[str, int], runs: Mapping[str, Mapping[str, Any]]) -> list[str]:
    lines = [f"{k.replace('_', ' '):<18}{v}" for k, v in counts.items()]
    for run_type, run in runs.items():
        ended = format_eastern(run["ended_at"]) if run["ended_at"] else "-"
        lines.append(f"Last {run_type:<13}{run['result']}  {ended}")
    return lines


__all__ = [
    "SummaryRow",
    "SymbolStatus",
    "action_text",
    "last_runs",
    "status_lines",
    "summary_counts",
    "summary_lines",
    "summary_rows",
    "symbol_status",
]
