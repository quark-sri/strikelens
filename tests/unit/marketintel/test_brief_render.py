"""Brief renderer (tasks T034; features/brief.feature, TC-080 to TC-084)."""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from strikelens.config.marketintel import BriefConfig
from strikelens.marketintel.brief.render import BriefContext, render_brief, word_count
from strikelens.marketintel.domain import (
    BreadthResult,
    CrossAssetSignal,
    MacroEvent,
    MacroItem,
    MarketSnapshot,
    Notice,
    NoticeCode,
    PostureResult,
    PostureValue,
    Quadrant,
    Reason,
    Regime,
    RotationRank,
    SectionStatus,
    SentimentReading,
    TermState,
    TrendState,
    VolState,
    Vote,
)

CONFIG = BriefConfig()
DATA_DATE = date(2026, 3, 9)
BRIEF_DAY = date(2026, 3, 10)
CREATED = datetime(2026, 3, 9, 22, 0, tzinfo=UTC)
HEADINGS = [
    "Regime",
    "Breadth",
    "Sector and industry rotation",
    "Macro and events",
    "Cross-asset and risk posture",
    "Sentiment",
    "Data quality",
]
OPTIONAL = ["rotation", "macro", "cross_asset", "sentiment"]


def _regime(reasons: tuple[Reason, ...] = ()) -> Regime:
    return Regime(
        reasons=reasons,
        data_date=DATA_DATE,
        trend=TrendState.UPTREND,
        vol=VolState.NORMAL,
        trend_pending=None,
        trend_pending_count=0,
        vol_pending=None,
        vol_pending_count=0,
        start=date(2026, 1, 5),
        stale=False,
    )


SURVIVORSHIP = Notice(code=NoticeCode.SURVIVORSHIP_BIAS, text="Index members are current.")


def _breadth(index: str = "SP500", pct_above_200: float = 61.25) -> BreadthResult:
    # The analysis job puts the survivorship notice on each breadth result, not on the snapshot.
    return BreadthResult(
        notices=(SURVIVORSHIP,),
        data_date=DATA_DATE,
        index_code=index,  # type: ignore[arg-type]
        members=500,
        covered=495,
        coverage=0.99,
        advancing=300,
        declining=180,
        unchanged=15,
        left_out_no_prev=0,
        net_advances=120,
        ad_line=5120,
        pct_above_20=55.0,
        pct_above_50=58.5,
        pct_above_200=pct_above_200,
        left_out_20=0,
        left_out_50=0,
        left_out_200=0,
        new_highs=20,
        new_lows=5,
        left_out_52w=0,
        incomplete=False,
    )


def _rank(kind: str, symbol: str, rank: int, score: float = 1.0234) -> RotationRank:
    return RotationRank(
        data_date=DATA_DATE,
        group_kind=kind,  # type: ignore[arg-type]
        symbol=symbol,
        rs_by_period={20: score},
        weights_used={20: 1.0},
        periods_left_out=(),
        rs_score=score,
        rs_momentum=0.5,
        rank=rank,
        rank_change=1,
        quadrant=Quadrant.LEADING,
    )


def _macro(item: str, value: str, value_date: date = date(2026, 3, 6)) -> MacroItem:
    return MacroItem(
        data_date=DATA_DATE,
        item=item,
        value=Decimal(value),
        value_date=value_date,
        release_date=value_date,
        change=Decimal("0.02"),
        inverted=False,
        inverted_sessions=0,
        below_zero_count=0,
    )


def _asset(asset: str, instrument: str) -> CrossAssetSignal:
    return CrossAssetSignal(
        data_date=DATA_DATE,
        asset=asset,  # type: ignore[arg-type]
        instrument=instrument,
        value=Decimal("100.5"),
        trend_state=TrendState.UPTREND,
        change_by_period={20: 1.5},
        value_date=DATA_DATE,
    )


def _sentiment(ratio: float = 0.909091) -> SentimentReading:
    return SentimentReading(
        data_date=DATA_DATE,
        vix_9d=Decimal("14"),
        vix_30d=Decimal("16"),
        vix_3m=Decimal("17.6"),
        vix_6m=Decimal("18"),
        term_state=TermState.CONTANGO,
        vix_ratio_30d_3m=ratio,
        vix_pct=40.0,
        pc_ratio=Decimal("0.85"),
        pc_ma10=0.9,
        pc_pct=45.0,
        flags=(),
    )


def _event(n: int) -> MacroEvent:
    return MacroEvent(
        event_id=f"ev{n}",
        kind="release",
        series_id=f"SER{n}",
        event_date=BRIEF_DAY + timedelta(days=n % 5),
        event_time_utc=datetime(2026, 3, 10, 12, 30, tzinfo=UTC) + timedelta(days=n % 5),
        scheduled=True,
        status="scheduled",
        source="fred",
        retrieved_at=CREATED,
    )


def _snapshot(
    *,
    full: bool,
    pct_above_200: float = 61.25,
    dgs10: str = "4.1",
    ratio: float = 0.909091,
    xlk_score: float = 1.0234,
    macro_items: tuple[MacroItem, ...] | None = None,
    regime: Regime | None = None,
) -> MarketSnapshot:
    status = {"regime": SectionStatus.OK, "breadth": SectionStatus.OK}
    reasons: dict[str, str] = {}
    rotation: tuple[RotationRank, ...] = ()
    macro: tuple[MacroItem, ...] = ()
    cross: tuple[CrossAssetSignal, ...] = ()
    sentiment = None
    posture = None
    if full:
        syms = ["XLK", "XLE", "XLF", "XLV", "XLY", "XLP", "XLI", "XLU", "XLB", "XLRE", "XLC"]
        rotation = tuple(
            _rank("sector", s, i + 1, xlk_score if s == "XLK" else 0.9 + i / 100)
            for i, s in enumerate(syms)
        ) + tuple(_rank("industry", f"IND{i}", i + 1) for i in range(11))
        macro = macro_items or (
            _macro("DGS10", dgs10),
            _macro("DGS2", "3.9"),
            _macro("T10Y2Y", "0.2"),
        )
        cross = tuple(
            _asset(a, i)
            for a, i in [
                ("dollar", "UUP"),
                ("bonds", "TLT"),
                ("gold", "GLD"),
                ("oil", "USO"),
                ("credit_stress", "HYG/IEF"),
            ]
        )
        sentiment = _sentiment(ratio)
        posture = PostureResult(
            data_date=DATA_DATE,
            result=PostureValue.RISK_ON,
            total=3,
            votes=tuple(Vote(input=f"in{i}", value=1.0, vote=1) for i in range(6)),
        )
        for key in OPTIONAL:
            status[key] = SectionStatus.OK
    else:
        for key in OPTIONAL:
            status[key] = SectionStatus.NOT_AVAILABLE
            reasons[key] = "not built yet"
    return MarketSnapshot(
        data_date=DATA_DATE,
        config_version="cfg1",
        revision=1,
        run_id="01JRUN",
        created_at=CREATED,
        usable_from=CREATED,
        source_as_of=CREATED,
        regime=regime or _regime(),
        breadth=(_breadth("SP500", pct_above_200), _breadth("NDX"), _breadth("R1000")),
        rotation=rotation,
        cross_asset=cross,
        macro=macro,
        sentiment=sentiment,
        posture=posture,
        sections=status,
        notices=(),
        section_reasons=reasons,
    )


def _render(snapshot: MarketSnapshot, **kwargs: object) -> str:
    day = kwargs.pop("brief_day", BRIEF_DAY)
    last = kwargs.pop("last_session", DATA_DATE)
    context = BriefContext(
        brief_day=day,  # type: ignore[arg-type]
        snapshot=snapshot,
        last_session=last,  # type: ignore[arg-type]
        **kwargs,  # type: ignore[arg-type]
    )
    return render_brief(context, config=CONFIG).content


def _sections(content: str) -> dict[str, list[str]]:
    """The non-empty lines under each ``## `` heading (the last section stops at the disclaimer)."""
    result: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in content.splitlines():
        if line.startswith("## "):
            current = result.setdefault(line[3:].strip(), [])
        elif current is not None and line.strip() and line.strip() != "Not investment advice.":
            current.append(line)
    return result


@pytest.mark.tc("TC-080")
def test_header_sections_and_disclaimer() -> None:
    content = _render(_snapshot(full=True))
    lines = content.splitlines()
    header = " ".join(lines[:3])
    assert "Data date: 2026-03-09" in header
    assert "Run: 01JRUN" in header
    assert "Config: cfg1" in header
    headings = [ln[3:].strip() for ln in lines if ln.startswith("## ")]
    assert headings == HEADINGS
    assert lines[-1] == "Not investment advice."


@pytest.mark.tc("TC-081")
def test_p1_snapshot_shows_not_available_sections() -> None:
    sections = _sections(_render(_snapshot(full=False)))
    names = {
        "Sector and industry rotation": "rotation",
        "Macro and events": "macro",
        "Cross-asset and risk posture": "cross_asset",
        "Sentiment": "sentiment",
    }
    for heading in names:
        assert len(sections[heading]) == 1
        assert sections[heading][0].startswith("Not available: ")
    for heading in ("Regime", "Breadth", "Data quality"):
        assert sections[heading]
        assert not any(ln.startswith("Not available: ") for ln in sections[heading])


@pytest.mark.tc("TC-082")
def test_largest_snapshot_stays_inside_limits() -> None:
    events = tuple(_event(n) for n in range(14))
    content = _render(_snapshot(full=True), events=events)
    sections = _sections(content)
    assert list(sections) == HEADINGS
    for heading, lines in sections.items():
        assert len(lines) <= CONFIG.max_section_lines, heading
    macro = sections["Macro and events"]
    assert "(+8 more)" in macro
    event_lines = [ln for ln in macro if re.search(r"SER\d+", ln)]
    assert len(event_lines) == 6
    assert word_count(content) <= CONFIG.max_words


@pytest.mark.tc("TC-083")
def test_numbers_match_the_snapshot() -> None:
    content = _render(_snapshot(full=True, pct_above_200=61.25, dgs10="4.1", ratio=0.909091))
    assert "61.3% above 200-session average" in content
    assert "XLK 1.02" in content
    assert "DGS10 4.10% (2026-03-06)" in content
    assert "VIX 30D/3M 0.91" in content


@pytest.mark.tc("TC-084")
@pytest.mark.parametrize(
    ("day", "last", "missed", "early", "text"),
    [
        (
            date(2026, 11, 27),
            date(2026, 11, 25),
            0,
            ((date(2026, 11, 27), datetime(2026, 11, 27, 18, 0, tzinfo=UTC)),),
            "Early close today: 13:00 ET",
        ),
        (
            date(2026, 11, 23),
            date(2026, 11, 20),
            0,
            ((date(2026, 11, 27), datetime(2026, 11, 27, 18, 0, tzinfo=UTC)),),
            "Early close 2026-11-27: 13:00 ET",
        ),
        (date(2026, 1, 20), date(2026, 1, 16), 1, (), "4 days since the last session"),
    ],
)
def test_early_close_and_gap_lines(
    day: date,
    last: date,
    missed: int,
    early: tuple[tuple[date, datetime], ...],
    text: str,
) -> None:
    content = _render(
        _snapshot(full=True),
        brief_day=day,
        last_session=last,
        missed_weekdays=missed,
        early_closes=early,
    )
    assert text in _sections(content)["Macro and events"]
    assert any(text in ln for ln in _sections(content)["Macro and events"])


@pytest.mark.tc("support")
@pytest.mark.parametrize(
    ("fraction", "text"),
    [(0.946, "94.6"), (0.145, "14.5"), (0.1487, "14.9"), (0.95, "95.0")],
)
def test_a_stored_fraction_shows_as_a_percent_rounded_half_up(fraction: float, text: str) -> None:
    """Decisions Q34: the stored fraction times 100, half up. 0.145 is a tie: the float product
    14.499999999999998 would give 14.4."""
    from strikelens.marketintel.brief.render import _fraction_pct

    assert _fraction_pct(fraction) == text


DEFAULT_MACRO_IDS = [
    *("DGS3MO", "DGS2", "DGS10", "DFF", "CPIAUCSL", "CPILFESL", "PCEPILFE"),
    *("DCOILWTICO", "DTWEXBGS", "VIXCLS"),
]


def _default_macro_items() -> tuple[MacroItem, ...]:
    """The 10 default series and the 2 default spreads (12 items)."""
    ids = [*DEFAULT_MACRO_IDS, "T10Y2Y", "T10Y3M"]
    return tuple(_macro(i, "1.5") for i in ids)


@pytest.mark.tc("TC-082")
def test_macro_section_keeps_the_line_limit_with_default_items_and_events() -> None:
    early = ((BRIEF_DAY, datetime(2026, 3, 10, 18, 0, tzinfo=UTC)),)
    content = _render(
        _snapshot(full=True, macro_items=_default_macro_items()),
        events=tuple(_event(n) for n in range(14)),
        early_closes=early,
    )
    macro = _sections(content)["Macro and events"]
    assert len(macro) <= CONFIG.max_section_lines
    assert macro[0] == "Early close today: 14:00 ET"
    assert len([ln for ln in macro if re.fullmatch(r"\(\+\d+ more\)", ln)]) == 2
    assert any(ln.startswith("DGS3MO") for ln in macro)
    assert any("SER0" in ln for ln in macro)


@pytest.mark.tc("TC-082")
def test_no_more_line_when_items_and_calendar_fill_the_section() -> None:
    items = tuple(_macro(f"DGS{i}", "1.5") for i in range(9))
    content = _render(
        _snapshot(full=True, macro_items=items),
        events=tuple(_event(n) for n in range(3)),
        early_closes=((BRIEF_DAY, datetime(2026, 3, 10, 18, 0, tzinfo=UTC)),),
    )
    macro = _sections(content)["Macro and events"]
    assert len(macro) <= CONFIG.max_section_lines
    assert len([ln for ln in macro if "more)" in ln]) == 1


@pytest.mark.tc("TC-084")
def test_calendar_lines_and_events_show_when_macro_is_not_available() -> None:
    snap = _snapshot(full=True)
    snap = replace(
        snap,
        macro=(),
        sections={**snap.sections, "macro": SectionStatus.NOT_AVAILABLE},
        section_reasons={"macro": "FRED outage"},
    )
    content = _render(
        snap,
        brief_day=date(2026, 1, 20),
        last_session=date(2026, 1, 16),
        missed_weekdays=1,
        early_closes=((date(2026, 1, 20), datetime(2026, 1, 20, 18, 0, tzinfo=UTC)),),
        events=(_event(0),),
    )
    macro = _sections(content)["Macro and events"]
    assert macro[0] == "Not available: FRED outage"
    assert "Early close today: 13:00 ET" in macro
    assert "4 days since the last session" in macro
    assert any("SER0" in ln for ln in macro)


@pytest.mark.tc("TC-082")
def test_survivorship_warning_from_breadth_results_shows_once() -> None:
    content = _render(_snapshot(full=True))
    dq = _sections(content)["Data quality"]
    assert dq == ["Survivorship warning: Index members are current."]


@pytest.mark.tc("TC-082")
def test_notices_of_all_results_and_snapshot_show_without_duplicates() -> None:
    snap = _snapshot(full=True)
    stale = Notice(code=NoticeCode.STALE_DATA, text="Old data.")
    snap = replace(
        snap,
        regime=replace(snap.regime, notices=(stale,)),  # type: ignore[type-var]
        notices=(stale, Notice(code=NoticeCode.QUARANTINED_GAP, text="Gap.")),
    )
    dq = _sections(_render(snap))["Data quality"]
    assert dq[0].startswith("Survivorship warning")
    assert sum("STALE_DATA" in ln or "stale_data" in ln.lower() for ln in dq) == 1
    assert len(dq) == 3


@pytest.mark.tc("TC-082")
def test_data_quality_lists_absent_sections_as_not_available() -> None:
    snap = replace(_snapshot(full=True), sections={"regime": SectionStatus.OK})
    dq = _sections(_render(snap))["Data quality"]
    for title in ("Breadth", "Sector and industry rotation", "Macro and events", "Sentiment"):
        assert f"{title}: not_available" in dq
    assert not any(ln.startswith("Regime:") for ln in dq)


@pytest.mark.tc("TC-083")
def test_regime_shows_trend_and_volatility_reasons_with_one_decimal() -> None:
    reasons = (
        Reason(rule="close_above_sma200", value=5100.5, limit=4900.25, passed=True),
        Reason(rule="sma50_above_sma200", value=5000.0, limit=4900.25, passed=True),
        Reason(rule="sma200_rising", value=0.5, limit=0, passed=True),
        Reason(rule="rv_pct", value=45.25, limit="[30, 70] -> normal", passed=True),
        Reason(rule="vix_pct", value=38.75, limit="[30, 70] -> normal", passed=True),
    )
    regime = _sections(_render(_snapshot(full=True, regime=_regime(reasons))))["Regime"]
    text = "\n".join(regime)
    assert "Reason: rv_pct 45.3 vs" in text
    assert "Reason: vix_pct 38.8 vs" in text
    assert "Reason: close_above_sma200 5100.50 vs 4900.25" in text
    assert len(regime) <= CONFIG.max_section_lines


@pytest.mark.tc("TC-082")
def test_worst_case_notice_texts_stay_inside_the_word_limit() -> None:
    notices = tuple(
        Notice(code=NoticeCode.STALE_DATA, text=" ".join(f"w{n}x{i}" for i in range(90)))
        for n in range(12)
    )
    snap = replace(_snapshot(full=True), notices=notices)
    content = _render(snap, events=tuple(_event(n) for n in range(14)))
    assert word_count(content) <= CONFIG.max_words
    dq = _sections(content)["Data quality"]
    assert re.fullmatch(r"\(\+\d+ more\)", dq[-1])
    assert len(dq) <= CONFIG.max_section_lines
