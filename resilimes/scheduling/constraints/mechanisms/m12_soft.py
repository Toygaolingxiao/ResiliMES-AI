"""M12 Soft priority penalty (rank displacement, tool mismatch, due-date tardiness)."""

from __future__ import annotations

from ..protocol import CandidateAction, SoftPenalty, StateView
from ..table import ConstraintRow


def evaluate_m12_soft(
    row: ConstraintRow,
    action: CandidateAction,
    state: StateView,
) -> list[SoftPenalty]:
    params = row.param_dict()
    weight = float(params["weight"])
    penalty_kind = params["penalty_kind"]
    penalties: list[SoftPenalty] = []

    if penalty_kind == "rank_displacement":
        for member in action.members:
            disp = state.get_fact("m12_rank_displacement", member.lot_id, 0.0)
            if disp > 0:
                penalties.append(
                    SoftPenalty(
                        row_id=row.id,
                        name=row.name,
                        weight=weight,
                        deviation=float(disp),
                    )
                )
    elif penalty_kind == "tool_mismatch":
        for member in action.members:
            preferred = state.get_fact("m12_preferred_tool", member.lot_id)
            if preferred is not None and preferred != action.tool_id:
                penalties.append(
                    SoftPenalty(
                        row_id=row.id,
                        name=row.name,
                        weight=weight,
                        deviation=1.0,
                    )
                )
    elif penalty_kind == "tardiness":
        for member in action.members:
            due_ms = state.get_fact("m12_due_ms", member.lot_id)
            if due_ms is not None and action.ends_at_ms > due_ms:
                tardiness_h = (action.ends_at_ms - due_ms) / 3_600_000.0
                penalties.append(
                    SoftPenalty(
                        row_id=row.id,
                        name=row.name,
                        weight=weight,
                        deviation=tardiness_h,
                    )
                )

    return penalties
