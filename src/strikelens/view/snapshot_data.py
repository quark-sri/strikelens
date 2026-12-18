"""Data types of the snapshot pages Rotation, Macro, Cross-asset and Sentiment.

The page builders take these types. ``view/data.py`` (the one reader, rule 11) fills them
from the read API. This module has no read logic.
"""

from __future__ import annotations

from dataclasses import dataclass

from strikelens.marketintel.domain import MacroEvent, MarketSnapshot

__all__ = ["CrossAssetData", "MacroData", "RotationData", "SentimentData"]


@dataclass(frozen=True)
class RotationData:
    snapshot: MarketSnapshot


@dataclass(frozen=True)
class MacroData:
    snapshot: MarketSnapshot
    events: tuple[MacroEvent, ...]  # from the data date to 30 days later (rule 9)


@dataclass(frozen=True)
class CrossAssetData:
    snapshot: MarketSnapshot


@dataclass(frozen=True)
class SentimentData:
    snapshot: MarketSnapshot
