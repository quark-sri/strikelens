"""Cross-asset and posture page: each asset and the vote of each input."""

from __future__ import annotations

from strikelens.marketintel.domain import CrossAssetSignal, SectionStatus, Vote
from strikelens.view.model import PageModel, Table, round_half_up
from strikelens.view.pages.common import notice_line, render_model, snapshot_header
from strikelens.view.snapshot_data import CrossAssetData

ASSET_COLUMNS = ("asset", "instrument", "value", "value date", "trend")
VOTE_COLUMNS = ("input", "value", "vote", "reason")


def _periods(signals: tuple[CrossAssetSignal, ...]) -> tuple[int, ...]:
    """The change periods of the stored results (the configured periods), sorted."""
    return tuple(sorted({p for s in signals for p in s.change_by_period}))


def _asset_row(s: CrossAssetSignal, periods: tuple[int, ...]) -> tuple[object, ...]:
    # The changes are percents: 1 decimal, half up, as in the brief.
    changes = tuple(round_half_up(s.change_by_period.get(p), 1) for p in periods)
    return (
        s.asset,
        s.instrument,
        s.value,
        s.value_date,
        s.trend_state.value if s.trend_state else None,
        *changes,
    )


def _vote_row(v: Vote) -> tuple[object, ...]:
    return (v.input, v.value, "no_vote" if v.vote is None else v.vote, v.reason)


def build(data: CrossAssetData) -> PageModel:
    snapshot = data.snapshot
    header = snapshot_header(snapshot)
    if snapshot.sections.get("cross_asset") == SectionStatus.NOT_AVAILABLE:
        reason = snapshot.section_reasons.get("cross_asset", "")
        return PageModel(
            "Cross-asset and posture",
            header,
            (),
            (),
            (),
            tuple(x for x in ("cross_asset: not available", reason) if x),
        )
    tables: list[Table] = []
    if snapshot.cross_asset:
        periods = _periods(snapshot.cross_asset)
        tables.append(
            Table(
                "Assets",
                (*ASSET_COLUMNS, *(f"change {p}" for p in periods)),
                tuple(_asset_row(s, periods) for s in snapshot.cross_asset),
            )
        )
    posture = snapshot.posture
    messages: list[str] = []
    if posture is not None:
        header = (*header, ("posture", f"{posture.result.value} (total {posture.total})"))
        if posture.votes:
            tables.append(Table("Votes", VOTE_COLUMNS, tuple(_vote_row(v) for v in posture.votes)))
        if posture.missing_inputs:
            messages.append("missing inputs: " + ", ".join(posture.missing_inputs))
    if not snapshot.cross_asset and posture is None:
        messages.append("cross_asset: no result for this date")
    notices = tuple(
        dict.fromkeys(
            notice_line(n)
            for n in (
                *(n for s in snapshot.cross_asset for n in s.notices),
                *(posture.notices if posture else ()),
            )
        )
    )
    return PageModel("Cross-asset and posture", header, notices, tuple(tables), (), tuple(messages))


def render(model: PageModel) -> None:
    render_model(model)
