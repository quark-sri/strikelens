"""Streamlit entry point of the local read-only view (contracts/view.md)."""

from __future__ import annotations

from datetime import date

import streamlit as st

from strikelens.view import context
from strikelens.view.data import Message, default_date, read_page
from strikelens.view.model import FOOTER
from strikelens.view.pages import PAGES

# The pages that are built, in the order of the menu (rule 8). Each page task adds its name.
BUILT_PAGES = ("Market data", "Regime", "Breadth", "Runs")


def main() -> None:
    st.set_page_config(page_title="StrikeLens", layout="wide")
    src = context.get_sources()
    page = st.sidebar.radio("Page", BUILT_PAGES)
    picked = st.sidebar.date_input("Date", value=default_date(src))
    day = picked if isinstance(picked, date) else None
    if day is None:
        st.info("no snapshot yet")
        st.caption(FOOTER)
        return
    data = read_page(src, page, day)
    if isinstance(data, Message):
        st.header(page)
        for line in data.lines:
            st.info(line)
        st.caption(FOOTER)
        return
    entry = PAGES[page]
    entry.render(entry.build(data))


main()
