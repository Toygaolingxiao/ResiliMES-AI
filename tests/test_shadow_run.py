"""Issue #170 S3: decision-level shadow comparison (ShadowRun).

Contract:
* Off by default; explicit ``ShadowRun(shadow_pack)`` only.
* Shadow evaluation happens on an isolated same-state view before the real
  ``select_lots`` decision and never feeds the real run.
* Same-pack shadow is the framework self-check: zero flips and zero
  wake-only differences, with the real result otherwise identical.
* A changed decision-instant parameter (candidate_cap) produces stored,
  self-consistent flip attribution (parameter diff + gate deltas).
* Shadow failures are counted, excluded from the flip-rate denominator,
  and never break or change the real run.
* DecisionRecorder and ShadowRun carry the same run header (actual pack,
  seed, shadow pack); RunResult carries the shadow summary.
* Pack fields that cannot be evaluated honestly at one decision instant
  (freeze / replan / r2 fix 3 / S6 placeholders) are rejected at bind time
  instead of being silently ignored.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from typing import Any

import pytest

from resilimes.dispatch.params import default_pack
from resilimes.explain.record import GATE_CANDIDATE_CAP
from resilimes.smt.dispatch_log import DecisionRecorder, GapRecorder
from resilimes.smt.fab import Fab, load_fab
from resilimes.smt.shadow import ShadowRun
from resilimes.smt.simulate import RunResult, make_sim, pm_windows, sample_downs

H1 = 3600.0
TIMING_KEYS = {"sim_s", "sched_build_total_s", "replan_tick_total_s", "shadow"}


def _digest(result: RunResult) -> str:
    data = {
        key: value
        for key, value in asdict(result).items()
        if key not in TIMING_KEYS and not key.endswith("_ms")
    }
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


@pytest.fixture(scope="module")
def fab() -> Fab:
    return load_fab()


def _kwargs(fab: Fab) -> dict[str, Any]:
    return {
        "policy": "resilimes",
        "seed": 1,
        "horizon": H1,
        "downs": sample_downs(fab, 1, H1),
        "pm": pm_windows(fab, H1),
        "hard_qtime": True,
        "sched_mode": "plan",
    }


def test_shadow_off_by_default(fab: Fab) -> None:
    sim = make_sim(fab, **_kwargs(fab))
    assert sim.shadow_run is None
    result = sim.run()
    assert result.shadow == {}


def test_same_pack_shadow_zero_flips_and_real_run_identical(fab: Fab) -> None:
    off = make_sim(fab, **_kwargs(fab)).run()
    decisions = DecisionRecorder()
    shadow = ShadowRun(default_pack())
    on = make_sim(fab, **_kwargs(fab), decision_recorder=decisions, shadow_run=shadow).run()

    assert _digest(off) == _digest(on)
    report = shadow.report()
    assert report.decisions > 0
    assert report.flips == 0
    assert report.wake_only_differences == 0
    assert report.errors == 0
    assert report.flip_rate == 0.0
    assert report.agreements == report.decisions
    assert report.differences == []
    # One paired shadow evaluation per recorded select_lots decision.
    assert report.decisions == len(decisions.records)
    # Run header binds actual pack + seed + shadow pack across all faces.
    assert decisions.header is not None
    assert decisions.header.params_id == on.params_id == report.header.params_id
    assert decisions.header.params_hash == on.params_hash == report.header.params_hash
    assert decisions.header.seed == on.seed == report.header.seed == 1
    assert decisions.header.shadow_params_id == report.header.shadow_params_id
    assert decisions.header.shadow_params_hash == report.header.shadow_params_hash
    assert on.shadow["decisions"] == report.decisions
    assert on.shadow["flips"] == 0
    assert on.shadow["header"]["shadow_params_hash"] == report.header.shadow_params_hash
    json.dumps(report.to_json(), allow_nan=False)


def test_candidate_cap_shadow_flip_is_attributed(fab: Fab) -> None:
    off = make_sim(fab, **_kwargs(fab)).run()
    shadow_pack = default_pack().with_updates(candidate_cap=1)
    shadow = ShadowRun(shadow_pack)
    on = make_sim(fab, **_kwargs(fab), shadow_run=shadow).run()

    assert _digest(off) == _digest(on)
    report = shadow.report()
    assert report.errors == 0
    assert report.flips > 0
    assert report.flip_rate == report.flips / report.decisions
    assert report.parameter_differences == {"candidate_cap": [24, 1]}
    flips = [row for row in report.differences if row.flipped]
    assert len(flips) == report.flips
    assert report.nonempty_decisions > 0
    assert report.contested_decisions > 0
    assert report.flip_rate_contested == report.flips / report.contested_decisions
    assert report.attempts == report.decisions + report.errors
    assert on.shadow["schema"] == "shadow/v1"
    assert "scope" in on.shadow and "attribution_basis" in on.shadow
    assert report.attribution_counts.get(GATE_CANDIDATE_CAP, 0) > 0
    for row in flips:
        assert row.actual_chosen != row.shadow_chosen
        assert row.gate_deltas.get(GATE_CANDIDATE_CAP, 0) != 0
        assert row.attribution == GATE_CANDIDATE_CAP
        assert row.actual_funnel["pool_size"] == row.shadow_funnel["pool_size"]
    json.dumps(report.to_json(), allow_nan=False)


class _RaisingShadow(ShadowRun):
    def _evaluate(self, sim: Any, tool: int, moment: float) -> Any:
        raise RuntimeError("shadow boom")


def test_shadow_failure_never_breaks_or_changes_real_run(fab: Fab) -> None:
    off = make_sim(fab, **_kwargs(fab)).run()
    shadow = _RaisingShadow(default_pack())
    on = make_sim(fab, **_kwargs(fab), shadow_run=shadow).run()
    assert _digest(off) == _digest(on)
    report = shadow.report()
    assert report.errors > 0
    assert report.error_types == {"RuntimeError": report.errors}
    assert report.decisions == 0
    assert report.flip_rate is None


@pytest.mark.parametrize(
    "changes",
    [
        {"freeze_enabled": True},
        {"replan_sec": 60.0},
        {"r2_fixes": (2,)},
        {"rolling_plan": True},
        {"planned_families": ("litho", "etch")},
    ],
)
def test_unsupported_shadow_pack_difference_rejected_at_bind(
    fab: Fab, changes: dict[str, Any]
) -> None:
    shadow = ShadowRun(default_pack().with_updates(**changes))
    with pytest.raises(ValueError, match="shadow"):
        make_sim(fab, **_kwargs(fab), shadow_run=shadow)


def test_shadow_run_cannot_be_rebound_to_another_run(fab: Fab) -> None:
    shadow = ShadowRun(default_pack())
    sim = make_sim(fab, **_kwargs(fab), shadow_run=shadow)
    sim.run()
    kwargs = _kwargs(fab)
    kwargs["seed"] = 2
    kwargs["downs"] = sample_downs(fab, 2, H1)
    with pytest.raises(ValueError, match="already bound"):
        make_sim(fab, **kwargs, shadow_run=shadow)
    del sim
    with pytest.raises(ValueError, match="already bound"):
        make_sim(fab, **kwargs, shadow_run=shadow)


def test_shadow_does_not_touch_gap_log_or_gate_state(fab: Fab) -> None:
    gaps_off = GapRecorder()
    sim_off = make_sim(fab, **_kwargs(fab), gap_recorder=gaps_off)
    off = sim_off.run()
    gaps_on = GapRecorder()
    shadow = ShadowRun(default_pack().with_updates(candidate_cap=1))
    sim_on = make_sim(fab, **_kwargs(fab), gap_recorder=gaps_on, shadow_run=shadow)
    on = sim_on.run()
    assert _digest(off) == _digest(on)
    assert gaps_on.totals == gaps_off.totals
    assert len(gaps_on.records) == len(gaps_off.records)
    assert sim_on.shortlist_added == sim_off.shortlist_added
    assert sim_on.gated == sim_off.gated
    assert sim_on.pm_avoided == sim_off.pm_avoided
    assert sim_on.hq is not None and sim_off.hq is not None
    assert sim_on.hq.gate_checks == sim_off.hq.gate_checks
    assert sim_on.hq.gate_blocks == sim_off.hq.gate_blocks
    assert sim_on.hq.waiters == sim_off.hq.waiters
    assert sim_on.hq.fallback_at == sim_off.hq.fallback_at
    assert sim_on.hq.forced == sim_off.hq.forced


def test_difference_limit_caps_storage_not_counts(fab: Fab) -> None:
    shadow = ShadowRun(default_pack().with_updates(candidate_cap=1), difference_limit=3)
    make_sim(fab, **_kwargs(fab), shadow_run=shadow).run()
    report = shadow.report()
    assert report.flips > 3
    assert len(report.differences) == 3
    total_differences = (
        report.flips
        + report.wake_only_differences
        + report.gate_only_differences
        + report.override_only_differences
    )
    assert report.differences_truncated == total_differences - 3
    assert sum(report.attribution_counts.values()) == total_differences


def test_decision_recorder_refuses_mixed_run_headers(fab: Fab) -> None:
    decisions = DecisionRecorder()
    make_sim(fab, **_kwargs(fab), decision_recorder=decisions).run()
    assert decisions.records and decisions.header is not None
    kwargs = _kwargs(fab)
    kwargs["seed"] = 2
    kwargs["downs"] = sample_downs(fab, 2, H1)
    with pytest.raises(ValueError, match="already bound"):
        make_sim(fab, **kwargs, decision_recorder=decisions)


def _detail(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "tool": 0,
        "family": 0,
        "t": 10.0,
        "policy": "resilimes",
        "chosen": (1,),
        "wake": None,
        "reason": "",
        "rank": (1.0,),
        "parts": {},
        "gates": {},
        "gate_detail": {},
        "reasons": {},
        "override": None,
        "pool_size": 3,
        "candidates_size": 3,
        "feasible_size": 2,
    }
    base.update(overrides)
    return base


def test_observe_failure_is_atomic() -> None:
    shadow = ShadowRun(default_pack())
    bad = _detail(chosen=(2,))
    del bad["parts"]
    with pytest.raises(KeyError):
        shadow._observe(_detail(), bad)
    shadow._note_error(KeyError("parts"))
    report = shadow.report()
    assert report.attempts == 1
    assert report.decisions == 0
    assert report.errors == 1
    assert report.flips == 0
    assert report.attribution_counts == {}
    assert all(value == 0 for value in report.gate_delta_totals.values())


def test_gate_only_and_override_only_are_not_agreements() -> None:
    shadow = ShadowRun(default_pack())
    shadow._observe(_detail(), _detail(gates={GATE_CANDIDATE_CAP: 2}))
    shadow._observe(_detail(), _detail(override=(1, 2, 3.0, 4.0)))
    shadow._observe(_detail(), _detail(wake=99.0))
    report = shadow.report()
    assert report.decisions == 3
    assert report.agreements == 0
    assert report.flips == 0
    assert report.gate_only_differences == 1
    assert report.override_only_differences == 1
    assert report.wake_only_differences == 1
    assert report.nonempty_decisions == 3
    assert report.contested_decisions == 3


def test_inert_differences_are_named(fab: Fab) -> None:
    shadow = ShadowRun(default_pack().with_updates(candidate_cap=1, r2_fixes=(1, 2, 3)))
    kwargs = _kwargs(fab)
    kwargs.update(policy="smt_rule", hard_qtime=False, sched_mode="strict_qtime")
    sim = make_sim(fab, **kwargs, shadow_run=shadow)
    report = shadow.report()
    assert "candidate_cap" in report.inert_differences
    assert "r2_fixes" in report.inert_differences
    assert sim.shadow_run is shadow
    assert report.header is not None
    assert report.header.policy == "smt_rule"
    assert report.header.hard_qtime is False


def test_recorder_bind_refuses_manual_records_and_same_header_reuse(fab: Fab) -> None:
    manual = DecisionRecorder()
    manual.record(tool=0, family=0, t=0.0, policy="edd")
    with pytest.raises(ValueError, match="already bound"):
        make_sim(fab, **_kwargs(fab), decision_recorder=manual)

    decisions = DecisionRecorder()
    make_sim(fab, **_kwargs(fab), decision_recorder=decisions).run()
    with pytest.raises(ValueError, match="already bound"):
        make_sim(fab, **_kwargs(fab), decision_recorder=decisions)


def test_failed_bind_does_not_poison_shadow_run(fab: Fab) -> None:
    decisions = DecisionRecorder()
    decisions.record(tool=0, family=0, t=0.0, policy="edd")
    shadow = ShadowRun(default_pack())
    with pytest.raises(ValueError, match="already bound"):
        make_sim(fab, **_kwargs(fab), decision_recorder=decisions, shadow_run=shadow)
    # Same ShadowRun with a fresh recorder binds and runs.
    result = make_sim(fab, **_kwargs(fab), shadow_run=shadow).run()
    assert result.shadow["errors"] == 0
    assert result.shadow["decisions"] > 0
