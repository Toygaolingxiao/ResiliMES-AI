"""UT-02: Constraint table loading, schema/param/ref validation, disabled semantics, and hashing."""

from __future__ import annotations

import pytest

from resilimes.scheduling.constraints import (
    ConstraintRow,
    ConstraintTableError,
    MasterRefSet,
    Mechanism,
    PackMeta,
    Scope,
    SourceLayer,
    validate_and_build_table,
)
from resilimes.scheduling.types import KVPair


def _pack() -> PackMeta:
    return PackMeta(pack_id="test-pack-v1", description="unit test pack")


def test_valid_table_sorts_by_k_and_computes_deterministic_hash() -> None:
    r_m09 = ConstraintRow(
        id="qt.max_lag",
        mechanism=Mechanism.M09_TIME_LAG,
        name="Max time lag",
        source_layer=SourceLayer.SEMI_GENERIC,
        hardness="hard",
        enabled=True,
        params=(KVPair("direction", "max"),),
        legacy_ids=("C28",),
    )
    r_m01 = ConstraintRow(
        id="elig.tools",
        mechanism=Mechanism.M01_ELIGIBILITY,
        name="Tool eligibility",
        source_layer=SourceLayer.STANDARD,
        hardness="hard",
        enabled=True,
        params=(KVPair("kind", "allow_tools"), KVPair("tool_ids", ("T1", "T2"))),
        legacy_ids=("C09",),
    )
    r_disabled = ConstraintRow(
        id="elig.disabled",
        mechanism=Mechanism.M01_ELIGIBILITY,
        name="Disabled rule",
        source_layer=SourceLayer.SITE_CONFIG,
        hardness="hard",
        enabled=False,
        params=(KVPair("kind", "deny_tools"), KVPair("tool_ids", ("T2",))),
    )

    t1 = validate_and_build_table([r_m09, r_m01, r_disabled], _pack())
    t2 = validate_and_build_table([r_disabled, r_m01, r_m09], _pack())

    assert t1.table_version == t2.table_version
    assert [r.id for r in t1.enabled_rows_sorted_by_k()] == ["elig.tools", "qt.max_lag"]
    assert t1.disabled_row_ids() == ("elig.disabled",)


def test_rejects_duplicate_row_id() -> None:
    row = ConstraintRow(
        id="dup.row",
        mechanism=Mechanism.M01_ELIGIBILITY,
        name="Dup",
        source_layer=SourceLayer.STANDARD,
        hardness="hard",
        enabled=True,
        params=(KVPair("kind", "allow_tools"),),
    )
    with pytest.raises(ConstraintTableError, match="Duplicate"):
        validate_and_build_table([row, row], _pack())


def test_rejects_unknown_and_missing_mechanism_params() -> None:
    bad_unknown = ConstraintRow(
        id="bad.param",
        mechanism=Mechanism.M01_ELIGIBILITY,
        name="Bad param",
        source_layer=SourceLayer.STANDARD,
        hardness="hard",
        enabled=True,
        params=(KVPair("kind", "allow_tools"), KVPair("bogus_key", 123)),
    )
    with pytest.raises(ConstraintTableError, match="unknown parameter"):
        validate_and_build_table([bad_unknown], _pack())

    bad_missing = ConstraintRow(
        id="missing.param",
        mechanism=Mechanism.M02_TIME_WINDOW,
        name="Missing semantics",
        source_layer=SourceLayer.STANDARD,
        hardness="hard",
        enabled=True,
        params=(),
    )
    with pytest.raises(ConstraintTableError, match="missing required parameter"):
        validate_and_build_table([bad_missing], _pack())


def test_rejects_dangling_master_references() -> None:
    refs = MasterRefSet(
        tool_ids=frozenset({"T1"}),
        family_ids=frozenset({"FAM1"}),
        flow_ids=frozenset({"FLOW1"}),
        step_ids=frozenset({"S1"}),
    )
    bad_tool = ConstraintRow(
        id="ref.tool",
        mechanism=Mechanism.M01_ELIGIBILITY,
        name="Dangling tool",
        source_layer=SourceLayer.STANDARD,
        hardness="hard",
        enabled=True,
        params=(KVPair("kind", "allow_tools"), KVPair("tool_ids", ("T1", "T_GHOST"))),
    )
    with pytest.raises(ConstraintTableError, match="dangling tool_id"):
        validate_and_build_table([bad_tool], _pack(), master_refs=refs)

    bad_scope = ConstraintRow(
        id="ref.fam",
        mechanism=Mechanism.M02_TIME_WINDOW,
        name="Dangling fam",
        source_layer=SourceLayer.STANDARD,
        hardness="hard",
        enabled=True,
        params=(KVPair("semantics", "earliest_start"),),
        scope=Scope(families=("FAM_GHOST",)),
    )
    with pytest.raises(ConstraintTableError, match="dangling family"):
        validate_and_build_table([bad_scope], _pack(), master_refs=refs)


def test_rejects_hard_m12_or_soft_hard_mechanism() -> None:
    bad_m12 = ConstraintRow(
        id="soft.wrong",
        mechanism=Mechanism.M12_SOFT_PRIORITY,
        name="Wrong hardness",
        source_layer=SourceLayer.STANDARD,
        hardness="hard",
        enabled=True,
        params=(KVPair("weight", 1.0), KVPair("penalty_kind", "tardiness")),
    )
    with pytest.raises(ConstraintTableError, match="hardness='soft'"):
        validate_and_build_table([bad_m12], _pack())
