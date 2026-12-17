"""UT-03, UT-04, UT-05: Sans-I/O StateKernel transitions, 5 invariants, and snapshot/restore."""

from __future__ import annotations

import pytest

from resilimes.scheduling.constraints import CandidateAction
from resilimes.scheduling.state import (
    EventKind,
    FamilyQueueState,
    InvariantViolationError,
    LotCoreState,
    QTimeCoreState,
    SchedulingState,
    SimEvent,
    StateWorkspace,
    ToolCoreState,
    advance_until,
    apply_action,
    restore_state,
    snapshot_state,
    state_hash,
)
from resilimes.scheduling.types import Lifecycle, LoadLotMember


def _initial_state() -> SchedulingState:
    st = SchedulingState(
        clock_ms=0,
        seq=0,
        lots=(
            LotCoreState(
                lot_id="L1",
                family_id="F1",
                step_id="S1",
                sequence=0,
                lifecycle=Lifecycle.WAITING,
                qtime=QTimeCoreState(
                    target_step_id="S1",
                    origin_step_id="S0",
                    deadline_ms=5_000,
                    limit_ms=5_000,
                    gen=1,
                ),
            ),
            LotCoreState(
                lot_id="L2",
                family_id="F1",
                step_id="S1",
                sequence=0,
                lifecycle=Lifecycle.WAITING,
            ),
        ),
        tools=(ToolCoreState(tool_id="T1", family_id="F1"),),
        families=(
            FamilyQueueState(family_id="F1", queue=("L1", "L2"), depth=2, idle_tools=("T1",)),
        ),
        heap=(SimEvent(moment_ms=5_000, seq=1, kind=EventKind.QDEADLINE, slot="L1", gen=1),),
    )
    st.check_invariants()
    return st


def test_atomic_batch_apply_done_and_stale_qdeadline_discard() -> None:
    st0 = _initial_state()
    action = CandidateAction(
        members=(
            LoadLotMember("L1", "S1", 0, 1),
            LoadLotMember("L2", "S1", 0, 1),
        ),
        tool_id="T1",
        unit_id="MAIN",
        logical_recipe_id="RCP-A",
        starts_at_ms=1_000,
        ends_at_ms=3_000,
        family_id="F1",
    )
    st1 = apply_action(st0, action)
    assert st1.tool_by_id("T1").on_tool == ("L1", "L2")
    assert st1.family_by_id("F1").depth == 0
    assert not st1.lot_by_id("L1").qtime.is_open  # closed on target step apply

    # Advance through DONE (3000) and stale QDEADLINE (5000): L1/L2 finish cleanly, QDEADLINE ignored.
    st2, events = advance_until(st1, 6_000)
    assert [e.kind for e in events] == [EventKind.DONE, EventKind.QDEADLINE]
    assert st2.lot_by_id("L1").lifecycle == Lifecycle.FINISHED
    assert st2.lot_by_id("L2").lifecycle == Lifecycle.FINISHED
    assert st2.tool_by_id("T1").running_head is None
    assert "T1" in st2.family_by_id("F1").idle_tools


def test_down_start_interrupts_lot_discards_stale_done_and_recovers_after_rework_hold() -> None:
    st0 = _initial_state()
    action = CandidateAction(
        members=(LoadLotMember("L1", "S1", 0, 1),),
        tool_id="T1",
        unit_id="MAIN",
        logical_recipe_id="RCP-A",
        starts_at_ms=1_000,
        ends_at_ms=4_000,
        family_id="F1",
    )
    st1 = apply_action(st0, action)
    # Inject DOWN_START at 2000 and DOWN_END at 3500.
    down_start = SimEvent(moment_ms=2_000, seq=10, kind=EventKind.DOWN_START, slot="T1", gen=0)
    down_end = SimEvent(moment_ms=3_500, seq=11, kind=EventKind.DOWN_END, slot="T1", gen=0)
    st1_with_down = SchedulingState(
        clock_ms=st1.clock_ms,
        seq=11,
        lots=st1.lots,
        tools=st1.tools,
        families=st1.families,
        heap=tuple(sorted((*st1.heap, down_start, down_end))),
    )

    st2, _ = advance_until(st1_with_down, 4_500, rework_hold_ms=1_800_000)
    # Stale DONE at 4000 must be ignored; L1 stays HELD with rework_count=1 until 2000 + 1_800_000.
    assert st2.lot_by_id("L1").lifecycle == Lifecycle.HELD
    assert st2.lot_by_id("L1").rework_count == 1
    assert not st2.tool_by_id("T1").is_down

    st3, _ = advance_until(st2, 2_000 + 1_800_000, rework_hold_ms=1_800_000)
    assert st3.lot_by_id("L1").lifecycle == Lifecycle.WAITING
    assert "L1" in st3.family_by_id("F1").queue


def test_snapshot_restore_mid_run_matches_uninterrupted_run_bit_for_bit() -> None:
    st0 = _initial_state()
    action = CandidateAction(
        members=(LoadLotMember("L2", "S1", 0, 1),),
        tool_id="T1",
        unit_id="MAIN",
        logical_recipe_id="RCP-A",
        starts_at_ms=1_000,
        ends_at_ms=3_000,
        family_id="F1",
    )
    st1 = apply_action(st0, action)

    # Uninterrupted run to 10_000.
    uninterrupted, _ = advance_until(st1, 10_000, rework_hold_ms=2_000)

    # Mid-run snapshot at 4_000 -> restore -> continue to 10_000.
    mid, _ = advance_until(st1, 4_000, rework_hold_ms=2_000)
    blob = snapshot_state(mid)
    restored = restore_state(blob)
    assert state_hash(mid) == state_hash(restored)

    continued, _ = advance_until(restored, 10_000, rework_hold_ms=2_000)
    assert state_hash(continued) == state_hash(uninterrupted)
    assert continued == uninterrupted


def test_invariant_violation_raises_immediately() -> None:
    bad = SchedulingState(
        clock_ms=0,
        seq=0,
        lots=(LotCoreState("L1", "F1", "S1", 0, Lifecycle.WAITING),),
        tools=(ToolCoreState("T1", "F1"),),
        families=(FamilyQueueState("F1", queue=("L1",), depth=99),),
    )
    with pytest.raises(InvariantViolationError, match="Inv2"):
        bad.check_invariants()


def test_workspace_matches_pure_kernel_bit_for_bit_and_scales_to_fab_size() -> None:
    st0 = _initial_state()
    action = CandidateAction(
        members=(LoadLotMember("L1", "S1", 0, 1),),
        tool_id="T1",
        unit_id="MAIN",
        logical_recipe_id="RCP-A",
        starts_at_ms=1_000,
        ends_at_ms=4_000,
        family_id="F1",
    )
    down_start = SimEvent(moment_ms=2_000, seq=10, kind=EventKind.DOWN_START, slot="T1", gen=0)
    down_end = SimEvent(moment_ms=3_500, seq=11, kind=EventKind.DOWN_END, slot="T1", gen=0)

    # Pure immutable kernel path
    pure = apply_action(st0, action)
    pure = SchedulingState(
        clock_ms=pure.clock_ms,
        seq=11,
        lots=pure.lots,
        tools=pure.tools,
        families=pure.families,
        heap=tuple(sorted((*pure.heap, down_start, down_end))),
    )
    pure_end, pure_evs = advance_until(pure, 10_000, rework_hold_ms=2_000)

    # Indexed workspace path
    ws = StateWorkspace.from_state(st0)
    ws.apply(action)
    ws.push_event(down_start)
    ws.push_event(down_end)
    ws_evs = ws.advance_until(10_000, rework_hold_ms=2_000)
    ws_end = ws.to_state()

    assert ws_evs == pure_evs
    assert state_hash(ws_end) == state_hash(pure_end)
    assert ws_end == pure_end

    # Scale smoke: 2,000 lots + 1,000 tools, 1,000 dispatches + completions completes quickly.
    n_lots = 2_000
    n_tools = 1_000
    big_lots = tuple(
        LotCoreState(f"L{i}", f"F{i % 100}", "S1", 0, Lifecycle.WAITING) for i in range(n_lots)
    )
    big_tools = tuple(ToolCoreState(f"T{i}", f"F{i % 100}") for i in range(n_tools))
    big_fams = tuple(
        FamilyQueueState(
            family_id=f"F{f}",
            queue=tuple(f"L{i}" for i in range(f, n_lots, 100)),
            depth=n_lots // 100,
            idle_tools=tuple(f"T{i}" for i in range(f, n_tools, 100)),
        )
        for f in range(100)
    )
    big_ws = StateWorkspace.from_state(
        SchedulingState(clock_ms=0, seq=0, lots=big_lots, tools=big_tools, families=big_fams)
    )
    for i in range(n_tools):
        big_ws.apply(
            CandidateAction(
                members=(LoadLotMember(f"L{i}", "S1", 0, 1),),
                tool_id=f"T{i}",
                unit_id="MAIN",
                logical_recipe_id="RCP-A",
                starts_at_ms=100,
                ends_at_ms=1_000,
                family_id=f"F{i % 100}",
            )
        )
    done_evs = big_ws.advance_until(2_000)
    assert len(done_evs) == n_tools
    final = big_ws.to_state(verify_invariants=True)
    assert sum(1 for lot in final.lots if lot.lifecycle == Lifecycle.FINISHED) == n_tools
