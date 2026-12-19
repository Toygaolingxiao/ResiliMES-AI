"""Cut -> hydrate -> schedule() -> validate pipeline on a tiny synthetic cut."""

from __future__ import annotations

import resilimes.dataplat.cut as dataplat_cut
from resilimes.contracts.common import E10State, Lifecycle
from resilimes.contracts.input import LotCutEntry, ToolCutEntry
from resilimes.dataplat.cut import build_schedule_input
from resilimes.judge.defaults import default_constraint_table
from resilimes.schedule import schedule
from resilimes.schedule.bootstrap import build_initial_state_and_table
from resilimes.state.hydrate import hydrate_from_cut
from resilimes.validate import validate_output


def _tiny_input():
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
        earliest_ready_at_ms=0,
        due_at_ms=3_600_000,
        value=1.0,
        order_class="NORMAL",
        priority_tier=2,
        candidate_tool_ids=("T1",),
        process_time_ms=60_000,
    )
    return build_schedule_input(
        snapshot_id="s-tiny",
        source_kind="sample_synthetic",
        as_of_ms=0,
        tools=(tool,),
        lots=(lot,),
    )


def test_cut_builder_stops_at_schedule_input() -> None:
    assert not hasattr(dataplat_cut, "build_initial_state_and_table")
    inp = _tiny_input()
    assert inp.meta.lot_count == 1
    state = hydrate_from_cut(inp)
    assert state.lots[0].lot_id == "L1"
    wired_state, table = build_initial_state_and_table(inp)
    assert wired_state.clock_ms == inp.meta.as_of_ms
    assert table.pack.pack_id == "default-wave1-v1"


def test_schedule_returns_draft_and_validate_accepts_empty_dual_view() -> None:
    inp = _tiny_input()
    table = default_constraint_table(inp)
    out = schedule(inp, seed=1)
    assert out.meta.status == "DRAFT"
    assert out.meta.input_hash == inp.meta.input_hash
    assert len(out.unscheduled) == 1
    report = validate_output(inp, table, out)
    assert report.ok, report.issues
