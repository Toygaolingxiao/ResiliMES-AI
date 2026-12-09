"""PlanningBaseline handoff to Priority (#177): parity with LotPlan, zero sort drift."""

from __future__ import annotations

from resilimes.kernel.score import lot_value
from resilimes.planning import (
    from_planning_output,
    priorities_from_baseline,
    priority_from_lot_baseline,
)
from resilimes.priority import plan_lot_priority
from resilimes.smt.fab import load_fab
from resilimes.smt.planning import PlanInput, build_plan, plan_input


def _small_input(fab: object, n: int = 12) -> PlanInput:
    inp = plan_input(fab, releases=False)  # type: ignore[arg-type]
    count = min(n, len(inp.lot_id))
    inp.lot_id = inp.lot_id[:count]
    inp.lot_route = inp.lot_route[:count]
    inp.lot_step = inp.lot_step[:count]
    inp.lot_ready = inp.lot_ready[:count]
    inp.lot_due = inp.lot_due[:count]
    inp.lot_class = inp.lot_class[:count]
    inp.lot_number = inp.lot_number[:count]
    inp.released = inp.released[:count]
    return inp


def test_baseline_matches_lot_plan_fields() -> None:
    fab = load_fab()
    out = build_plan(fab, _small_input(fab, 12))
    baseline = from_planning_output(out, plan_seq=0)
    assert baseline.scenario_id == out.scenario_id
    assert baseline.as_of == out.now
    assert baseline.plan_seq == 0
    assert baseline.content_hash.startswith("sha256:")
    assert len(baseline.lots) == len(out.lots)
    for plan, row in zip(out.lots, baseline.lots, strict=True):
        assert row.lot_id == plan.lot_id
        assert row.band == plan.band
        assert row.rank == plan.rank
        assert row.score == plan.score
        assert row.raw_slack_sec == plan.raw_slack_sec
        assert row.plan_slack_sec == plan.plan_slack_sec
        assert row.order_class == plan.order_class
        assert row.value == lot_value(plan.order_class)
        assert row.steps == tuple(plan.steps)
        assert row.step_due == tuple(plan.step_due)


def test_bridge_rank_matches_plan_lot_priority() -> None:
    fab = load_fab()
    out = build_plan(fab, _small_input(fab, 8))
    baseline = from_planning_output(out)
    views = priorities_from_baseline(baseline)
    for plan in out.lots:
        expected = plan_lot_priority(
            order_class=plan.order_class,
            band=plan.band,
            rank=plan.rank,
            score=plan.score,
            raw_slack_sec=plan.raw_slack_sec,
        )
        got = views[plan.lot_id]
        assert got.band == expected.band
        assert got.rank == expected.rank
        assert got.parts["value"] == lot_value(plan.order_class)
        direct = priority_from_lot_baseline(baseline.lot(plan.lot_id))
        assert direct.rank == expected.rank


def test_content_hash_changes_when_plan_seq_changes() -> None:
    fab = load_fab()
    out = build_plan(fab, _small_input(fab, 4))
    a = from_planning_output(out, plan_seq=0)
    b = from_planning_output(out, plan_seq=1)
    assert a.content_hash != b.content_hash
