"""Issue #170 S2: named gate pipeline + per-decision records.

The gate pipeline in ``select_lots`` is named G0..G7 (order = code order).
When a ``DecisionRecorder`` is attached, every ``select_lots`` call leaves
one ``DecisionRecord``: the chosen lot's rank + Priority parts, the number
of candidates each gate stopped, the gap-reason counts emitted during the
decision (the ``GapRecorder`` REASON_* set, aggregated upwards), and the
Q-time urgent override when it fired.

Hard constraints (mirroring ``test_gap_reason_codes``):

* Pure observation. Recorder on/off runs are bit-identical.
* Off by default. ``make_sim`` creates no decision recorder unless one is
  passed in; passing one auto-creates the gap recorder so the reason
  counts are complete (the gap recorder is itself pure observation).
* A recorder that raises never breaks the run: the record is dropped and
  counted (``DecisionRecorder.dropped``).
* One record per ``select_lots`` decision. The start-event correspondence
  is pinned for the freezer-off configuration; with the freezer on, the
  freezer has its own start paths (records are decisions, not starts).
* Old records keep their shape: ``DispatchRecord`` JSON keys are unchanged,
  and ``DecisionRecord`` fills every field beyond the first four with a
  default, so a minimal/old-shaped payload still constructs.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from types import SimpleNamespace
from typing import Any

import pytest

from resilimes.dispatch.params import default_pack
from resilimes.explain.record import (
    GATE_ARBITRATION,
    GATE_CANDIDATE_CAP,
    GATE_DOWNSTREAM,
    GATE_FREEZE,
    GATE_ORDER,
    GATE_PM_AVOIDANCE,
    GATE_QTIME,
    GATE_QTIME_OVERRIDE,
    GATE_READY,
    DecisionRecord,
    DispatchRecord,
)
from resilimes.priority import class_tier
from resilimes.smt.dispatch_log import DecisionRecorder, GapRecorder
from resilimes.smt.fab import Fab, load_fab
from resilimes.smt.replay import BookSpec, build_replay
from resilimes.smt.simulate import RunResult, make_sim, pm_windows, sample_downs

H6 = 6 * 3600.0
H12 = 12 * 3600.0
TIMING_KEYS = {"sim_s", "sched_build_total_s", "replan_tick_total_s"}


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


@pytest.fixture(scope="module")
def gated(fab: Fab) -> tuple[RunResult, RunResult, DecisionRecorder, GapRecorder]:
    """ResiliMES + hard Q-time gate, seed 1, 6 h: decision recorder off vs on."""
    downs = sample_downs(fab, 1, H6)
    pm = pm_windows(fab, H6)
    off = make_sim(
        fab,
        policy="resilimes",
        seed=1,
        horizon=H6,
        downs=downs,
        pm=pm,
        hard_qtime=True,
        sched_mode="plan",
    ).run()
    decisions = DecisionRecorder()
    gaps = GapRecorder()
    on = make_sim(
        fab,
        policy="resilimes",
        seed=1,
        horizon=H6,
        downs=downs,
        pm=pm,
        hard_qtime=True,
        gap_recorder=gaps,
        decision_recorder=decisions,
        sched_mode="plan",
    ).run()
    return off, on, decisions, gaps


# ---------------------------------------------------------------------------
# Gate vocabulary
# ---------------------------------------------------------------------------


def test_gate_order_is_the_named_pipeline() -> None:
    assert GATE_ORDER == (
        "G0_freeze",
        "G1_ready",
        "G2_candidate_cap",
        "G3_pm_avoidance",
        "G4_qtime_gate",
        "G5_downstream",
        "G6_arbitration",
        "G7_qtime_override",
    )
    assert GATE_ORDER[:3] == (GATE_FREEZE, GATE_READY, GATE_CANDIDATE_CAP)
    assert GATE_ORDER[3:6] == (GATE_PM_AVOIDANCE, GATE_QTIME, GATE_DOWNSTREAM)
    assert GATE_ORDER[6:] == (GATE_ARBITRATION, GATE_QTIME_OVERRIDE)


# ---------------------------------------------------------------------------
# Recorder plumbing
# ---------------------------------------------------------------------------


def test_decision_recorder_off_by_default(fab: Fab) -> None:
    sim = make_sim(
        fab,
        policy="edd",
        seed=1,
        horizon=3600.0,
        downs=[[] for _ in range(len(fab.tool_name))],
        pm=[[] for _ in range(len(fab.tool_name))],
    )
    assert sim.decision_recorder is None
    assert sim.gap_recorder is None


def test_decision_recorder_auto_creates_gap_recorder(fab: Fab) -> None:
    decisions = DecisionRecorder()
    sim = make_sim(
        fab,
        policy="edd",
        seed=1,
        horizon=3600.0,
        downs=[[] for _ in range(len(fab.tool_name))],
        pm=[[] for _ in range(len(fab.tool_name))],
        decision_recorder=decisions,
    )
    # Reason counts are only complete when the gap recorder exists; asking
    # for decision records turns it on (it is pure observation itself).
    assert sim.gap_recorder is not None
    assert sim.decision_recorder is decisions


def test_recorder_on_off_identical(
    gated: tuple[RunResult, RunResult, DecisionRecorder, GapRecorder],
) -> None:
    off, on, _decisions, _gaps = gated
    assert _digest(off) == _digest(on)


def test_gap_recorder_totals_track_coalesced_counts() -> None:
    recorder = GapRecorder()
    for _ in range(3):
        recorder.record(
            "qtime_gate",
            lot=7,
            lots=(7,),
            step=10,
            tool=3,
            family=1,
            t=100.0,
            evidence={"blocked_family": 2},
        )
    recorder.record(
        "batch_wait", lot=7, lots=(7, 8), step=10, tool=3, family=1, t=200.0, wake=500.0
    )
    assert recorder.totals == {"qtime_gate": 3, "batch_wait": 1}
    for reason, total in recorder.totals.items():
        assert sum(rec.count for rec in recorder.by_reason(reason)) == total


# ---------------------------------------------------------------------------
# The records themselves: funnel, winner parts, reason reconciliation
# ---------------------------------------------------------------------------


def test_records_carry_the_winners_own_rank_and_parts(
    gated: tuple[RunResult, RunResult, DecisionRecorder, GapRecorder], fab: Fab
) -> None:
    _off, _on, decisions, _gaps = gated
    records = decisions.records
    assert records, "a 6 h gated run makes decisions"
    starts = [rec for rec in records if rec.chosen]
    assert starts, "and some of them start lots"
    deviation_causes = {
        "qtime_urgent",
        "batch_ready",
        "setup",
        "not_arrived",
        "ineligible",
        "tool_down",
        "pm",
        "hold",
        "schedule_stale",
    }
    for rec in records:
        assert set(rec.gates) == set(GATE_ORDER)
        assert all(count >= 0 for count in rec.gates.values())
        # The funnel closes exactly: G2's hand-backs (batch extras and
        # forced fills, in the G2 detail) are the only additions after G2.
        detail = rec.gate_detail[GATE_CANDIDATE_CAP]
        assert rec.candidates_size == (
            rec.pool_size
            - rec.gates[GATE_FREEZE]
            - rec.gates[GATE_READY]
            - rec.gates[GATE_CANDIDATE_CAP]
            + detail["batch_extras"]
            + detail["force_fill"]
        )
        assert rec.feasible_size <= rec.candidates_size
        # Arbitration arithmetic closes exactly: every feasible lot was
        # chosen, trimmed by the joint Q-time admission (counted in G4,
        # itemised in its detail), passed over by arbitration (G6), or
        # left waiting for its batch to fill (G6 detail).
        joint = rec.gate_detail[GATE_QTIME]["joint_trimmed"]
        waited = rec.gate_detail[GATE_ARBITRATION]["batch_waited"]
        assert 0 <= joint <= rec.gates[GATE_QTIME]
        assert rec.feasible_size == len(rec.chosen) + joint + rec.gates[GATE_ARBITRATION] + waited
        assert rec.gates[GATE_QTIME_OVERRIDE] == (1 if rec.override is not None else 0)
        # This fixture: no freezer (G0 inactive), hard Q-time on (G4 in
        # play), resilimes (G5/G7 in play).
        assert GATE_FREEZE in rec.gates_inactive
        assert GATE_QTIME not in rec.gates_inactive
        assert GATE_DOWNSTREAM not in rec.gates_inactive
        assert GATE_QTIME_OVERRIDE not in rec.gates_inactive
        if not rec.chosen:
            assert rec.rank is None and rec.parts == {}
            assert rec.sched_head is None and rec.deviation_reason is None
            continue
        lead = rec.chosen[0]
        assert rec.rank is not None
        # parts is the priority view of the winner, not a decomposition
        # of the rank: the rank travels as its own field.
        assert "rank" not in rec.parts
        assert rec.parts["lot"] == lead
        assert rec.parts["class_tier"] == class_tier(fab.lot_class[lead])
        assert rec.parts["order_class"] == fab.lot_class[lead]
        assert rec.step is not None and rec.step >= 0
        # A plan drives this run, so the deviation link is populated:
        # the head the deviation check compares against, and whether the
        # chosen lots include it.
        assert rec.sched_head is not None
        assert rec.sched_follow == (rec.sched_head in rec.chosen)
        assert rec.deviation_reason is None or rec.deviation_reason in deviation_causes
        if rec.override is not None:
            assert rec.override[0] == lead


def test_reason_counts_reconcile_with_gap_recorder(
    gated: tuple[RunResult, RunResult, DecisionRecorder, GapRecorder],
) -> None:
    _off, on, decisions, gaps = gated
    for reason, total in gaps.totals.items():
        counted = sum(rec.reasons.get(reason, 0) for rec in decisions.records)
        assert counted == total, reason
        assert sum(rec.count for rec in gaps.by_reason(reason)) == total
    # The Q-time gate count is the run KPI, seen from the decision side.
    assert gaps.totals.get("qtime_gate", 0) == on.hard_qtime["gate_blocks"]


def test_every_start_event_has_a_decision_record_without_freezer(fab: Fab) -> None:
    """Freezer off: every start event has exactly one decision record.

    With the freezer enabled this correspondence does not hold by design
    (Freezer.choose has its own start paths); see DecisionRecord's scope
    notes. The freezer-on bit-identity is pinned separately below.
    """
    decisions = DecisionRecorder()
    result = make_sim(
        fab,
        policy="resilimes",
        seed=1,
        horizon=H6,
        downs=sample_downs(fab, 1, H6),
        pm=pm_windows(fab, H6),
        hard_qtime=True,
        record=True,
        decision_recorder=decisions,
    ).run()
    starts = [
        (event[1], event[2], tuple(event[3])) for event in result.events if event[0] == "start"
    ]
    assert starts
    recorded = [(rec.t, rec.tool, rec.chosen) for rec in decisions.chosen_records()]
    assert len(recorded) == len(starts)
    for key in starts:
        assert key in recorded


def test_deviation_reason_attached_to_decision_record(fab: Fab) -> None:
    """Issue #176 §3.6: the record carries _Sim.deviation's classification.

    The deviation events in the run and the decision records must agree:
    each event's (t, tool, head, lead, cause) is found on the record of
    the decision that produced the start, and the record's decision-time
    sched_head/sched_follow match the event's head.
    """
    decisions = DecisionRecorder()
    result = make_sim(
        fab,
        policy="resilimes",
        seed=1,
        horizon=H6,
        downs=sample_downs(fab, 1, H6),
        pm=pm_windows(fab, H6),
        hard_qtime=True,
        record=True,
        decision_recorder=decisions,
        sched_mode="plan",
    ).run()
    events = [event for event in result.events if event[0] == "deviation"]
    assert events, "a plan run with replans classifies some deviations"
    attached = [rec for rec in decisions.records if rec.deviation_reason is not None]
    assert len(attached) == len(events)
    for _tag, moment, tool, head, lead, cause in events:
        match = [
            rec
            for rec in attached
            if rec.t == moment and rec.tool == tool and rec.chosen and rec.chosen[0] == lead
        ]
        assert len(match) == 1, (moment, tool, lead, cause)
        rec = match[0]
        assert rec.sched_head == head
        assert rec.sched_follow is False
        assert rec.deviation_reason == cause
    # And the follow side exists too: starts that took the head.
    assert any(rec.sched_follow for rec in decisions.records)


def test_sched_fields_absent_without_plan(fab: Fab) -> None:
    tools = len(fab.tool_name)
    decisions = DecisionRecorder()
    make_sim(
        fab,
        policy="edd",
        seed=1,
        horizon=3600.0,
        downs=[[] for _ in range(tools)],
        pm=[[] for _ in range(tools)],
        decision_recorder=decisions,
    ).run()
    assert decisions.records
    assert all(
        rec.sched_head is None and rec.sched_follow is None and rec.deviation_reason is None
        for rec in decisions.records
    )


def test_pm_avoidance_lands_in_gate_and_reason_counts(fab: Fab) -> None:
    tools = len(fab.tool_name)
    decisions = DecisionRecorder()
    result = make_sim(
        fab,
        policy="edd",
        seed=1,
        horizon=3600.0,
        downs=[[] for _ in range(tools)],
        pm=[[(300.0, 900.0)] for _ in range(tools)],
        decision_recorder=decisions,
    ).run()
    assert result.pm_avoided > 0
    assert any(rec.gates[GATE_PM_AVOIDANCE] > 0 for rec in decisions.records)
    assert sum(rec.reasons.get("pm_avoidance", 0) for rec in decisions.records) > 0
    # edd: no hard Q-time layer and no resilimes-only gates in play.
    assert all(GATE_QTIME in rec.gates_inactive for rec in decisions.records)
    assert all(GATE_DOWNSTREAM in rec.gates_inactive for rec in decisions.records)
    assert all(GATE_QTIME_OVERRIDE in rec.gates_inactive for rec in decisions.records)


def test_batch_wait_lands_in_reason_counts(fab: Fab) -> None:
    decisions = DecisionRecorder()
    make_sim(
        fab,
        policy="edd",
        seed=5,
        horizon=H12,
        downs=sample_downs(fab, 5, H12),
        pm=pm_windows(fab, H12),
        decision_recorder=decisions,
    ).run()
    assert sum(rec.reasons.get("batch_wait", 0) for rec in decisions.records) > 0
    # A decision that ends waiting for its batch to fill arbitrated
    # nothing away: G6 is 0 and the feasible lots are the waited ones.
    waited = [
        rec for rec in decisions.records if not rec.chosen and rec.reasons.get("batch_wait", 0) > 0
    ]
    assert waited, "the edd book has batch-wait decisions with no start"
    for rec in waited:
        assert rec.gates[GATE_ARBITRATION] == 0
        assert rec.gate_detail[GATE_ARBITRATION]["batch_waited"] == rec.feasible_size


# ---------------------------------------------------------------------------
# Early exits on a fake sim (decide-path surface)
# ---------------------------------------------------------------------------


def _fake_sim(**overrides: Any) -> Any:
    base = {
        "fab": SimpleNamespace(tool_family=[0]),
        "live": lambda fam: [],
        "eligible": lambda lot, tool, moment: True,
        "fz": None,
        "ready": {},
        "policy": "fifo",
        "depth": [0],
        "threshold": [8],
        "params": default_pack(),
        "samples": [],
        "busy_samples": [],
        "_sample": lambda t0, nonempty: None,
    }
    base.update(overrides)
    sim = SimpleNamespace(**base)

    def _sample(t0: float, nonempty: bool) -> None:
        sim.samples.append(t0)
        if nonempty:
            sim.busy_samples.append(t0)

    sim._sample = _sample
    return sim


def test_early_exit_decisions_are_recorded() -> None:
    decisions = DecisionRecorder()
    sim = _fake_sim(decision_recorder=decisions)
    from resilimes.dispatch import decide

    assert decide(sim, tool=0, moment=0.0).lots == ()
    assert len(decisions.records) == 1
    rec = decisions.records[0]
    assert rec.chosen == () and rec.rank is None and rec.parts == {}
    assert rec.pool_size == 0 and all(count == 0 for count in rec.gates.values())

    decisions2 = DecisionRecorder()
    sim2 = _fake_sim(
        live=lambda fam: [1, 2],
        ready={1: 100.0, 2: 50.0},
        decision_recorder=decisions2,
    )
    decision = decide(sim2, tool=0, moment=0.0)
    assert decision.lots == () and decision.wake_at == 50.0
    rec2 = decisions2.records[0]
    assert rec2.pool_size == 2 and rec2.gates[GATE_READY] == 2 and rec2.wake == 50.0


# ---------------------------------------------------------------------------
# Record shape: defaults, JSON, and the pre-S2 gap-record shape
# ---------------------------------------------------------------------------


def test_decision_record_defaults_and_json() -> None:
    rec = DecisionRecord(tool=3, family=1, t=10.0, policy="edd")
    assert rec.chosen == () and rec.rank is None and rec.parts == {}
    assert rec.gates == {} and rec.reasons == {} and rec.override is None
    assert rec.step is None and rec.gates_inactive == ()
    assert rec.sched_head is None and rec.sched_follow is None and rec.deviation_reason is None
    payload = json.loads(json.dumps(rec.to_json()))
    assert payload["chosen"] == [] and payload["rank"] is None
    full = DecisionRecord(
        tool=3,
        family=1,
        t=10.0,
        policy="resilimes",
        chosen=(7,),
        rank=(0.0, 2.0, -1.5),
        parts={"tiered": (0.0, 1.0)},
        override=(7, 9, 120.0, 100.0),
    )
    payload = json.loads(json.dumps(full.to_json()))
    assert payload["chosen"] == [7] and payload["rank"] == [0.0, 2.0, -1.5]
    assert payload["override"] == [7, 9, 120.0, 100.0]
    assert payload["parts"]["tiered"] == [0.0, 1.0]


def test_to_json_maps_non_finite_floats_to_null() -> None:
    """risk/rank use math.inf as a real value; strict JSON cannot."""
    rec = DecisionRecord(
        tool=3,
        family=1,
        t=10.0,
        policy="resilimes",
        chosen=(7,),
        rank=(2.0, float("-inf")),
        parts={"risk": float("inf"), "least_slack_sec": -5.0},
    )
    payload = json.dumps(rec.to_json(), allow_nan=False)
    decoded = json.loads(payload)
    assert decoded["rank"] == [2.0, None]
    assert decoded["parts"]["risk"] is None
    assert decoded["parts"]["least_slack_sec"] == -5.0


def test_to_json_is_strict_json_on_a_real_run(
    gated: tuple[RunResult, RunResult, DecisionRecorder, GapRecorder],
) -> None:
    _off, _on, decisions, _gaps = gated
    payload = json.dumps(decisions.to_json(), allow_nan=False)
    assert "Infinity" not in payload
    infinite = [rec for rec in decisions.records if rec.parts.get("risk") == float("inf")]
    assert infinite, "the gated book produces infinite fix-2 risks"
    assert infinite[0].to_json()["parts"]["risk"] is None


def test_dispatch_record_shape_unchanged() -> None:
    """Pre-S2 gap records keep exactly their key set (old logs stay readable)."""
    rec = DispatchRecord(reason="qtime_gate", lot=7, lots=(7,), step=10, tool=3, family=1, t=100.0)
    payload = rec.to_json()
    assert set(payload) == {
        "reason",
        "lot",
        "lots",
        "step",
        "tool",
        "family",
        "t",
        "wake",
        "evidence",
        "count",
    }
    rebuilt = DispatchRecord(**{**payload, "lots": tuple(payload["lots"])})
    assert rebuilt == rec


# ---------------------------------------------------------------------------
# Joint batch admission trim (G4 inside G6), freezer config, failure isolation
# ---------------------------------------------------------------------------


def test_joint_trim_counts_in_g4_and_g6(fab: Fab, monkeypatch: pytest.MonkeyPatch) -> None:
    """Force admit_batch to trim one member; the counts must follow.

    The published book trims ~never, so the trim is synthesised by
    wrapping the real hq's admit_batch. Both arms run the same wrapper,
    which also pins recorder on/off bit-identity in the plan + fix-2 +
    trim corner (the winner-parts risk read touches plan_fallback).
    """

    def run(with_recorder: bool) -> tuple[RunResult, DecisionRecorder | None]:
        decisions = DecisionRecorder() if with_recorder else None
        sim = make_sim(
            fab,
            policy="resilimes",
            seed=1,
            horizon=H6,
            downs=sample_downs(fab, 1, H6),
            pm=pm_windows(fab, H6),
            hard_qtime=True,
            decision_recorder=decisions,
        )
        assert sim.hq is not None
        original = sim.hq.admit_batch

        def trimmed(lots: Any, moment: float, procs: Any) -> Any:
            out = original(lots, moment, procs)
            return out[:-1] if len(out) > 1 else out

        monkeypatch.setattr(sim.hq, "admit_batch", trimmed)
        return sim.run(), decisions

    off, _none = run(False)
    on, decisions = run(True)
    assert decisions is not None
    assert _digest(off) == _digest(on)
    trimmed_records = [
        rec for rec in decisions.records if rec.gate_detail[GATE_QTIME]["joint_trimmed"] > 0
    ]
    assert trimmed_records, "the wrapper must produce joint trims"
    for rec in trimmed_records:
        joint = rec.gate_detail[GATE_QTIME]["joint_trimmed"]
        # The trimmed members are inside G4 and itemised in its detail,
        # and each one emitted a qtime_gate gap record in this decision.
        assert rec.gates[GATE_QTIME] >= joint
        assert rec.reasons.get("qtime_gate", 0) >= joint
        assert (
            rec.feasible_size
            == len(rec.chosen)
            + joint
            + rec.gates[GATE_ARBITRATION]
            + rec.gate_detail[GATE_ARBITRATION]["batch_waited"]
        )


def test_freeze_run_recorder_on_off_identical(fab: Fab) -> None:
    """Freezer on: recording still changes nothing (scope: see record docs)."""
    from resilimes.smt.freeze import FreezeConfig

    kwargs: dict[str, Any] = {
        "policy": "resilimes",
        "seed": 1,
        "horizon": H6,
        "downs": sample_downs(fab, 1, H6),
        "pm": pm_windows(fab, H6),
        "hard_qtime": True,
        "freeze": FreezeConfig(enabled=True),
    }
    off = make_sim(fab, **kwargs).run()
    decisions = DecisionRecorder()
    on = make_sim(fab, **kwargs, decision_recorder=decisions).run()
    assert _digest(off) == _digest(on)
    assert decisions.records, "select_lots decisions are recorded under freeze too"
    assert all(GATE_FREEZE not in rec.gates_inactive for rec in decisions.records)


class _RaisingRecorder(DecisionRecorder):
    def record(self, **kwargs: Any) -> None:
        raise RuntimeError("recorder boom")


def test_raising_recorder_does_not_break_the_run(fab: Fab) -> None:
    tools = len(fab.tool_name)
    empty: list[list[tuple[float, float]]] = [[] for _ in range(tools)]
    recorder = _RaisingRecorder()
    result = make_sim(
        fab,
        policy="fifo",
        seed=1,
        horizon=3600.0,
        downs=empty,
        pm=empty,
        decision_recorder=recorder,
    ).run()
    plain = make_sim(fab, policy="fifo", seed=1, horizon=3600.0, downs=empty, pm=empty).run()
    assert _digest(result) == _digest(plain)
    assert recorder.records == [] and recorder.dropped > 0


# ---------------------------------------------------------------------------
# Full-path fake sims: G5 downstream counting, recorder degradation
# ---------------------------------------------------------------------------


def _loop_fake_sim(**overrides: Any) -> Any:
    """A fake with just enough surface to walk the feasibility loop."""
    route = SimpleNamespace(batch_max=[0], cycle=[100.0])
    base = {
        "fab": SimpleNamespace(tool_family=[0], routes=[route], lot_route=[0]),
        "live": lambda fam: [0],
        "eligible": lambda lot, tool, moment: True,
        "fz": None,
        "ready": {0: 0.0},
        "step": [0],
        "policy": "resilimes",
        "depth": [0],
        "threshold": [10**9],
        "params": default_pack(),
        "fix1": False,
        "batch_family": [False],
        "force_start_at": {},
        "next_pm_start": lambda tool, moment: None,
        "piece_seconds": lambda lot, tool: 100.0,
        "hq": None,
        "gap_recorder": None,
        "gated": 0,
        "pm_avoided": 0,
        "_sample": lambda t0, nonempty: None,
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def test_downstream_gate_counts_on_fake_sim() -> None:
    from resilimes.dispatch.select import select_lots

    decisions = DecisionRecorder()
    sim = _loop_fake_sim(
        decision_recorder=decisions,
        downstream_ready=lambda lot, moment, proc: moment + 10_000.0,
        _open_limit=lambda lot: 0.0,
    )
    chosen, wake, _reason = select_lots(sim, tool=0, moment=0.0)
    assert chosen == [] and wake is not None
    assert len(decisions.records) == 1
    rec = decisions.records[0]
    assert rec.gates[GATE_DOWNSTREAM] == 1
    assert rec.candidates_size == 1 and rec.feasible_size == 0
    assert GATE_DOWNSTREAM not in rec.gates_inactive


def test_recorder_degrades_when_sim_surface_is_missing() -> None:
    """A fake that can decide but cannot explain: decision stands, record drops."""
    from resilimes.dispatch.select import select_lots

    decisions = DecisionRecorder()
    sim = _loop_fake_sim(
        policy="fifo",
        decision_recorder=decisions,
        rank=lambda lot, tool, moment: (1.0,),
        # no lot_kind/_slack/ped: _winner_parts cannot be built
    )
    chosen, _wake, _reason = select_lots(sim, tool=0, moment=0.0)
    assert chosen == [0]
    assert decisions.records == [] and decisions.dropped == 1


def test_freeze_filter_counts_on_fake_sim() -> None:
    decisions = DecisionRecorder()
    sim = _fake_sim(
        live=lambda fam: [1, 2],
        ready={1: 0.0, 2: 0.0},
        fz=SimpleNamespace(enabled=True, free_for=lambda lot, tool: False),
        decision_recorder=decisions,
    )
    from resilimes.dispatch import decide

    assert decide(sim, tool=0, moment=0.0).lots == ()
    assert len(decisions.records) == 1
    rec = decisions.records[0]
    assert rec.pool_size == 2 and rec.gates[GATE_FREEZE] == 2
    assert GATE_FREEZE not in rec.gates_inactive


# ---------------------------------------------------------------------------
# Replay threshold comes from the pack (PR #173 §5 follow-up)
# ---------------------------------------------------------------------------


def test_replay_threshold_uses_default_pack(fab: Fab) -> None:
    replay = build_replay(fab, BookSpec(key="s2-threshold", seed=1, horizon=3600.0))
    pack = default_pack()
    expected = [max(pack.wip_floor, pack.wip_per_tool * family.tools) for family in fab.families]
    assert replay.threshold == expected
    sim = make_sim(
        fab,
        policy="resilimes",
        seed=1,
        horizon=3600.0,
        downs=sample_downs(fab, 1, 3600.0),
        pm=pm_windows(fab, 3600.0),
    )
    assert replay.threshold == sim.threshold
