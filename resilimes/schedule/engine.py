"""Unique scheduling entry. Rule construction, CP-SAT, and RL share this function."""

from __future__ import annotations

from resilimes.contracts.input import ScheduleInput
from resilimes.contracts.output import (
    PlanMeta,
    PlanProvenance,
    ScheduleOutput,
    UnscheduledLot,
)
from resilimes.judge.table import ConstraintTable
from resilimes.schedule.bootstrap import build_initial_state_and_table


def schedule(
    inp: ScheduleInput,
    *,
    seed: int = 0,
    table: ConstraintTable | None = None,
) -> ScheduleOutput:
    """Build a DRAFT ScheduleOutput from a cut.

    Hydrate and constraint-table load run here. Rule construction that writes
    tool_schedules / lot_plans is the next landing step; until then every lot
    is listed as unscheduled and the plan stays DRAFT.
    """
    _state, loaded = build_initial_state_and_table(inp)
    _ = table if table is not None else loaded
    unscheduled = tuple(
        UnscheduledLot(
            lot_id=lot.lot_id,
            step_id=lot.step_id,
            pass_count=1,
            reason_code="construct_not_wired",
        )
        for lot in inp.lots
    )
    return ScheduleOutput(
        meta=PlanMeta(
            schema_version="scheduling.io/v2",
            plan_id=inp.meta.snapshot_id,
            snapshot_id=inp.meta.snapshot_id,
            input_hash=inp.meta.input_hash,
            issued_at_ms=inp.meta.as_of_ms,
            valid_until_ms=inp.meta.as_of_ms + inp.meta.horizon_ms,
            status="DRAFT",
            engine_mode="rule",
        ),
        unscheduled=unscheduled,
        provenance=PlanProvenance(
            engine_mode="rule",
            seed=seed,
            notes=("rule construct is not wired; hydrate and judge table load only",),
        ),
    )
