"""Fixed texts of the brief (contracts/brief.md; research R12: no template engine).

Each text is a plain string. ``render.py`` fills the fields with ``str.format``.
"""

from __future__ import annotations

__all__ = [
    "DISCLAIMER",
    "EVENT_DELAYED",
    "EVENT_TIME_UNKNOWN",
    "NOT_AVAILABLE",
    "NOT_AVAILABLE_NOT_BUILT",
    "NOT_AVAILABLE_NO_DATA",
    "SECTION_TITLES",
    "T",
]

DISCLAIMER = "Not investment advice."

# Section key -> heading text, in brief order.
SECTION_TITLES: tuple[tuple[str, str], ...] = (
    ("regime", "Regime"),
    ("breadth", "Breadth"),
    ("rotation", "Sector and industry rotation"),
    ("macro", "Macro and events"),
    ("cross_asset", "Cross-asset and risk posture"),
    ("sentiment", "Sentiment"),
    ("data_quality", "Data quality"),
)

NOT_AVAILABLE = "Not available: {reason}"
NOT_AVAILABLE_NOT_BUILT = "not built yet"
NOT_AVAILABLE_NO_DATA = "no data for this section"

EVENT_TIME_UNKNOWN = "time not known"
EVENT_DELAYED = "delayed"

# Line formats, by name.
T: dict[str, str] = {
    "title": "# Market brief — {day}",
    "flag_late": " [LATE]",
    "flag_stale": " [STALE]",
    "data_line": "Data date: {data_date} · Run: {run_id} · Config: {config}",
    "missing_data_date": "Missing data date: {day}",
    "heading": "## {title}",
    "more": "(+{n} more)",
    # Regime
    "regime_state": "Trend: {trend} · Volatility: {vol} · Since {start}",
    "regime_pending": "Pending: {kind} {state} ({count} sessions)",
    "regime_change_none": "Change from previous session: none",
    "regime_change_unknown": "Change from previous session: not known",
    "regime_change": "Change from previous session: trend {old_trend} -> {trend}, "
    "volatility {old_vol} -> {vol}",
    "regime_reason": "Reason: {rule} {value} vs {limit} ({result})",
    "reason_passed": "passed",
    "reason_failed": "failed",
    # Breadth
    "breadth_counts": "{index}: {adv} advancing, {dec} declining, {unch} unchanged · "
    "A-D line change {change} · new highs {highs}, new lows {lows} · coverage {coverage}%{inc}",
    "breadth_incomplete": " · incomplete",
    "breadth_pct": "{index}: {p20}% above 20-session average · {p50}% above 50-session average · "
    "{p200}% above 200-session average",
    # Rotation
    "rotation_top": "{kind} top: {items}",
    "rotation_bottom": "{kind} bottom: {items}",
    "rotation_item": "{symbol} {score} (rank {rank}, change {change}, {quadrant})",
    # Macro and events
    "macro_yield": "{item} {value}%{inv} ({date})",
    "macro_other": "{item} {value} (released {date})",
    "macro_inverted": " inverted",
    "event_release": "{day} {series} {time}{delayed}",
    "event_fed": "{day} FOMC {time}{delayed}",
    "event_time": "{time} ET",
    "early_today": "Early close today: {time} ET",
    "early_later": "Early close {day}: {time} ET",
    "gap": "{n} days since the last session",
    # Cross-asset and posture
    "asset": "{asset} {instrument} {value} {trend}{change}",
    "asset_credit": "Credit-stress ratio {instrument} {value} {trend}{change}",
    "asset_change": ", {period}-session change {pct}%",
    "posture": "Posture: {result} (total {total}) · votes: {votes}",
    "vote": "{input} {vote}",
    "vote_none": "no vote",
    # Sentiment
    "sent_term": "Term structure: {state} · VIX 30D/3M {ratio}",
    "sent_vix_pct": "VIX percentile {pct}",
    "sent_pc": "Put/call {ratio} · 10-day average {ma} · percentile {pct}",
    "sent_flags": "Flags: {flags}",
    # Data quality
    "dq_section": "{title}: {status}",
    "dq_notice": "{code}: {text}",
    "dq_survivorship": "Survivorship warning: {text}",
    "dq_none": "No data quality issues.",
    "na": "n/a",
}
