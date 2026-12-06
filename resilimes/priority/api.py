"""Unified priority entry for planning and dispatch (#137 F1).

``priority(...)`` returns band + lexicographic rank + the parts that built it.
Planning and the live dispatcher both go through here so bit-level keys stay
aligned with ``tiered_key`` / ``band_of``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from resilimes.priority.bands import band_index, band_of
from resilimes.priority.tiers import class_tier, tiered_key


@dataclass(frozen=True)
class Priority:
    """Band label, sort key (smaller = more urgent), and explanatory parts."""

    band: str
    rank: tuple[float, ...]
    parts: dict[str, Any]


def priority(
    *,
    order_class: str,
    slack_sec: float,
    setup_sec: float = 0.0,
    ped: float = 0.0,
    now: float = 0.0,
    plan_band: str | None = None,
    plan_rank: float | int | None = None,
    ready_sec: float | None = None,
    lot: int | None = None,
) -> Priority:
    """Build a dispatch/plan priority from frozen inputs.

    ``now`` is accepted for the epic signature ``priority(lot, now)`` shape;
    tiered dispatch does not use wall time beyond the already-computed slack.
    When ``plan_band`` / ``plan_rank`` are set, the plan path wins and the
    tiered key is still recorded under ``parts['tiered']`` for parity checks.
    """
    del now  # signature compatibility; slack already encodes due - now - remain
    tiered = tiered_key(
        order_class=order_class,
        slack_sec=slack_sec,
        setup_sec=setup_sec,
        ped=ped,
    )
    late = slack_sec <= 0.0
    parts: dict[str, Any] = {
        "order_class": order_class,
        "class_tier": class_tier(order_class),
        "slack_sec": slack_sec,
        "setup_sec": setup_sec,
        "ped": ped,
        "late": late,
        "tiered": tiered,
    }
    if plan_band is not None and plan_rank is not None:
        band = plan_band
        rank: tuple[float, ...] = (
            float(class_tier(order_class)),
            float(band_index(plan_band)),
            float(plan_rank),
        )
        parts["plan_band"] = plan_band
        parts["plan_rank"] = float(plan_rank)
        parts["plan_score_band"] = band_of(slack_sec, float(plan_rank))
    else:
        band = "late" if late else "on_time"
        rank = tiered
        if ready_sec is not None:
            rank = (*rank, float(ready_sec))
            parts["ready_sec"] = ready_sec
        if lot is not None:
            rank = (*rank, float(lot))
            parts["lot"] = lot
    return Priority(band=band, rank=rank, parts=parts)


def plan_lot_priority(
    *,
    order_class: str,
    band: str,
    rank: int,
    score: float,
    raw_slack_sec: float,
) -> Priority:
    """Priority from one planning ``LotPlan`` row."""
    return Priority(
        band=band,
        rank=(float(rank),),
        parts={
            "order_class": order_class,
            "class_tier": class_tier(order_class),
            "band_index": band_index(band),
            "score": score,
            "raw_slack_sec": raw_slack_sec,
            "derived_band": band_of(raw_slack_sec, score),
        },
    )
