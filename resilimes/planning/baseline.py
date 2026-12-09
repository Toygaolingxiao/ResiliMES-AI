"""Frozen PlanningBaseline: due + value coarse plan for Priority (#177 / #176).

Built from ``smt.planning.PlanningOutput`` without changing plan math. The
baseline is the only Planning→Priority handoff object this package defines.
"""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from typing import Any

from resilimes.explain.schema import canonical_json
from resilimes.kernel.score import lot_value


@dataclass(frozen=True)
class LotBaseline:
    """One lot's due/value planning view (machine-readable, replayable)."""

    lot_id: str
    route_id: str
    order_class: str
    value: float
    tier: int
    released: bool
    ready_sec: float
    due_sec: float
    step: int
    remaining_raw_sec: float
    raw_slack_sec: float
    plan_slack_sec: float
    score: float
    band: str
    rank: int
    qtime_windows: int
    qtime_at_risk: int
    steps: tuple[int, ...]
    step_due: tuple[float, ...]

    def public(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PlanningBaseline:
    """Whole-plan baseline handed to Priority (and readable by Scheduling)."""

    scenario_id: str
    as_of: float
    plan_seq: int
    lots: tuple[LotBaseline, ...]
    content_hash: str

    def lot(self, lot_id: str) -> LotBaseline:
        for item in self.lots:
            if item.lot_id == lot_id:
                return item
        raise KeyError(lot_id)

    def find(self, lot_id: str) -> LotBaseline | None:
        for item in self.lots:
            if item.lot_id == lot_id:
                return item
        return None

    def public(self) -> dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "as_of": self.as_of,
            "plan_seq": self.plan_seq,
            "content_hash": self.content_hash,
            "lots": [item.public() for item in self.lots],
        }


def _hash_payload(payload: dict[str, Any]) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def lot_baseline_from_plan(
    item: Any,
    *,
    margin_tier: str = "unpriced",
) -> LotBaseline:
    """Map one ``LotPlan`` to ``LotBaseline``. Value is explanatory, not a new sort key."""
    return LotBaseline(
        lot_id=item.lot_id,
        route_id=item.route_id,
        order_class=item.order_class,
        value=lot_value(item.order_class, margin_tier),
        tier=item.tier,
        released=item.released,
        ready_sec=item.ready_sec,
        due_sec=item.due_sec,
        step=item.step,
        remaining_raw_sec=item.remaining_raw_sec,
        raw_slack_sec=item.raw_slack_sec,
        plan_slack_sec=item.plan_slack_sec,
        score=item.score,
        band=item.band,
        rank=item.rank,
        qtime_windows=item.qtime_windows,
        qtime_at_risk=item.qtime_at_risk,
        steps=tuple(item.steps),
        step_due=tuple(item.step_due),
    )


def from_planning_output(
    output: Any,
    *,
    plan_seq: int = 0,
    margin_tier: str = "unpriced",
) -> PlanningBaseline:
    """Freeze a ``PlanningOutput`` into a hashed baseline (behaviour-identical fields)."""
    lots = tuple(lot_baseline_from_plan(item, margin_tier=margin_tier) for item in output.lots)
    draft = {
        "scenario_id": output.scenario_id,
        "as_of": output.now,
        "plan_seq": plan_seq,
        "lots": [asdict(item) for item in lots],
    }
    return PlanningBaseline(
        scenario_id=output.scenario_id,
        as_of=output.now,
        plan_seq=plan_seq,
        lots=lots,
        content_hash=_hash_payload(draft),
    )
