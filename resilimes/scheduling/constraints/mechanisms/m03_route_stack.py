"""M03 Route precedence and flow-stack return checks."""

from __future__ import annotations

from dataclasses import dataclass

from ..protocol import CandidateAction, Evidence, Mechanism, StateView
from ..table import ConstraintRow


@dataclass(frozen=True, slots=True)
class FlowStackFrame:
    """Active rework or branch stack frame."""

    instance_id: str
    kind: str
    return_step_id: str
    subflow_complete: bool = False


@dataclass(frozen=True, slots=True)
class PrecedenceRecord:
    """Previous step completion and required transfer duration for one lot."""

    prev_end_ms: int | None
    transfer_ms: int | None
    flow_stack: tuple[FlowStackFrame, ...] = ()


def check_m03_route_stack(
    row: ConstraintRow,
    action: CandidateAction,
    state: StateView,
) -> list[Evidence]:
    params = row.param_dict()
    require_return = bool(params.get("require_return_step", True))
    evidences: list[Evidence] = []

    for member in action.members:
        rec: PrecedenceRecord | None = state.get_fact("m03_precedence", member.lot_id)
        if rec is None:
            if member.sequence > 0:
                evidences.append(
                    Evidence(
                        row_id=row.id,
                        mechanism=Mechanism.M03_ROUTE_STACK,
                        verdict="unknown",
                        instance_id=member.lot_id,
                        expected="precedence record present for sequence > 0",
                        actual="None",
                        legacy_ids=row.legacy_ids,
                    )
                )
            continue

        if member.sequence > 0:
            if rec.prev_end_ms is None or rec.transfer_ms is None:
                evidences.append(
                    Evidence(
                        row_id=row.id,
                        mechanism=Mechanism.M03_ROUTE_STACK,
                        verdict="unknown",
                        instance_id=member.lot_id,
                        expected="prev_end_ms and transfer_ms non-null",
                        actual=f"prev_end_ms={rec.prev_end_ms}, transfer_ms={rec.transfer_ms}",
                        legacy_ids=row.legacy_ids,
                    )
                )
            else:
                earliest = rec.prev_end_ms + rec.transfer_ms
                if action.starts_at_ms < earliest:
                    evidences.append(
                        Evidence(
                            row_id=row.id,
                            mechanism=Mechanism.M03_ROUTE_STACK,
                            verdict="denied",
                            instance_id=member.lot_id,
                            expected=f"starts_at_ms >= {earliest}",
                            actual=str(action.starts_at_ms),
                            legacy_ids=row.legacy_ids,
                        )
                    )

        if require_return and rec.flow_stack:
            top = rec.flow_stack[-1]
            if top.subflow_complete and member.step_id != top.return_step_id:
                evidences.append(
                    Evidence(
                        row_id=row.id,
                        mechanism=Mechanism.M03_ROUTE_STACK,
                        verdict="denied",
                        instance_id=top.instance_id,
                        expected=f"return_step_id == {top.return_step_id!r}",
                        actual=member.step_id,
                        legacy_ids=row.legacy_ids,
                    )
                )

    return evidences
