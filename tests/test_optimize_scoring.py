"""Composable scores, lookahead, batching, horizons, and provenance."""

from __future__ import annotations

import json
import math
import random
import subprocess
import sys
from pathlib import Path

import pytest

from resilimes.explain.factcheck import FactRegistry
from resilimes.optimize.batching import decide_batch
from resilimes.optimize.config import (
    EngineConfig,
    WeightProfile,
    dispatch_default,
    profile_from_json,
)
from resilimes.optimize.engine import dispatch
from resilimes.optimize.explain_bridge import register_provenance
from resilimes.optimize.factors import Candidate, make_context
from resilimes.optimize.heuristic import build_schedule, choose
from resilimes.optimize.horizons import (
    TargetBundle,
    accept_replacement,
    plan_valid,
    queue_nervousness,
    replan_trigger,
    state_hash,
)
from resilimes.optimize.improve import (
    Job,
    destroy_random,
    destroy_worst_qtime,
)
from resilimes.optimize.objectives import pareto_front
from resilimes.optimize.scoring import rank_candidates, select_one


def _profile(**kwargs: object) -> WeightProfile:
    base: dict[str, object] = {
        "profile_id": "t",
        "horizon": "dispatch",
        "method": "weighted",
        "version": 1,
        "weights": (("priority", 1.0),),
        "lex_order": ("priority",),
    }
    base.update(kwargs)
    return WeightProfile(**base)  # type: ignore[arg-type]


def _lot(lot: int, **kwargs: object) -> Candidate:
    base: dict[str, object] = {
        "lot": lot,
        "step": 0,
        "family": 1,
        "recipe": 1,
        "ready_sec": 0.0,
        "proc_sec": 10.0,
        "due_sec": 100.0,
        "priority_tier": 2,
        "setup_sec": 1.0,
        "remaining_sec": 50.0,
    }
    base.update(kwargs)
    return Candidate(**base)  # type: ignore[arg-type]


def test_priority_due_cr_and_atc_follow_the_formulas() -> None:
    profile = _profile(
        weights=(
            ("priority", 1.0),
            ("due_slack", 1.0),
            ("cr", 1.0),
            ("atc", 1.0),
        ),
        slack_scale_sec=3600.0,
        atc_k=2.0,
    )
    candidate = _lot(1, priority_tier=0, proc_sec=10.0, due_sec=100.0, remaining_sec=50.0)
    ctx = make_context(0.0, 0, profile, (candidate,))
    scored = rank_candidates(ctx)[0]
    raw = {part.name: part.raw for part in scored.factors}
    assert raw["priority"] == 2.0
    assert raw["due_slack"] == pytest.approx(-50.0 / 3600.0)
    assert raw["cr"] == pytest.approx(-2.0)
    assert raw["atc"] == pytest.approx((1.0 / 10.0) * math.exp(-2.5))


def test_qtime_late_score_beats_a_comfortable_lot() -> None:
    profile = _profile(weights=(("qtime_urgency", 1.0), ("priority", 100.0)))
    late = _lot(1, priority_tier=2, qtime_slack=-1.0, qtime_need=5.0, qtime_window_id="W")
    vip = _lot(2, priority_tier=0, qtime_slack=100.0, qtime_need=5.0, qtime_window_id="V")
    ranked = rank_candidates(make_context(0.0, 0, profile, (vip, late)))
    assert ranked[0].candidate.lot == 1
    note = next(part.note for part in ranked[0].factors if part.name == "qtime_urgency")
    assert note == "W"


def test_ties_break_on_ready_then_lot() -> None:
    profile = _profile(weights=(("priority", 1.0),))
    lots = (
        _lot(5, ready_sec=9.0, priority_tier=2),
        _lot(4, ready_sec=3.0, priority_tier=2),
        _lot(2, ready_sec=3.0, priority_tier=2),
    )
    ranked = rank_candidates(make_context(0.0, 0, profile, lots))
    assert [item.candidate.lot for item in ranked] == [2, 4, 5]


def test_lexicographic_ignores_weights() -> None:
    profile = _profile(
        method="lexicographic",
        weights=(("priority", 100.0), ("qtime_urgency", 0.0)),
        lex_order=("qtime_urgency", "priority"),
    )
    tight = _lot(1, priority_tier=2, qtime_slack=1.0, qtime_need=1.0, qtime_window_id="T")
    vip = _lot(2, priority_tier=0, qtime_slack=50.0, qtime_need=1.0, qtime_window_id="V")
    ranked = rank_candidates(make_context(0.0, 0, profile, (vip, tight)))
    assert ranked[0].candidate.lot == 1


def test_lookahead_prefers_the_lot_that_stays_best_after_the_setup() -> None:
    plain = _profile(weights=(("priority", 1.0), ("setup_affinity", 100.0)), lookahead_depth=0)
    look = _profile(weights=(("priority", 1.0), ("setup_affinity", 100.0)), lookahead_depth=1)
    lots = (
        _lot(1, priority_tier=0, recipe=7, recipe_match=False),
        _lot(2, priority_tier=2, recipe=0, recipe_match=True),
        _lot(3, priority_tier=0, recipe=7, recipe_match=False),
    )
    assert select_one(make_context(0.0, 0, plain, lots)).candidate.lot == 2  # type: ignore[union-attr]
    assert select_one(make_context(0.0, 0, look, lots)).candidate.lot == 1  # type: ignore[union-attr]


def test_batch_mbs_and_nach() -> None:
    profile = dispatch_default()
    waiting = decide_batch(
        now=0.0,
        oldest_ready=0.0,
        member_lots=(1,),
        batch_min=2,
        batch_max=4,
        next_arrival=None,
        hot=False,
        oldest_hot_ready=None,
        profile=profile,
        alternative_available=False,
    )
    assert waiting.start is False
    assert waiting.reason == "mbs_wait"
    assert waiting.wait_until == pytest.approx(1800.0)

    opened = decide_batch(
        now=1800.0,
        oldest_ready=0.0,
        member_lots=(1,),
        batch_min=2,
        batch_max=4,
        next_arrival=None,
        hot=False,
        oldest_hot_ready=None,
        profile=profile,
        alternative_available=False,
    )
    assert opened.start is True
    assert opened.reason == "min_not_met"

    nach = decide_batch(
        now=0.0,
        oldest_ready=0.0,
        member_lots=(1, 2),
        batch_min=2,
        batch_max=4,
        next_arrival=100.0,
        hot=False,
        oldest_hot_ready=None,
        profile=profile,
        alternative_available=False,
        wait_saves=1.0,
    )
    assert nach.reason == "nach_wait"
    assert nach.wait_until == pytest.approx(100.0)


def test_local_search_swaps_a_priority_first_sequence_to_save_the_due() -> None:
    profile = _profile(
        horizon="rolling",
        weights=(("priority", 1.0), ("on_time", 5.0)),
        local_search_moves=8,
        alns_iters=0,
    )
    jobs = (
        Job(1, 1, 0, 0.0, 10.0, 1000.0, 0),
        Job(2, 1, 0, 0.0, 10.0, 10.0, 2),
    )
    schedule = build_schedule(jobs, profile, seed=0)
    assert [op.lot for op in schedule.ops] == [2, 1]
    frozen = build_schedule(jobs, profile, seed=0, frozen=frozenset({1}))
    assert [op.lot for op in frozen.ops] == [1, 2]


def test_random_destroy_is_fixed_by_the_seed() -> None:
    lots = (1, 2, 3, 4, 5, 6)
    assert destroy_random(lots, 1.0, random.Random(1)) == destroy_random(
        lots, 1.0, random.Random(1)
    )
    assert destroy_random(lots, 1.0, random.Random(1)) != destroy_random(
        lots, 1.0, random.Random(2)
    )
    jobs = [Job(lot, 1, 1, 0.0, 1.0, 10.0, 2, qtime_slack=float(lot)) for lot in lots]
    assert destroy_worst_qtime(jobs, 2) == [1, 2]


def test_alns_repeats_for_the_same_seed() -> None:
    profile = _profile(
        horizon="rolling",
        weights=(("on_time", 1.0), ("qtime_risk", 1.0)),
        alns_iters=6,
        alns_q=1,
        alns_fraction=0.5,
    )
    jobs = tuple(
        Job(lot, 1, lot, 0.0, 5.0, 10.0 + lot, 2, qtime_slack=float(lot - 3)) for lot in range(1, 5)
    )
    first = build_schedule(jobs, profile, seed=4)
    second = build_schedule(jobs, profile, seed=4)
    assert [(op.lot, op.start) for op in first.ops] == [(op.lot, op.start) for op in second.ops]


def test_pareto_front_drops_a_dominated_point() -> None:
    front = pareto_front(
        [
            {"on_time": 1.0, "throughput": 0.0},
            {"on_time": 0.0, "throughput": 1.0},
            {"on_time": 0.0, "throughput": 0.0},
        ]
    )
    assert len(front) == 2
    assert {"on_time": 0.0, "throughput": 0.0} not in front


def test_profile_hash_and_env_switch() -> None:
    left = dispatch_default()
    right = dispatch_default()
    assert left.content_hash() == right.content_hash()
    changed = WeightProfile(
        profile_id=left.profile_id,
        horizon=left.horizon,
        method=left.method,
        version=left.version,
        weights=(("priority", 9.0),),
        lex_order=left.lex_order,
    )
    assert changed.content_hash() != left.content_hash()
    loaded = profile_from_json(
        '{"profile_id":"dispatch-default","horizon":"dispatch","method":"weighted",'
        '"version":1,"weights":[["priority",1]]}'
    )
    assert loaded.weight_of("priority") == 1.0
    with pytest.raises(ValueError, match="unknown profile fields"):
        profile_from_json(
            '{"profile_id":"x","horizon":"dispatch","method":"weighted","version":1,'
            '"weights":[["priority",1]],"token":"nope"}'
        )
    with pytest.raises(ValueError, match="unknown weight"):
        _profile(weights=(("not_a_factor", 1.0),))
    assert EngineConfig.from_env({}).mode == "off"
    assert EngineConfig.from_env(
        {"RESILIMES_OPT_ENGINE": "heuristic", "SECRET_TOKEN": "x"}
    ).mode == ("heuristic")
    with pytest.raises(ValueError, match="RESILIMES_OPT_ENGINE"):
        EngineConfig.from_env({"RESILIMES_OPT_ENGINE": "nope"})


def test_plan_validity_and_replan_triggers() -> None:
    digest = state_hash({"wip": 3, "down": []})
    bundle = TargetBundle("rolling", 0.0, 900.0, digest, profile_id="rolling-default")
    assert plan_valid(bundle, 100.0, digest)
    assert not plan_valid(bundle, 900.0, digest)
    assert not plan_valid(bundle, 100.0, "other")
    assert replan_trigger(now=1000.0, bundle=bundle) == "expiry"
    assert replan_trigger(now=10.0, bundle=bundle, tool_down=True) == "tool_down"
    assert replan_trigger(now=10.0, bundle=bundle, min_slack=100.0) == "qtime_slack"
    assert replan_trigger(now=10.0, bundle=bundle, deviations=9) == "deviation_burst"
    assert replan_trigger(now=10.0, bundle=bundle) is None
    assert queue_nervousness((1, 2, 3), (1, 3, 2)) == pytest.approx(2 / 3)
    assert accept_replacement(1.0, 1.0, 0.1)
    assert not accept_replacement(1.0, 1.0, 0.9)
    assert accept_replacement(1.0, 2.0, 0.9)


def test_provenance_is_registered_on_the_explain_registry() -> None:
    profile = _profile(weights=(("priority", 1.0),))
    ctx = make_context(0.0, 0, profile, (_lot(7, priority_tier=0),))
    _selected, provenance = choose(ctx, profile_hash=profile.content_hash())
    registry = FactRegistry()
    register_provenance(registry, provenance)
    flat = str(registry.provenance())
    assert "opt:rule" in flat
    assert provenance.tier == "recorded"
    assert provenance.source == "rule"


def test_engine_off_is_a_no_op_and_exact_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    assert dispatch(EngineConfig(mode="off")).used is False
    profile = _profile(weights=(("priority", 1.0),))
    ctx = make_context(0.0, 0, profile, (_lot(3, priority_tier=0), _lot(4, priority_tier=2)))
    outcome = dispatch(EngineConfig(mode="heuristic"), ctx)
    assert outcome.used and outcome.lot == 3 and outcome.source == "rule"
    monkeypatch.setattr("resilimes.optimize.exact.ortools_available", lambda: False)
    exact = dispatch(EngineConfig(mode="exact"), ctx)
    assert exact.source == "fallback"
    assert exact.provenance is not None
    assert exact.provenance.fallback_reason == "unavailable"
    assert exact.lot == 3
    drl = dispatch(EngineConfig(mode="drl"), ctx)
    assert drl.source == "fallback"
    assert drl.provenance is not None
    assert drl.provenance.fallback_reason == "unavailable"


def test_importing_optimize_does_not_import_the_simulator() -> None:
    code = (
        "import json, sys\n"
        "import resilimes.optimize\n"
        "print(json.dumps(sorted(k for k in sys.modules if k.startswith('resilimes'))))\n"
    )
    root = Path(__file__).resolve().parents[1]
    out = subprocess.run(
        [sys.executable, "-c", code],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    loaded = json.loads(out.stdout.strip().splitlines()[-1])
    assert not any(name == "resilimes.smt" or name.startswith("resilimes.smt.") for name in loaded)
