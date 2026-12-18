"""UT-01, UT-06, UT-07: Mechanism boundary checks, purity, soft penalties, and 2D RL mask."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from resilimes.scheduling.constraints import (
    CandidateAction,
    ConstraintRegistry,
    ConstraintRow,
    Mechanism,
    PackMeta,
    SourceLayer,
    validate_and_build_table,
)
from resilimes.scheduling.constraints.mechanisms.m01_eligibility import InhibitRuleRecord
from resilimes.scheduling.constraints.mechanisms.m02_time_window import TimeWindowRecord
from resilimes.scheduling.constraints.mechanisms.m03_route_stack import (
    FlowStackFrame,
    PrecedenceRecord,
)
from resilimes.scheduling.constraints.mechanisms.m09_time_lag import TimeLagWindowRecord
from resilimes.scheduling.types import KVPair, LoadLotMember


@dataclass
class _DictState:
    clock_ms: int = 0
    facts: dict[tuple[str, Any], Any] = field(default_factory=dict)

    def get_fact(self, namespace: str, key: Any, default: Any = None) -> Any:
        return self.facts.get((namespace, key), default)


def _action(
    *,
    tool_id: str = "T1",
    recipe: str = "R1",
    start: int = 1_000,
    end: int = 2_000,
    step_id: str = "S1",
    seq: int = 0,
    lot_id: str = "L1",
) -> CandidateAction:
    return CandidateAction(
        members=(LoadLotMember(lot_id=lot_id, step_id=step_id, sequence=seq, pass_count=1),),
        tool_id=tool_id,
        unit_id="MAIN",
        logical_recipe_id=recipe,
        starts_at_ms=start,
        ends_at_ms=end,
        family_id="FAM1",
        product_ids=("P1",),
        route_ids=("RT1",),
    )


def test_m01_override_intersect_inhibit_and_unknown() -> None:
    rows = [
        ConstraintRow(
            id="m01.base_tools",
            mechanism=Mechanism.M01_ELIGIBILITY,
            name="Base tools",
            source_layer=SourceLayer.STANDARD,
            hardness="hard",
            enabled=True,
            params=(KVPair("kind", "allow_tools"), KVPair("tool_ids", ("T1", "T2"))),
            mode="intersect",
        ),
        ConstraintRow(
            id="m01.low_override",
            mechanism=Mechanism.M01_ELIGIBILITY,
            name="Low priority override",
            source_layer=SourceLayer.SITE_CONFIG,
            hardness="hard",
            enabled=True,
            params=(KVPair("kind", "allow_tools"), KVPair("tool_ids", ("T2",))),
            mode="override",
            priority=1,
        ),
        ConstraintRow(
            id="m01.high_override",
            mechanism=Mechanism.M01_ELIGIBILITY,
            name="High priority override",
            source_layer=SourceLayer.SITE_CONFIG,
            hardness="hard",
            enabled=True,
            params=(KVPair("kind", "allow_tools"), KVPair("tool_ids", ("T1",))),
            mode="override",
            priority=10,
        ),
        ConstraintRow(
            id="m01.inhibit",
            mechanism=Mechanism.M01_ELIGIBILITY,
            name="Generic inhibit table",
            source_layer=SourceLayer.SEMI_GENERIC,
            hardness="hard",
            enabled=True,
            params=(KVPair("kind", "inhibit_table"), KVPair("inhibit_table_key", "main")),
            legacy_ids=("C15",),
        ),
        ConstraintRow(
            id="m01.disabled_deny",
            mechanism=Mechanism.M01_ELIGIBILITY,
            name="Disabled deny",
            source_layer=SourceLayer.SITE_CONFIG,
            hardness="hard",
            enabled=False,
            params=(KVPair("kind", "deny_tools"), KVPair("tool_ids", ("T1",))),
        ),
    ]
    engine = ConstraintRegistry(
        validate_and_build_table(rows, PackMeta("p1"), allow_disabled_hard_rows=True)
    )

    # Missing inhibit table -> unknown (never silently allowed).
    st_missing = _DictState()
    assert engine.check(_action(tool_id="T1"), st_missing).value == "unknown"

    # High-priority override picks T1; inhibit rule blocks P1 on T1 unless lot exception exists.
    rule = InhibitRuleRecord(rule_id="INH-1", product_id="P1", tool_id="T1")
    st_inhibit = _DictState(facts={("inhibit_rules", "main"): (rule,)})
    v_denied = engine.check(_action(tool_id="T1"), st_inhibit)
    assert v_denied.value == "denied"
    assert v_denied.evidence[0].instance_id == "INH-1"

    st_exempt = _DictState(
        facts={
            ("inhibit_rules", "main"): (rule,),
            ("inhibit_exceptions", "main"): (("INH-1", "L1"),),
        }
    )
    assert engine.check(_action(tool_id="T1"), st_exempt).value == "allowed"
    assert engine.check(_action(tool_id="T2"), st_exempt).value == "denied"


def test_m02_half_open_and_equality_boundaries() -> None:
    rows = [
        ConstraintRow(
            id="m02.rel",
            mechanism=Mechanism.M02_TIME_WINDOW,
            name="Release bound",
            source_layer=SourceLayer.STANDARD,
            hardness="hard",
            enabled=True,
            params=(KVPair("semantics", "earliest_start"), KVPair("earliest_key", "rel")),
        ),
        ConstraintRow(
            id="m02.pm",
            mechanism=Mechanism.M02_TIME_WINDOW,
            name="PM no overlap",
            source_layer=SourceLayer.STANDARD,
            hardness="hard",
            enabled=True,
            params=(KVPair("semantics", "no_overlap_window"), KVPair("window_source_key", "pm")),
        ),
    ]
    engine = ConstraintRegistry(validate_and_build_table(rows, PackMeta("p2")))
    pm = (TimeWindowRecord(instance_id="PM-1", starts_at_ms=2_000, ends_at_ms=3_000),)
    st = _DictState(facts={("rel", "L1"): 1_000, ("pm", "T1"): pm})

    # Equality at release AND touching PM left boundary [1000, 2000) vs [2000, 3000) -> allowed!
    assert engine.check(_action(start=1_000, end=2_000), st).value == "allowed"
    # Touching PM right boundary [3000, 4000) -> allowed!
    assert engine.check(_action(start=3_000, end=4_000), st).value == "allowed"
    # Overlapping PM by 1 ms -> denied!
    assert engine.check(_action(start=1_000, end=2_001), st).value == "denied"
    # Starting 1 ms before release -> denied!
    assert engine.check(_action(start=999, end=2_000), st).value == "denied"


def test_m03_precedence_and_flow_stack_return() -> None:
    rows = [
        ConstraintRow(
            id="m03.route",
            mechanism=Mechanism.M03_ROUTE_STACK,
            name="Route precedence",
            source_layer=SourceLayer.STANDARD,
            hardness="hard",
            enabled=True,
        ),
    ]
    engine = ConstraintRegistry(validate_and_build_table(rows, PackMeta("p3")))

    # Missing precedence for sequence > 0 -> unknown.
    assert engine.check(_action(seq=1, start=1_000, end=2_000), _DictState()).value == "unknown"

    frame = FlowStackFrame(
        instance_id="RWK-1", kind="rework", return_step_id="S2", subflow_complete=True
    )
    st = _DictState(
        facts={
            ("m03_precedence", "L1"): PrecedenceRecord(
                prev_end_ms=900, transfer_ms=100, flow_stack=(frame,)
            )
        }
    )
    # Equality start == 900 + 100 and matching return_step_id="S2" -> allowed.
    assert engine.check(_action(step_id="S2", seq=1, start=1_000, end=2_000), st).value == "allowed"
    # Wrong return step -> denied.
    assert engine.check(_action(step_id="S3", seq=1, start=1_000, end=2_000), st).value == "denied"
    # Too early by 1 ms -> denied.
    assert engine.check(_action(step_id="S2", seq=1, start=999, end=2_000), st).value == "denied"


def test_m09_max_min_nested_and_shield() -> None:
    rows = [
        ConstraintRow(
            id="m09.max",
            mechanism=Mechanism.M09_TIME_LAG,
            name="Q-time max",
            source_layer=SourceLayer.SEMI_GENERIC,
            hardness="hard",
            enabled=True,
            params=(KVPair("direction", "max"), KVPair("window_source_key", "qt_max")),
            legacy_ids=("C28",),
        ),
        ConstraintRow(
            id="m09.min",
            mechanism=Mechanism.M09_TIME_LAG,
            name="Min time lag",
            source_layer=SourceLayer.SEMI_GENERIC,
            hardness="hard",
            enabled=True,
            params=(KVPair("direction", "min"), KVPair("window_source_key", "qt_min")),
        ),
    ]
    engine = ConstraintRegistry(validate_and_build_table(rows, PackMeta("p4")))
    st = _DictState(
        facts={
            ("qt_max", "L1"): (
                TimeLagWindowRecord(
                    "QT-OUTER", "S3", opened_at_ms=0, limit_ms=3_000, min_remaining_ms=500
                ),
                TimeLagWindowRecord("QT-INNER", "S2", opened_at_ms=500, limit_ms=1_500),
            ),
            ("qt_min", "L1"): (
                TimeLagWindowRecord("MIN-1", "S2", opened_at_ms=500, limit_ms=1_000),
            ),
        }
    )
    # Missing M09 window data (None) -> unknown (fail-closed, never silent allowed!).
    v_missing = engine.check(_action(step_id="S2", start=2_000, end=2_500), _DictState())
    assert v_missing.value == "unknown"

    # Explicit empty tuple () means "no active windows" -> allowed.
    st_empty = _DictState(facts={("qt_max", "L1"): (), ("qt_min", "L1"): ()})
    assert engine.check(_action(step_id="S2", start=2_000, end=2_500), st_empty).value == "allowed"

    # At S2: start=2000 -> inner elapsed=1500 <= 1500 (equality passes!), min elapsed=1500 >= 1000,
    # outer shield: end=2500 + min_rem=500 = 3000 <= 3000 (equality passes!) -> allowed.
    assert engine.check(_action(step_id="S2", start=2_000, end=2_500), st).value == "allowed"
    # End=2501 breaks outer shield -> denied with instance QT-OUTER.
    v = engine.check(_action(step_id="S2", start=2_000, end=2_501), st)
    assert v.value == "denied"
    assert any(e.instance_id == "QT-OUTER" for e in v.evidence)


def test_denied_overrides_unknown_keeps_both_evidences_and_mask_separates_dims_and_m12_soft() -> (
    None
):
    rows = [
        ConstraintRow(
            id="m01.allow",
            mechanism=Mechanism.M01_ELIGIBILITY,
            name="Allow T1",
            source_layer=SourceLayer.STANDARD,
            hardness="hard",
            enabled=True,
            params=(KVPair("kind", "allow_tools"), KVPair("tool_ids", ("T1",))),
        ),
        ConstraintRow(
            id="m02.missing_pm",
            mechanism=Mechanism.M02_TIME_WINDOW,
            name="Missing PM",
            source_layer=SourceLayer.STANDARD,
            hardness="hard",
            enabled=True,
            params=(KVPair("semantics", "no_overlap_window"), KVPair("window_source_key", "pm")),
        ),
        ConstraintRow(
            id="m12.tardy",
            mechanism=Mechanism.M12_SOFT_PRIORITY,
            name="Due tardiness",
            source_layer=SourceLayer.STANDARD,
            hardness="soft",
            enabled=True,
            params=(KVPair("weight", 2.0), KVPair("penalty_kind", "tardiness")),
        ),
    ]
    engine = ConstraintRegistry(validate_and_build_table(rows, PackMeta("p5")))
    st = _DictState(
        facts={
            ("pm", "T1"): (),
            ("m12_due_ms", "L1"): 1_000,
        }
    )

    a_ok = _action(tool_id="T1", start=1_000, end=4_600_000 + 1_000)  # allowed + soft penalty
    a_both = _action(tool_id="T2", start=1_000, end=2_000)  # denied (M01) AND unknown (M02)

    # UT-06 purity: two calls produce identical verdicts without mutating state.
    snapshot_facts = dict(st.facts)
    v1 = engine.check(a_both, st)
    v2 = engine.check(a_both, st)
    assert v1 == v2
    assert st.facts == snapshot_facts
    assert v1.value == "denied"
    assert {e.verdict for e in v1.evidence} == {"denied", "unknown"}

    # UT-07 soft penalty: M12 does not block feasibility.
    v_ok = engine.check(a_ok, st)
    assert v_ok.value == "allowed"
    assert len(v_ok.soft_penalties) == 1
    assert abs(v_ok.soft_penalties[0].weighted_cost - 2.0 * (4_600_000 / 3_600_000)) < 1e-9

    # SPEC-SOL-03: 2D mask separates denied vs unknown.
    st_unk_only = _DictState()
    m = engine.mask([a_ok, a_both], st_unk_only)
    assert m.allowed == (False, False)
    assert m.unknown == (True, False)
    assert m.denied == (False, True)
