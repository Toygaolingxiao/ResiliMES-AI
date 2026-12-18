"""BD-11 Migration Step 1: judge <-> state full fact surface wiring (zero unknown)."""

from __future__ import annotations

from resilimes.scheduling.constraints import (
    CandidateAction,
    ConstraintRegistry,
    ConstraintRow,
    Mechanism,
    PackMeta,
    SourceLayer,
    validate_and_build_table,
)
from resilimes.scheduling.constraints.mechanisms.m02_time_window import TimeWindowRecord
from resilimes.scheduling.constraints.mechanisms.m03_route_stack import PrecedenceRecord
from resilimes.scheduling.constraints.mechanisms.m09_time_lag import TimeLagWindowRecord
from resilimes.scheduling.state import (
    FactEntry,
    FamilyQueueState,
    LotCoreState,
    SchedulingState,
    StateWorkspace,
    ToolCoreState,
)
from resilimes.scheduling.types import KVPair, Lifecycle, LoadLotMember


def test_judge_wired_to_real_state_and_workspace_runs_all_four_mechanisms_without_unknown() -> None:
    rows = [
        ConstraintRow(
            id="m01.cand",
            mechanism=Mechanism.M01_ELIGIBILITY,
            name="Candidate tools",
            source_layer=SourceLayer.STANDARD,
            hardness="hard",
            enabled=True,
            params=(KVPair("kind", "allow_tools"), KVPair("source_key", "cand_L1_S2")),
        ),
        ConstraintRow(
            id="m02.rel",
            mechanism=Mechanism.M02_TIME_WINDOW,
            name="Lot ready",
            source_layer=SourceLayer.STANDARD,
            hardness="hard",
            enabled=True,
            params=(
                KVPair("semantics", "earliest_start"),
                KVPair("earliest_key", "earliest_start"),
            ),
        ),
        ConstraintRow(
            id="m02.pm",
            mechanism=Mechanism.M02_TIME_WINDOW,
            name="Tool PM",
            source_layer=SourceLayer.STANDARD,
            hardness="hard",
            enabled=True,
            params=(KVPair("semantics", "no_overlap_window"), KVPair("window_source_key", "pm")),
        ),
        ConstraintRow(
            id="m03.prec",
            mechanism=Mechanism.M03_ROUTE_STACK,
            name="Route precedence",
            source_layer=SourceLayer.STANDARD,
            hardness="hard",
            enabled=True,
        ),
        ConstraintRow(
            id="m09.qt",
            mechanism=Mechanism.M09_TIME_LAG,
            name="Q-time max",
            source_layer=SourceLayer.SEMI_GENERIC,
            hardness="hard",
            enabled=True,
            params=(KVPair("direction", "max"), KVPair("window_source_key", "m09_windows")),
        ),
        ConstraintRow(
            id="m12.due",
            mechanism=Mechanism.M12_SOFT_PRIORITY,
            name="Due tardiness",
            source_layer=SourceLayer.STANDARD,
            hardness="soft",
            enabled=True,
            params=(KVPair("weight", 1.5), KVPair("penalty_kind", "tardiness")),
        ),
    ]
    engine = ConstraintRegistry(validate_and_build_table(rows, PackMeta("wire-v1")))

    state = SchedulingState(
        clock_ms=1_000,
        seq=0,
        lots=(
            LotCoreState(
                lot_id="L1",
                family_id="F1",
                step_id="S2",
                sequence=1,
                lifecycle=Lifecycle.WAITING,
                ready_ms=1_000,
                due_ms=2_000,
            ),
        ),
        tools=(ToolCoreState(tool_id="T1", family_id="F1"),),
        families=(FamilyQueueState(family_id="F1", queue=("L1",), depth=1, idle_tools=("T1",)),),
        facts=(
            FactEntry("m01_allow_tools", "cand_L1_S2", ("T1",)),
            FactEntry("pm", "T1", (TimeWindowRecord("PM-1", 5_000, 6_000),)),
            FactEntry("m03_precedence", "L1", PrecedenceRecord(prev_end_ms=900, transfer_ms=100)),
            FactEntry(
                "m09_windows",
                "L1",
                (TimeLagWindowRecord("QT-1", "S2", opened_at_ms=500, limit_ms=1_000),),
            ),
        ),
    )
    ws = StateWorkspace.from_state(state)

    action_ok = CandidateAction(
        members=(LoadLotMember("L1", "S2", 1, 1),),
        tool_id="T1",
        unit_id="MAIN",
        logical_recipe_id="R1",
        starts_at_ms=1_500,
        ends_at_ms=2_500,
        family_id="F1",
    )
    v_state = engine.check(action_ok, state)
    v_ws = engine.check(action_ok, ws)
    assert v_state == v_ws
    assert v_state.value == "allowed"
    assert len(v_state.soft_penalties) == 1

    # Exceeding Q-time deadline (1501 - 500 = 1001 > 1000) -> denied identically on both.
    action_late = CandidateAction(
        members=(LoadLotMember("L1", "S2", 1, 1),),
        tool_id="T1",
        unit_id="MAIN",
        logical_recipe_id="R1",
        starts_at_ms=1_501,
        ends_at_ms=2_500,
        family_id="F1",
    )
    assert engine.check(action_late, state).value == "denied"
    assert engine.check(action_late, ws).value == "denied"
