"""The sources of the view: set by a test, or built from the configuration files."""

from __future__ import annotations

import os

from strikelens.view.data import ViewSources, sources_from_config

__all__ = ["get_sources", "sources_override"]

# A test sets this. A Streamlit AppTest runs in the same process.
sources_override: ViewSources | None = None


def get_sources() -> ViewSources:
    """The sources for this process. Read-only: no store is opened here."""
    if sources_override is not None:
        return sources_override
    return sources_from_config(os.environ)
