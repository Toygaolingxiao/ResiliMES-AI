"""Unified ConstraintRegistry dispatching enabled ConstraintTable rows to mechanisms."""

from __future__ import annotations

from collections.abc import Sequence

from .mechanisms import (
    check_m02_time_window,
    check_m03_route_stack,
    check_m09_time_lag,
    evaluate_m01_group,
    evaluate_m12_soft,
)
from .protocol import (
    CandidateAction,
    Evidence,
    FeasibilityValue,
    MaskResult,
    Mechanism,
    SoftPenalty,
    StateView,
    Verdict,
)
from .table import ConstraintRow, ConstraintTable


class ConstraintRegistry:
    """Pure, stateless ConstraintEngine backed by a validated ConstraintTable."""

    def __init__(self, table: ConstraintTable) -> None:
        self._table = table
        self._enabled_rows = table.enabled_rows_sorted_by_k()

    @property
    def table(self) -> ConstraintTable:
        return self._table

    def check(
        self,
        action: CandidateAction,
        state: StateView,
        *,
        short_circuit: bool = False,
    ) -> Verdict:
        matching = [r for r in self._enabled_rows if r.scope.matches(action)]
        evidences: list[Evidence] = []
        penalties: list[SoftPenalty] = []

        # M01 rows are evaluated together so override/intersect resolution is exact.
        m01_rows = [r for r in matching if r.mechanism == Mechanism.M01_ELIGIBILITY]
        if m01_rows:
            m01_ev = evaluate_m01_group(m01_rows, action, state)
            evidences.extend(m01_ev)
            if short_circuit and any(e.verdict == "denied" for e in m01_ev):
                return Verdict(value="denied", evidence=tuple(evidences), soft_penalties=())

        for row in matching:
            if row.mechanism == Mechanism.M01_ELIGIBILITY:
                continue
            if row.mechanism == Mechanism.M12_SOFT_PRIORITY:
                penalties.extend(evaluate_m12_soft(row, action, state))
                continue

            row_ev = _dispatch_hard_row(row, action, state)
            evidences.extend(row_ev)
            if short_circuit and any(e.verdict == "denied" for e in row_ev):
                return Verdict(
                    value="denied",
                    evidence=tuple(evidences),
                    soft_penalties=tuple(penalties),
                )

        value: FeasibilityValue
        if any(e.verdict == "denied" for e in evidences):
            value = "denied"
        elif any(e.verdict == "unknown" for e in evidences):
            value = "unknown"
        else:
            value = "allowed"

        return Verdict(
            value=value,
            evidence=tuple(evidences),
            soft_penalties=tuple(penalties),
        )

    def mask(
        self,
        actions: Sequence[CandidateAction],
        state: StateView,
    ) -> MaskResult:
        verdicts = tuple(self.check(action, state, short_circuit=False) for action in actions)
        return MaskResult(
            allowed=tuple(v.value == "allowed" for v in verdicts),
            denied=tuple(v.value == "denied" for v in verdicts),
            unknown=tuple(v.value == "unknown" for v in verdicts),
            verdicts=verdicts,
        )


def _dispatch_hard_row(
    row: ConstraintRow,
    action: CandidateAction,
    state: StateView,
) -> list[Evidence]:
    if row.mechanism == Mechanism.M02_TIME_WINDOW:
        return check_m02_time_window(row, action, state)
    if row.mechanism == Mechanism.M03_ROUTE_STACK:
        return check_m03_route_stack(row, action, state)
    if row.mechanism == Mechanism.M09_TIME_LAG:
        return check_m09_time_lag(row, action, state)
    # Mechanisms outside Wave 1 minimal loop (BD-10) fail closed as unknown if enabled.
    return [
        Evidence(
            row_id=row.id,
            mechanism=row.mechanism,
            verdict="unknown",
            instance_id=None,
            expected=f"{row.mechanism.value} handler implemented",
            actual="unimplemented_mechanism",
            legacy_ids=row.legacy_ids,
        )
    ]
