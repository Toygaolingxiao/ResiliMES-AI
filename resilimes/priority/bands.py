"""Plan-layer urgency bands (critical / behind / on_plan / ahead)."""

from __future__ import annotations

BANDS = ("critical", "behind", "on_plan", "ahead")


def band_of(raw_slack: float, score: float) -> str:
    """Map plan slack to a band name. Same rules as the planning layer."""
    if raw_slack < 0.0:
        return "critical"
    if score < 0.0:
        return "behind"
    if score >= 1.0:
        return "ahead"
    return "on_plan"


def band_index(band: str) -> int:
    """Stable sort index for a band name. Unknown bands sort last."""
    try:
        return BANDS.index(band)
    except ValueError:
        return len(BANDS)
