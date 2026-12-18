"""PriorityPolicyPack (#181 follow-up): shift floors before lot overrides."""

from __future__ import annotations

import pytest

from resilimes.planning import from_planning_output, priority_from_lot_baseline
from resilimes.priority import (
    OverrideRecord,
    PriorityPolicyPack,
    apply_overrides,
    build_policy,
    empty_policy,
    from_baseline,
)
from resilimes.priority.bands import band_index
from resilimes.smt.fab import load_fab
from resilimes.smt.planning import build_plan, plan_input


def _small_baseline(n: int = 8):
    fab = load_fab()
    inp = plan_input(fab, releases=False)
    count = min(n, len(inp.lot_id))
    inp.lot_id = inp.lot_id[:count]
    inp.lot_route = inp.lot_route[:count]
    inp.lot_step = inp.lot_step[:count]
    inp.lot_ready = inp.lot_ready[:count]
    inp.lot_due = inp.lot_due[:count]
    inp.lot_class = inp.lot_class[:count]
    inp.lot_number = inp.lot_number[:count]
    inp.released = inp.released[:count]
    out = build_plan(fab, inp)
    return from_planning_output(out, plan_seq=0)


def test_empty_policy_matches_bridge() -> None:
    baseline = _small_baseline(6)
    view = from_baseline(baseline, policy=empty_policy())
    assert view.policy_id == "policy/empty"
    assert view.policy_hash.startswith("sha256:")
    for row in baseline.lots:
        got = view.lot(row.lot_id)
        expected = priority_from_lot_baseline(row)
        assert got.band == expected.band
        assert got.rank == expected.rank
        assert "policy_band_floor" not in got.parts


def test_band_floor_raises_urgency_for_matching_class() -> None:
    baseline = _small_baseline(12)
    # Pick a lot whose baseline band is less urgent than critical.
    target = next(row for row in baseline.lots if band_index(row.band) > band_index("critical"))
    policy = build_policy(
        policy_id="policy/shift-hot",
        band_floor_by_class={target.order_class: "critical"},
    )
    view = from_baseline(baseline, policy=policy)
    got = view.lot(target.lot_id)
    assert got.band == "critical"
    assert got.baseline_band == target.band
    assert got.parts["policy_band_floor"] == "critical"
    assert view.policy_id == "policy/shift-hot"
    assert view.policy_hash == policy.content_hash


def test_class_tier_ceil_promotes_then_override_wins() -> None:
    baseline = _small_baseline(12)
    target = next(row for row in baseline.lots if row.order_class == "normal")
    policy = build_policy(
        policy_id="policy/vip-push",
        class_tier_ceil_by_class={"normal": 0},
    )
    override = OverrideRecord(
        override_id="ov-back",
        lot_id=target.lot_id,
        kind="class_tier",
        value=2,
        reason="operator returns to normal",
        operator="op.f",
        created_at=baseline.as_of,
    )
    with_policy = from_baseline(baseline, policy=policy)
    assert with_policy.lot(target.lot_id).urgency_key[0] == 0.0
    with_override = apply_overrides(baseline, [override], policy=policy)
    assert with_override.lot(target.lot_id).urgency_key[0] == 2.0
    assert with_override.lot(target.lot_id).override is not None


def test_build_policy_rejects_bad_band() -> None:
    with pytest.raises(ValueError, match="band floor"):
        build_policy(policy_id="bad", band_floor_by_class={"VIP": "urgent"})


def test_policy_changes_content_hash() -> None:
    baseline = _small_baseline(4)
    plain = from_baseline(baseline)
    policy = build_policy(
        policy_id="policy/hash",
        band_floor_by_class={"VIP": "behind", "hot": "behind"},
    )
    shifted = from_baseline(baseline, policy=policy)
    assert plain.content_hash != shifted.content_hash


def test_policy_mappings_are_frozen_and_hash_is_checked() -> None:
    policy = build_policy(
        policy_id="policy/frozen",
        band_floor_by_class={"normal": "critical"},
    )
    with pytest.raises(TypeError):
        policy.band_floor_by_class["hot"] = "critical"  # type: ignore[index]
    # A supplied hash that does not match the contents is refused at
    # construction: a forged-hash pack cannot exist (owner ruling 2026-12-19).
    with pytest.raises(ValueError, match="content_hash"):
        PriorityPolicyPack(
            policy_id="policy/frozen",
            band_floor_by_class={"normal": "critical", "hot": "critical"},
            content_hash=policy.content_hash,
        )


def test_policy_construction_validates_and_freezes() -> None:
    # Mutable input is copied: later mutation does not reach the pack.
    bands = {"normal": "critical"}
    pack = PriorityPolicyPack(policy_id="policy/copy", band_floor_by_class=bands)
    bands["hot"] = "critical"
    assert dict(pack.band_floor_by_class) == {"normal": "critical"}
    assert pack.content_hash.startswith("sha256:")
    # Out-of-domain values cannot be constructed at all.
    for bad in (
        dict(class_tier_ceil_by_class={"normal": -5}),
        dict(class_tier_ceil_by_class={"normal": True}),
        dict(class_tier_ceil_by_class={"normal": float("nan")}),
        dict(band_floor_by_class={"normal": "urgent"}),
        dict(band_floor_by_class={"": "critical"}),
        dict(policy_id=""),
        dict(content_hash="sha256:forged"),
    ):
        with pytest.raises(ValueError):
            PriorityPolicyPack(**{"policy_id": "policy/bad", **bad})  # type: ignore[arg-type]
