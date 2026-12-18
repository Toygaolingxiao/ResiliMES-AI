"""PriorityView + OverrideRecord (#181): parity with Planning bridge, auditable overrides."""

from __future__ import annotations

import pytest

from resilimes.planning import from_planning_output, priority_from_lot_baseline
from resilimes.priority import (
    OverrideRecord,
    apply_overrides,
    from_baseline,
    urgency_key_of,
    validate_override,
)
from resilimes.priority.bands import band_index
from resilimes.priority.tiers import class_tier
from resilimes.smt.fab import load_fab
from resilimes.smt.planning import PlanInput, build_plan, plan_input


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
    assert isinstance(inp, PlanInput)
    out = build_plan(fab, inp)
    return from_planning_output(out, plan_seq=0)


def test_view_without_overrides_matches_bridge() -> None:
    baseline = _small_baseline(8)
    view = from_baseline(baseline)
    assert view.scenario_id == baseline.scenario_id
    assert view.as_of == baseline.as_of
    assert view.plan_seq == baseline.plan_seq
    assert view.baseline_hash == baseline.content_hash
    assert view.content_hash.startswith("sha256:")
    assert len(view.lots) == len(baseline.lots)
    for row in baseline.lots:
        got = view.lot(row.lot_id)
        expected = priority_from_lot_baseline(row)
        assert got.band == expected.band
        assert got.rank == expected.rank
        assert got.override is None
        assert got.baseline_band == expected.band
        assert got.baseline_rank == expected.rank
        assert got.urgency_key == urgency_key_of(
            order_class=row.order_class,
            band=row.band,
            plan_rank=row.rank,
        )
        assert got.urgency_key == (
            float(class_tier(row.order_class)),
            float(band_index(row.band)),
            float(row.rank),
        )


def test_band_override_changes_band_and_urgency_key() -> None:
    baseline = _small_baseline(4)
    target = baseline.lots[0]
    override = OverrideRecord(
        override_id="ov-band-1",
        lot_id=target.lot_id,
        kind="band",
        value="critical",
        reason="customer escalation",
        operator="op.a",
        created_at=baseline.as_of,
        expires_at=baseline.as_of + 3600.0,
    )
    view = apply_overrides(baseline, [override])
    got = view.lot(target.lot_id)
    assert got.band == "critical"
    assert got.rank == priority_from_lot_baseline(target).rank
    assert got.override == override
    assert got.baseline_band == target.band
    assert got.urgency_key[1] == float(band_index("critical"))
    assert got.expires_at == baseline.as_of + 3600.0
    # siblings untouched
    other = baseline.lots[1]
    assert view.lot(other.lot_id).override is None
    assert view.lot(other.lot_id).band == other.band


def test_rank_and_class_tier_overrides() -> None:
    baseline = _small_baseline(4)
    a, b = baseline.lots[0], baseline.lots[1]
    overrides = [
        OverrideRecord(
            override_id="ov-rank",
            lot_id=a.lot_id,
            kind="rank",
            value=0,
            reason="pin to head of band",
            operator="op.b",
            created_at=baseline.as_of,
        ),
        OverrideRecord(
            override_id="ov-tier",
            lot_id=b.lot_id,
            kind="class_tier",
            value=0,
            reason="treat as VIP for shift",
            operator="op.b",
            created_at=baseline.as_of,
            expires_at=baseline.as_of + 100.0,
        ),
    ]
    view = apply_overrides(baseline, overrides)
    assert view.lot(a.lot_id).rank == (0.0,)
    assert view.lot(a.lot_id).urgency_key[2] == 0.0
    assert view.lot(b.lot_id).parts["class_tier"] == 0
    assert view.lot(b.lot_id).parts["order_class"] == "VIP"
    assert view.lot(b.lot_id).urgency_key[0] == 0.0
    assert view.lot(b.lot_id).band == b.band


def test_expired_overrides_are_ignored() -> None:
    baseline = _small_baseline(2)
    target = baseline.lots[0]
    expired = OverrideRecord(
        override_id="ov-exp",
        lot_id=target.lot_id,
        kind="band",
        value="critical",
        reason="was urgent",
        operator="op.c",
        created_at=baseline.as_of - 100.0,
        expires_at=baseline.as_of,
    )
    view = apply_overrides(baseline, [expired])
    assert view.lot(target.lot_id).override is None
    assert view.lot(target.lot_id).band == target.band


def test_no_revocation_change_back_by_appending() -> None:
    """Owner ruling 2026-12-19: no revoke; append a newer record to change back."""
    import resilimes.priority as priority_pkg

    assert not hasattr(priority_pkg, "revoke_override")
    baseline = _small_baseline(2)
    target = baseline.lots[0]
    escalate = OverrideRecord(
        override_id="ov-up",
        lot_id=target.lot_id,
        kind="band",
        value="critical",
        reason="customer escalation",
        operator="op.c",
        created_at=baseline.as_of - 50.0,
    )
    change_back = OverrideRecord(
        override_id="ov-back",
        lot_id=target.lot_id,
        kind="band",
        value=target.band,
        reason="escalation over, back to baseline band",
        operator="op.c",
        created_at=baseline.as_of - 1.0,
    )
    # The whole log stays: both records present, newest wins.
    view = apply_overrides(baseline, [escalate, change_back])
    got = view.lot(target.lot_id)
    assert got.band == target.band
    assert got.override is not None
    assert got.override.override_id == "ov-back"
    # Order in the log does not matter; created_at decides.
    view2 = apply_overrides(baseline, [change_back, escalate])
    assert view2.lot(target.lot_id).override is not None
    assert view2.lot(target.lot_id).override.override_id == "ov-back"
    assert view2.content_hash == view.content_hash


def test_anomalous_values_cannot_be_constructed() -> None:
    """Schema/format is fixed at the door: bad values never enter the log."""
    base = dict(
        override_id="x",
        lot_id="L1",
        kind="band",
        value="critical",
        reason="probe",
        operator="op",
        created_at=0.0,
    )
    for bad in (
        dict(created_at=float("nan")),
        dict(created_at=float("inf")),
        dict(created_at="0"),
        dict(created_at=True),
        dict(expires_at=float("nan")),
        dict(expires_at=float("inf")),
        dict(expires_at=-1.0),  # inverted window
        dict(expires_at=0.0),  # empty window
        dict(kind="rank", value=True),
        dict(kind="rank", value="0"),
        dict(kind="rank", value=-1),
        dict(kind="class_tier", value=float("nan")),
        dict(reason=""),
        dict(operator=123),
        dict(lot_id=""),
    ):
        with pytest.raises(ValueError):
            OverrideRecord(**{**base, **bad})  # type: ignore[arg-type]


def test_unknown_lot_override_is_refused_loudly() -> None:
    baseline = _small_baseline(3)
    plain = from_baseline(baseline)
    ghost = OverrideRecord(
        override_id="ov-ghost",
        lot_id="NO-SUCH-LOT",
        kind="band",
        value="critical",
        reason="typo in lot id",
        operator="op.g",
        created_at=baseline.as_of,
    )
    with pytest.raises(ValueError, match="NO-SUCH-LOT"):
        apply_overrides(baseline, [ghost])
    # Nothing was built or polluted: the plain view is unchanged and a
    # subsequent valid application still works.
    assert from_baseline(baseline).content_hash == plain.content_hash
    target = baseline.lots[0]
    ok = OverrideRecord(
        override_id="ov-ok",
        lot_id=target.lot_id,
        kind="band",
        value="critical",
        reason="real lot",
        operator="op.g",
        created_at=baseline.as_of,
    )
    assert apply_overrides(baseline, [ok]).lot(target.lot_id).band == "critical"


def test_newest_active_override_wins() -> None:
    baseline = _small_baseline(2)
    target = baseline.lots[0]
    older = OverrideRecord(
        override_id="ov-old",
        lot_id=target.lot_id,
        kind="band",
        value="ahead",
        reason="old",
        operator="op.d",
        created_at=baseline.as_of - 10.0,
    )
    newer = OverrideRecord(
        override_id="ov-new",
        lot_id=target.lot_id,
        kind="band",
        value="critical",
        reason="new",
        operator="op.d",
        created_at=baseline.as_of - 1.0,
    )
    view = apply_overrides(baseline, [older, newer])
    assert view.lot(target.lot_id).band == "critical"
    assert view.lot(target.lot_id).override is not None
    assert view.lot(target.lot_id).override.override_id == "ov-new"


def test_validate_override_requires_reason_and_domain() -> None:
    with pytest.raises(ValueError, match="reason"):
        validate_override(
            OverrideRecord(
                override_id="x",
                lot_id="L1",
                kind="band",
                value="critical",
                reason="  ",
                operator="op",
                created_at=0.0,
            )
        )
    with pytest.raises(ValueError, match="band must be"):
        validate_override(
            OverrideRecord(
                override_id="x",
                lot_id="L1",
                kind="band",
                value="urgent",
                reason="bad band",
                operator="op",
                created_at=0.0,
            )
        )
    with pytest.raises(ValueError, match="class_tier must be"):
        validate_override(
            OverrideRecord(
                override_id="x",
                lot_id="L1",
                kind="class_tier",
                value=9,
                reason="bad tier",
                operator="op",
                created_at=0.0,
            )
        )


def test_content_hash_changes_when_override_applied() -> None:
    baseline = _small_baseline(3)
    plain = from_baseline(baseline)
    target = baseline.lots[0]
    overridden = apply_overrides(
        baseline,
        [
            OverrideRecord(
                override_id="ov-h",
                lot_id=target.lot_id,
                kind="rank",
                value=1,
                reason="hash probe",
                operator="op.e",
                created_at=baseline.as_of,
            )
        ],
    )
    assert plain.content_hash != overridden.content_hash
