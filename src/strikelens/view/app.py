"""Streamlit entry point of the local read-only view (contracts/view.md)."""

from __future__ import annotations

from datetime import date

import streamlit as st

from strikelens.view import context
from strikelens.view.data import Message, clock_date, default_date, read_page
from strikelens.view.model import FOOTER
from strikelens.view.pages import PAGES

# The pages that are built, in the order of the menu (rule 8). Each page task adds its name.
BUILT_PAGES = (
    "Market data",
    "Regime",
    "Breadth",
    "Rotation",
    "Macro",
    "Cross-asset and posture",
    "Sentiment",
    "Brief",
    "Runs",
)
SNAPSHOT_PAGES = (
    "Regime",
    "Breadth",
    "Rotation",
    "Macro",
    "Cross-asset and posture",
    "Sentiment",
)
DATE_KEY = "picked_date"


def _show_lines(page: str, lines: tuple[str, ...]) -> None:
    st.header(page)
    for line in lines:
        st.info(line)
    st.caption(FOOTER)


def main() -> None:
    st.set_page_config(page_title="StrikeLens", layout="wide")
    src = context.get_sources()
    page = st.sidebar.radio("Page", BUILT_PAGES)
    latest = default_date(src)
    # The session keeps the date of the owner: a rerun does not reset it (rule 1).
    if DATE_KEY not in st.session_state:
        st.session_state[DATE_KEY] = latest if isinstance(latest, date) else clock_date(src)
    picked = st.sidebar.date_input("Date", key=DATE_KEY)
    day = picked if isinstance(picked, date) else clock_date(src)
    symbol: str | None = None
    if page == "Market data":
        symbol = st.sidebar.text_input("Symbol", value=src.benchmark).strip().upper()
    version: int | None = None
    if page == "Brief":
        # 0 means the latest version.
        chosen = int(st.sidebar.number_input("Version", min_value=0, step=1, value=0))
        version = chosen or None
    if isinstance(latest, Message) and page in SNAPSHOT_PAGES:
        _show_lines(page, latest.lines)
        return
    data = read_page(src, page, day, symbol=symbol or None, version=version)
    if isinstance(data, Message):
        _show_lines(page, data.lines)
        return
    entry = PAGES[page]
    entry.render(entry.build(data))


main()
