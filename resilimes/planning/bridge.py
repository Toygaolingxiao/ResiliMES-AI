"""Bridge PlanningBaseline → Priority views (#177)."""

from __future__ import annotations

from resilimes.planning.baseline import LotBaseline, PlanningBaseline
from resilimes.priority import Priority, plan_lot_priority


def priority_from_lot_baseline(item: LotBaseline) -> Priority:
    """Same rank shape as ``plan_lot_priority`` on the underlying LotPlan fields."""
    result = plan_lot_priority(
        order_class=item.order_class,
        band=item.band,
        rank=item.rank,
        score=item.score,
        raw_slack_sec=item.raw_slack_sec,
    )
    # Value is Planning's explicit handoff; keep rank identical, enrich parts.
    parts = dict(result.parts)
    parts["value"] = item.value
    parts["due_sec"] = item.due_sec
    parts["plan_slack_sec"] = item.plan_slack_sec
    return Priority(band=result.band, rank=result.rank, parts=parts)


def priorities_from_baseline(baseline: PlanningBaseline) -> dict[str, Priority]:
    """lot_id → Priority for the whole baseline."""
    return {item.lot_id: priority_from_lot_baseline(item) for item in baseline.lots}
