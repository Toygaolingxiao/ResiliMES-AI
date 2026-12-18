"""BD-11 Migration Step 2: Real SMT2020 raw data -> L1 dataplat ScheduleInput -> L2 judge/state."""

from __future__ import annotations

import pytest

from resilimes.scheduling.adapters import build_smt2020_schedule_input
from resilimes.scheduling.constraints import CandidateAction, ConstraintRegistry
from resilimes.scheduling.cut import (
    CutConfig,
    CutValidationError,
    build_initial_state_and_table,
    build_schedule_input,
)
from resilimes.scheduling.state import StateWorkspace
from resilimes.scheduling.types import E10State, Lifecycle, LoadLotMember
from resilimes.scheduling.types.input import LotCutEntry, ToolCutEntry


def test_smt2020_raw_data_builds_reconciled_deterministic_schedule_input_and_wires_to_l2() -> None:
    inp1 = build_smt2020_schedule_input(as_of_ms=0, horizon_ms=86_400_000)
    inp2 = build_smt2020_schedule_input(as_of_ms=0, horizon_ms=86_400_000)

    # Verified real SMT2020 extract counts (106 families, 1,313 tools, 2,156 initial WIP lots).
    assert inp1.meta.schema_version == "scheduling.io/v2"
    assert inp1.meta.source_kind == "smt2020_synthetic"
    assert inp1.meta.family_count == 106
    assert inp1.meta.tool_count == 1313
    assert inp1.meta.lot_count == 2156
    assert inp1.meta.total_wafers == 2156 * 25
    assert len(inp1.setup_edges) == 177
    assert inp1.meta.input_hash == inp2.meta.input_hash
    assert inp1.meta.input_hash.startswith("sha256:")

    # Every lot has a non-empty L1-resolved candidate tool list (REQ-F-27).
    assert all(len(lot.candidate_tool_ids) >= 1 for lot in inp1.lots)
    # 433 real snapshot lots carry inherited open CQT windows at t=0.
    assert sum(1 for lot in inp1.lots if lot.open_qtime_windows) == 433

    # Over a 7-day horizon, SMT2020 PM calendars (earliest first start at 153.6h) expand onto 67 tools.
    inp_7d = build_smt2020_schedule_input(as_of_ms=0, horizon_ms=7 * 86_400_000)
    assert sum(1 for t in inp_7d.tools if t.unavailable_windows) == 67

    # Wire real 2,156-lot ScheduleInput directly into L2 SchedulingState + StateWorkspace + Judge.
    state, table = build_initial_state_and_table(inp1)
    ws = StateWorkspace.from_state(state)
    engine = ConstraintRegistry(table)

    # Evaluate a sample of 200 real lots across families on their first candidate tool: ZERO unknown!
    unknown_count = 0
    allowed_count = 0
    for lot in inp1.lots[:200]:
        action = CandidateAction(
            members=(LoadLotMember(lot.lot_id, lot.step_id, lot.sequence, 1),),
            tool_id=lot.candidate_tool_ids[0],
            unit_id="MAIN",
            logical_recipe_id=lot.logical_recipe_id,
            starts_at_ms=lot.earliest_ready_at_ms,
            ends_at_ms=lot.earliest_ready_at_ms + lot.process_time_ms,
            family_id=lot.family_id,
            product_ids=(lot.product_id,),
            route_ids=(lot.route_id,),
        )
        verdict = engine.check(action, ws)
        if verdict.value == "unknown":
            unknown_count += 1
        elif verdict.value == "allowed":
            allowed_count += 1

    assert unknown_count == 0
    assert allowed_count > 0


def test_cut_builder_enforces_three_way_reconciliation_count_wafers_and_freshness() -> None:
    tool = ToolCutEntry("T1", "F1", "A1", E10State.SBY)
    lot = LotCutEntry(
        lot_id="L1",
        product_id="P1",
        route_id="R1",
        family_id="F1",
        step_id="R1:S0",
        sequence=0,
        logical_recipe_id="RCP1",
        wafer_count=25,
        lifecycle=Lifecycle.WAITING,
        earliest_ready_at_ms=100_000,
        due_at_ms=200_000,
        value=1.0,
        order_class="NORMAL",
        priority_tier=2,
        candidate_tool_ids=("T1",),
        process_time_ms=60_000,
    )

    # Count mismatch -> Fatal CutValidationError.
    with pytest.raises(CutValidationError, match="ERR_CUT_RECONCILE_COUNT"):
        build_schedule_input(
            snapshot_id="s1",
            source_kind="mes_live",
            as_of_ms=100_000,
            tools=(tool,),
            lots=(lot,),
            expected_lot_count=2,
        )

    # Wafer sum mismatch -> Fatal CutValidationError.
    with pytest.raises(CutValidationError, match="ERR_CUT_RECONCILE_WAFERS"):
        build_schedule_input(
            snapshot_id="s1",
            source_kind="mes_live",
            as_of_ms=100_000,
            tools=(tool,),
            lots=(lot,),
            expected_total_wafers=50,
        )

    # Freshness skew > max_freshness_skew_ms -> Fatal CutValidationError.
    with pytest.raises(CutValidationError, match="ERR_CUT_FRESHNESS_SKEW"):
        build_schedule_input(
            snapshot_id="s1",
            source_kind="mes_live",
            as_of_ms=100_000,
            tools=(tool,),
            lots=(lot,),
            config=CutConfig(max_freshness_skew_ms=10_000),
            source_timestamps_ms=(100_000, 120_000),
        )
