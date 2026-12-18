"""Brief renderer (contracts/brief.md; FR-040 to FR-043, FR-047; SC-002, SC-003; decisions Q17).

Pure: Markdown text from one stored snapshot and its context. No AI text, no store reads,
no clock. The fixed texts live in ``brief/templates.py``.

Rules:
- Layout: the header line ``# Market brief — <brief day>`` with `` [LATE]`` and/or `` [STALE]``
  at the end when set; the line ``Data date: <data date> · Run: <run_id> · Config:
  <config_version>``; when stale, the line ``Missing data date: <date>``; then the seven sections
  in this order with ``## `` headings: Regime, Breadth, Sector and industry rotation, Macro and
  events, Cross-asset and risk posture, Sentiment, Data quality; the last line is exactly
  ``Not investment advice.``
- A section with no result (its snapshot status is ``not_available``, or it has no data) shows
  one line ``Not available: <reason>``; the reason comes from ``snapshot.section_reasons`` or a
  fixed text such as "not built yet" (FR-042). A P1 snapshot has only regime and breadth.
- Regime: trend and volatility state, start date, pending states with counts, the change
  from the previous session (``context.previous_regime``), the main reasons.
- Breadth, for each index: advancing/declining/unchanged, the A-D line change
  (``ad_line - net_advances`` is the previous line, so the change is ``net_advances``),
  ``<x>% above 20-session average`` (also 50 and 200), new highs and lows, coverage,
  ``incomplete`` when set.
- Rotation: top 3 and bottom 3 by rank for sectors and for industries, with rank, rank change
  and quadrant, ``<SYMBOL> <rs score>``.
- Macro and events: each macro item as ``<item> <value>% (<value date>)`` for yields and spreads
  (inversion flag), others with their release date; then the events of ``context.events``
  (Fed meetings and releases from the brief day through the next ``events_sessions`` sessions),
  each with its date and Eastern time or "time not known", and "delayed" when its status is
  delayed; then the early closes of ``context.early_closes``.
- Cross-asset and risk posture: each asset with trend and change; the credit-stress ratio; the
  posture with each vote.
- Sentiment: term structure, ``VIX 30D/3M <ratio>``, VIX percentile, put/call and flags.
- Data quality: each section of the brief whose status is not ok (a section absent from
  ``snapshot.sections`` counts as not available); the notices of the regime, of each breadth,
  rotation, cross-asset, macro, sentiment and posture result and of the snapshot (code and text,
  no duplicate of the same code and text); the survivorship warning comes first.
- Regime reasons: the trend reasons (up to 3) and every volatility reason (``rv_pct``,
  ``vix_pct``). Percentile values have 1 decimal (decisions Q17).
- Calendar lines (FR-043, TC-084), in the Macro and events section:
  ``Early close today: HH:MM ET`` when the brief day closes early;
  ``Early close YYYY-MM-DD: HH:MM ET`` for a later early close in the events window;
  ``<N> days since the last session`` when ``context.missed_weekdays`` > 0, where N is the count
  of calendar days from ``context.last_session`` to the brief day.
- Numbers (decisions Q17): percents 1 decimal; RS scores and ratios 2 decimals; yields 2
  decimals with ``%``; index values and prices 2 decimals; counts as integers. Round half up
  (``ROUND_HALF_UP``) after ``Decimal(repr(x))`` of a float (a Decimal is used as it is).
  Examples (TC-083): ``61.3% above 200-session average``, ``XLK 1.02``,
  ``DGS10 4.10% (2026-03-06)``, ``VIX 30D/3M 0.91``.
- Limits (FR-040): each section has ``max_section_lines`` lines or fewer (the heading is not a
  line); a list that is too long is cut and ends with ``(+N more)`` (one of the lines). The whole
  brief has ``max_words`` words or fewer (words = whitespace-separated tokens of the content).
- Macro and events limit: the whole section (items, calendar lines, events, more-lines) has
  ``max_section_lines`` lines or fewer. The calendar lines (early closes, days since the last
  session) come first and keep their lines. The items and the events share the rest: each gets
  half, and a list that needs less gives its spare lines to the other. Each cut list ends with
  ONE ``(+N more)`` line. When fewer than 2 lines remain for a cut list, one combined
  ``(+N more)`` line ends the section and counts all dropped lines. When the macro section is
  not available (FRED outage), the calendar lines and the events still show after the
  ``Not available`` line (FR-043): they do not come from macro.
- Word limit: when the brief has more than ``max_words`` words, the Data quality lines are cut
  first, then the lines of the other list sections, each cut ending with ``(+N more)``.
- Times are shown in Eastern time (America/New_York) with ``ET``.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from strikelens.config.marketintel import BriefConfig
from strikelens.marketintel.brief import templates as tpl
from strikelens.marketintel.brief.templates import T
from strikelens.marketintel.domain import (
    BreadthResult,
    CrossAssetSignal,
    MacroEvent,
    MacroItem,
    MarketSnapshot,
    Notice,
    NoticeCode,
    Regime,
    RotationRank,
    SectionStatus,
)

__all__ = ["BriefContext", "RenderedBrief", "render_brief", "word_count"]

_ET = ZoneInfo("America/New_York")
_REASON_LIMIT = 3  # the most trend reasons shown; the volatility reasons always show
_PCT_RULES = frozenset({"rv_pct", "vix_pct"})  # percentile values: 1 decimal (Q17)
_EDGE = 3  # the count of top and of bottom ranks in the rotation lists


@dataclass(frozen=True)
class BriefContext:
    brief_day: date
    snapshot: MarketSnapshot
    last_session: date  # the last complete session before the brief day (normally the data date)
    previous_regime: Regime | None = None  # the regime of the session before the data date
    previous_breadth: tuple[BreadthResult, ...] = ()
    events: tuple[MacroEvent, ...] = ()  # already in the events window, in time order
    early_closes: tuple[tuple[date, datetime], ...] = ()  # (session, close time UTC) in the window
    missed_weekdays: int = 0  # weekdays between last_session and brief_day with no session
    late: bool = False
    stale: bool = False
    missing_data_date: date | None = None


@dataclass(frozen=True)
class RenderedBrief:
    content: str
    word_count: int


def word_count(content: str) -> int:
    """The count of whitespace-separated tokens (data-model.md ``brief.word_count``)."""
    return len(content.split())


# --- number helpers (decisions Q17) -------------------------------------------------------------


def _fmt(value: float | Decimal | None, places: int) -> str:
    """Round half up after ``Decimal(repr(x))`` of a float. ``None`` gives "n/a"."""
    if value is None:
        return T["na"]
    number = value if isinstance(value, Decimal) else Decimal(repr(float(value)))
    rounded = number.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    if rounded == 0:
        rounded = abs(rounded)
    return f"{rounded:.{places}f}"


def _signed(value: float | Decimal | None, places: int) -> str:
    text = _fmt(value, places)
    return text if text.startswith(("-", "n")) else f"+{text}"


def _pct(value: float | Decimal | None) -> str:
    return _fmt(value, 1)


def _fraction_pct(value: float | Decimal | None) -> str:
    """A stored fraction as a percent with 1 decimal (decisions Q34): ``Decimal(repr(x))`` × 100,
    then half up, so 0.145 gives 14.5 (the float product 14.499999999999998 would give 14.4)."""
    if value is None:
        return T["na"]
    number = value if isinstance(value, Decimal) else Decimal(repr(float(value)))
    return _fmt(number * 100, 1)


def _cut(lines: list[str], limit: int) -> list[str]:
    """Keep ``limit`` lines or fewer. A cut list ends with ``(+N more)``."""
    if len(lines) <= limit:
        return lines
    keep = max(limit - 1, 0)
    return [*lines[:keep], T["more"].format(n=len(lines) - keep)]


_MORE_RE = re.compile(r"^\(\+(\d+) more\)$")


def _shrink(lines: list[str]) -> list[str]:
    """Drop one more line of a list. The list keeps one ``(+N more)`` line at its end."""
    match = _MORE_RE.match(lines[-1])
    body = lines[:-1] if match else lines
    dropped = (int(match.group(1)) if match else 0) + 1
    return [*body[:-1], T["more"].format(n=dropped)]


def _et_time(moment: datetime) -> str:
    return moment.astimezone(_ET).strftime("%H:%M")


# --- sections -----------------------------------------------------------------------------------


def _regime_lines(ctx: BriefContext) -> list[str]:
    regime = ctx.snapshot.regime
    if regime is None:
        return []
    lines = [
        T["regime_state"].format(
            trend=regime.trend.value, vol=regime.vol.value, start=regime.start.isoformat()
        )
    ]
    if regime.trend_pending is not None:
        lines.append(
            T["regime_pending"].format(
                kind="trend", state=regime.trend_pending.value, count=regime.trend_pending_count
            )
        )
    if regime.vol_pending is not None:
        lines.append(
            T["regime_pending"].format(
                kind="volatility", state=regime.vol_pending.value, count=regime.vol_pending_count
            )
        )
    prev = ctx.previous_regime
    if prev is None:
        lines.append(T["regime_change_unknown"])
    elif (prev.trend, prev.vol) == (regime.trend, regime.vol):
        lines.append(T["regime_change_none"])
    else:
        lines.append(
            T["regime_change"].format(
                old_trend=prev.trend.value,
                trend=regime.trend.value,
                old_vol=prev.vol.value,
                vol=regime.vol.value,
            )
        )
    vol_reasons = [r for r in regime.reasons if r.rule in _PCT_RULES]
    trend_reasons = [r for r in regime.reasons if r.rule not in _PCT_RULES][:_REASON_LIMIT]
    for reason in [*trend_reasons, *vol_reasons]:
        lines.append(
            T["regime_reason"].format(
                rule=reason.rule,
                value=_reason_value(reason.value, 1 if reason.rule in _PCT_RULES else 2),
                limit=_reason_value(reason.limit, 1 if reason.rule in _PCT_RULES else 2),
                result=T["reason_passed"] if reason.passed else T["reason_failed"],
            )
        )
    return lines


def _reason_value(value: float | str | None, places: int = 2) -> str:
    if value is None:
        return T["na"]
    if isinstance(value, str):
        return value
    return _fmt(value, places)


def _breadth_lines(ctx: BriefContext) -> list[str]:
    lines: list[str] = []
    for b in ctx.snapshot.breadth:
        lines.append(
            T["breadth_counts"].format(
                index=b.index_code,
                adv=b.advancing,
                dec=b.declining,
                unch=b.unchanged,
                change=_signed(b.net_advances, 0),
                highs=b.new_highs,
                lows=b.new_lows,
                coverage=_fraction_pct(b.coverage),
                inc=T["breadth_incomplete"] if b.incomplete else "",
            )
        )
        lines.append(
            T["breadth_pct"].format(
                index=b.index_code,
                p20=_pct(b.pct_above_20),
                p50=_pct(b.pct_above_50),
                p200=_pct(b.pct_above_200),
            )
        )
    return lines


def _rank_item(r: RotationRank) -> str:
    return T["rotation_item"].format(
        symbol=r.symbol,
        score=_fmt(r.rs_score, 2),
        rank=r.rank,
        change=_signed(r.rank_change, 0),
        quadrant=r.quadrant.value,
    )


def _rotation_lines(ctx: BriefContext) -> list[str]:
    lines: list[str] = []
    for kind in ("sector", "industry"):
        ranks = sorted((r for r in ctx.snapshot.rotation if r.group_kind == kind), key=_rank_key)
        if not ranks:
            continue
        top = ranks[:_EDGE]
        bottom = [r for r in ranks[-_EDGE:] if r not in top]
        lines.append(
            T["rotation_top"].format(kind=kind.capitalize(), items=", ".join(map(_rank_item, top)))
        )
        if bottom:
            lines.append(
                T["rotation_bottom"].format(
                    kind=kind.capitalize(), items=", ".join(map(_rank_item, bottom))
                )
            )
    return lines


def _rank_key(r: RotationRank) -> int:
    return r.rank


def _is_yield(item: str) -> bool:
    return item.startswith(("DGS", "T10Y"))


def _macro_item_line(m: MacroItem) -> str:
    if _is_yield(m.item):
        return T["macro_yield"].format(
            item=m.item,
            value=_fmt(m.value, 2),
            inv=T["macro_inverted"] if m.inverted else "",
            date=m.value_date.isoformat() if m.value_date else T["na"],
        )
    return T["macro_other"].format(
        item=m.item,
        value=_fmt(m.value, 2),
        date=m.release_date.isoformat() if m.release_date else T["na"],
    )


def _event_line(e: MacroEvent) -> str:
    time = (
        T["event_time"].format(time=_et_time(e.event_time_utc))
        if e.event_time_utc is not None
        else tpl.EVENT_TIME_UNKNOWN
    )
    delayed = f" {tpl.EVENT_DELAYED}" if e.status == "delayed" else ""
    if e.kind == "fed_meeting":
        return T["event_fed"].format(day=e.event_date.isoformat(), time=time, delayed=delayed)
    return T["event_release"].format(
        day=e.event_date.isoformat(), series=e.series_id or e.kind, time=time, delayed=delayed
    )


def _calendar_lines(ctx: BriefContext) -> list[str]:
    lines: list[str] = []
    for session, close in ctx.early_closes:
        if session == ctx.brief_day:
            lines.append(T["early_today"].format(time=_et_time(close)))
        else:
            lines.append(T["early_later"].format(day=session.isoformat(), time=_et_time(close)))
    if ctx.missed_weekdays > 0:
        lines.append(T["gap"].format(n=(ctx.brief_day - ctx.last_session).days))
    return lines


def _macro_lines(ctx: BriefContext, limit: int, *, with_items: bool = True) -> list[str]:
    """The macro section with ``limit`` lines or fewer (see the module docstring)."""
    cal = _calendar_lines(ctx)
    items = [_macro_item_line(m) for m in ctx.snapshot.macro] if with_items else []
    events = [_event_line(e) for e in ctx.events]
    rest = limit - len(cal)
    if rest <= 0:
        dropped = len(cal) - max(limit - 1, 0) + len(items) + len(events)
        if len(cal) <= limit and not items and not events:
            return cal
        keep = max(limit - 1, 0)
        return [*cal[:keep], T["more"].format(n=dropped)]
    if len(items) + len(events) <= rest:
        return [*cal, *items, *events]
    if not items or not events:
        return [*cal, *_cut(items or events, rest)]
    share_i = min(len(items), rest - rest // 2)
    share_e = min(len(events), rest - share_i)
    share_i = min(len(items), rest - share_e)
    cut_shares = [
        share for share, size in ((share_i, len(items)), (share_e, len(events))) if size > share
    ]
    if all(share >= 2 for share in cut_shares):
        return [*cal, *_cut(items, share_i), *_cut(events, share_e)]
    both = [*items, *events]
    keep = rest - 1
    return [*cal, *both[:keep], T["more"].format(n=len(both) - keep)]


def _asset_line(a: CrossAssetSignal) -> str:
    change = ""
    if a.change_by_period:
        period = min(a.change_by_period)
        value = a.change_by_period[period]
        if value is not None:
            change = T["asset_change"].format(period=period, pct=_signed(value, 1))
    fields = {
        "asset": a.asset,
        "instrument": a.instrument,
        "value": _fmt(a.value, 2),
        "trend": a.trend_state.value if a.trend_state else T["na"],
        "change": change,
    }
    key = "asset_credit" if a.asset == "credit_stress" else "asset"
    return T[key].format(**fields)


def _cross_asset_lines(ctx: BriefContext) -> list[str]:
    lines = [_asset_line(a) for a in ctx.snapshot.cross_asset]
    posture = ctx.snapshot.posture
    if posture is not None:
        votes = ", ".join(
            T["vote"].format(
                input=v.input, vote=_signed(v.vote, 0) if v.vote is not None else T["vote_none"]
            )
            for v in posture.votes
        )
        lines.append(
            T["posture"].format(result=posture.result.value, total=posture.total, votes=votes)
        )
    return lines


def _sentiment_lines(ctx: BriefContext) -> list[str]:
    s = ctx.snapshot.sentiment
    if s is None:
        return []
    lines = [
        T["sent_term"].format(state=s.term_state.value, ratio=_fmt(s.vix_ratio_30d_3m, 2)),
        T["sent_vix_pct"].format(pct=_pct(s.vix_pct)),
        T["sent_pc"].format(ratio=_fmt(s.pc_ratio, 2), ma=_fmt(s.pc_ma10, 2), pct=_pct(s.pc_pct)),
    ]
    if s.flags:
        lines.append(T["sent_flags"].format(flags=", ".join(s.flags)))
    return lines


def _all_notices(snap: MarketSnapshot) -> list[Notice]:
    """The notices of every result and of the snapshot, without duplicates (same code and text).
    The survivorship notices come first."""
    groups: list[tuple[Notice, ...]] = []
    if snap.regime is not None:
        groups.append(snap.regime.notices)
    groups.extend(b.notices for b in snap.breadth)
    groups.extend(r.notices for r in snap.rotation)
    groups.extend(c.notices for c in snap.cross_asset)
    groups.extend(m.notices for m in snap.macro)
    if snap.sentiment is not None:
        groups.append(snap.sentiment.notices)
    if snap.posture is not None:
        groups.append(snap.posture.notices)
    groups.append(snap.notices)
    seen: set[tuple[NoticeCode, str]] = set()
    notices: list[Notice] = []
    for notice in (n for group in groups for n in group):
        if (notice.code, notice.text) not in seen:
            seen.add((notice.code, notice.text))
            notices.append(notice)
    return sorted(notices, key=lambda n: n.code is not NoticeCode.SURVIVORSHIP_BIAS)


def _data_quality_lines(ctx: BriefContext) -> list[str]:
    snap = ctx.snapshot
    lines: list[str] = []
    for notice in _all_notices(snap):
        key = "dq_survivorship" if notice.code is NoticeCode.SURVIVORSHIP_BIAS else "dq_notice"
        lines.append(T[key].format(code=notice.code.value, text=notice.text))
    for key, title in tpl.SECTION_TITLES:
        if key == "data_quality":
            continue
        status = snap.sections.get(key, SectionStatus.NOT_AVAILABLE)
        if status is not SectionStatus.OK:
            lines.append(T["dq_section"].format(title=title, status=status.value))
    return lines or [T["dq_none"]]


_BUILDERS: dict[str, Callable[[BriefContext], list[str]]] = {
    "regime": _regime_lines,
    "breadth": _breadth_lines,
    "rotation": _rotation_lines,
    "cross_asset": _cross_asset_lines,
    "sentiment": _sentiment_lines,
    "data_quality": _data_quality_lines,
}


def _not_available(ctx: BriefContext, key: str, *, built: bool) -> list[str]:
    reason = ctx.snapshot.section_reasons.get(key)
    if not reason:
        reason = tpl.NOT_AVAILABLE_NO_DATA if built else tpl.NOT_AVAILABLE_NOT_BUILT
    return [tpl.NOT_AVAILABLE.format(reason=reason)]


def _section_lines(ctx: BriefContext, key: str, limit: int) -> list[str]:
    if key == "data_quality":
        return _cut(_data_quality_lines(ctx), limit)
    status = ctx.snapshot.sections.get(key)
    if status is SectionStatus.NOT_AVAILABLE:
        na = _not_available(ctx, key, built=True)
        if key == "macro":
            # The calendar lines and the events do not come from macro (FR-043).
            return [*na, *_macro_lines(ctx, limit - 1, with_items=False)]
        return na
    lines = _macro_lines(ctx, limit) if key == "macro" else _cut(_BUILDERS[key](ctx), limit)
    if not lines:
        return _not_available(ctx, key, built=status is not None)
    return lines


# --- the brief ----------------------------------------------------------------------------------


def render_brief(context: BriefContext, *, config: BriefConfig) -> RenderedBrief:
    """Render the brief. See the module docstring for the rules."""
    snap = context.snapshot
    title = T["title"].format(day=context.brief_day.isoformat())
    if context.late:
        title += T["flag_late"]
    if context.stale:
        title += T["flag_stale"]
    out = [
        title,
        T["data_line"].format(
            data_date=snap.data_date.isoformat(), run_id=snap.run_id, config=snap.config_version
        ),
    ]
    if context.stale and context.missing_data_date is not None:
        out.append(T["missing_data_date"].format(day=context.missing_data_date.isoformat()))
    limit = config.max_section_lines
    shown = {key: _section_lines(context, key, limit) for key, _ in tpl.SECTION_TITLES}

    def assemble() -> str:
        body = list(out)
        for key, heading in tpl.SECTION_TITLES:
            body.extend(["", T["heading"].format(title=heading), *shown[key]])
        body.extend(["", tpl.DISCLAIMER])
        return "\n".join(body) + "\n"

    content = assemble()
    # Over the word limit: cut Data quality first, then the other list sections (FR-040).
    order = ["data_quality", *(k for k, _ in reversed(tpl.SECTION_TITLES) if k != "data_quality")]
    for key in order:
        while word_count(content) > config.max_words and len(shown[key]) > 1:
            shown[key] = _shrink(shown[key])
            content = assemble()
    return RenderedBrief(content=content, word_count=word_count(content))
