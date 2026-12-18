"""PriorityView: P4 handoff to Scheduling / RTD (#176 / #181).

Built from PlanningBaseline + optional PriorityPolicyPack + OverrideRecords.
With empty policy and no overrides, band/rank match
``priority_from_lot_baseline`` bit-for-bit.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from resilimes.explain.schema import canonical_json
from resilimes.priority.bands import band_index
from resilimes.priority.override import (
    OverrideRecord,
    active_override,
    class_name_for_tier,
    tier_from_order_class,
    validate_override,
)
from resilimes.priority.policy import (
    PriorityPolicyPack,
    apply_band_floor,
    apply_class_tier_ceil,
    empty_policy,
    validate_policy,
)
from resilimes.priority.tiers import class_tier

# Planning is imported inside builders so ``priority.__init__`` → ``kernel.score``
# → ``priority`` does not cycle through ``planning.baseline``.


@dataclass(frozen=True)
class LotPriorityView:
    """One lot's effective priority after policy / manual override."""

    lot_id: str
    band: str
    rank: tuple[float, ...]
    parts: dict[str, Any]
    urgency_key: tuple[float, ...]
    baseline_band: str
    baseline_rank: tuple[float, ...]
    override: OverrideRecord | None
    as_of: float
    expires_at: float | None

    def public(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["rank"] = list(self.rank)
        payload["urgency_key"] = list(self.urgency_key)
        payload["baseline_rank"] = list(self.baseline_rank)
        if self.override is not None:
            payload["override"] = self.override.public()
        return payload


@dataclass(frozen=True)
class PriorityView:
    """Whole-plant priority view handed to Scheduling / RTD."""

    scenario_id: str
    as_of: float
    plan_seq: int
    baseline_hash: str
    lots: tuple[LotPriorityView, ...]
    content_hash: str
    policy_id: str = "policy/empty"
    policy_hash: str = ""

    def lot(self, lot_id: str) -> LotPriorityView:
        for item in self.lots:
            if item.lot_id == lot_id:
                return item
        raise KeyError(lot_id)

    def find(self, lot_id: str) -> LotPriorityView | None:
        for item in self.lots:
            if item.lot_id == lot_id:
                return item
        return None

    def public(self) -> dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "as_of": self.as_of,
            "plan_seq": self.plan_seq,
            "baseline_hash": self.baseline_hash,
            "policy_id": self.policy_id,
            "policy_hash": self.policy_hash,
            "content_hash": self.content_hash,
            "lots": [item.public() for item in self.lots],
        }


def urgency_key_of(
    *,
    order_class: str,
    band: str,
    plan_rank: float | int,
    class_tier_value: int | None = None,
) -> tuple[float, ...]:
    """Lexicographic key Scheduling may consume: class → band → plan rank."""
    tier = float(class_tier(order_class) if class_tier_value is None else class_tier_value)
    return (tier, float(band_index(band)), float(plan_rank))


def _hash_payload(payload: dict[str, Any]) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def _apply_policy_and_override(
    item: Any,
    *,
    as_of: float,
    policy: PriorityPolicyPack,
    override: OverrideRecord | None,
) -> LotPriorityView:
    from resilimes.planning.bridge import priority_from_lot_baseline

    base = priority_from_lot_baseline(item)
    band = base.band
    rank = base.rank
    parts = dict(base.parts)
    parts["baseline_band"] = base.band
    parts["baseline_rank"] = float(base.rank[0]) if base.rank else 0.0
    order_class = item.order_class
    tier_value = tier_from_order_class(order_class)
    expires_at: float | None = None

    # 1) Shift policy (between baseline and lot override).
    floor = policy.band_floor_by_class.get(order_class)
    band_after_policy = apply_band_floor(band=band, floor=floor)
    ceil = policy.class_tier_ceil_by_class.get(order_class)
    tier_after_policy = apply_class_tier_ceil(tier=tier_value, ceil=ceil)
    if band_after_policy != band or tier_after_policy != tier_value:
        parts["policy_id"] = policy.policy_id
        parts["policy_hash"] = policy.content_hash
        if band_after_policy != band:
            parts["policy_band_floor"] = floor
            parts["band_before_policy"] = band
        if tier_after_policy != tier_value:
            parts["policy_class_tier_ceil"] = ceil
            parts["class_tier_before_policy"] = tier_value
    band = band_after_policy
    tier_value = tier_after_policy
    if tier_value != tier_from_order_class(order_class):
        order_class = class_name_for_tier(tier_value)
        parts["order_class"] = order_class
        parts["class_tier"] = tier_value
    if band != base.band:
        parts["band_index"] = band_index(band)

    # 2) Lot override wins over policy for the fields it sets.
    if override is not None:
        validate_override(override)
        expires_at = override.expires_at
        parts["override_id"] = override.override_id
        parts["override_kind"] = override.kind
        parts["override_value"] = override.value
        parts["override_reason"] = override.reason
        parts["override_operator"] = override.operator
        if override.kind == "band":
            band = str(override.value)
            parts["band_index"] = band_index(band)
        elif override.kind == "rank":
            rank = (float(override.value),)
            parts["plan_rank"] = float(override.value)
            parts["rank"] = float(override.value)
        elif override.kind == "class_tier":
            tier_value = int(override.value)
            order_class = class_name_for_tier(tier_value)
            parts["order_class"] = order_class
            parts["class_tier"] = tier_value

    plan_rank = float(rank[0]) if rank else float(item.rank)
    key = urgency_key_of(
        order_class=order_class,
        band=band,
        plan_rank=plan_rank,
        class_tier_value=tier_value,
    )
    parts["urgency_key"] = key
    return LotPriorityView(
        lot_id=item.lot_id,
        band=band,
        rank=rank,
        parts=parts,
        urgency_key=key,
        baseline_band=base.band,
        baseline_rank=base.rank,
        override=override,
        as_of=as_of,
        expires_at=expires_at,
    )


def from_baseline(
    baseline: Any,
    *,
    overrides: Sequence[OverrideRecord] | None = None,
    policy: PriorityPolicyPack | None = None,
    as_of: float | None = None,
) -> PriorityView:
    """Freeze a PriorityView from baseline, optional shift policy, and overrides.

    Every override must name a lot that exists in the baseline: an unknown
    lot_id raises ``ValueError`` before anything is built, instead of the
    record being silently dropped (owner ruling 2026-12-19).
    """
    moment = baseline.as_of if as_of is None else as_of
    if (
        isinstance(moment, bool)
        or not isinstance(moment, (int, float))
        or not math.isfinite(moment)
    ):
        raise ValueError(f"as_of must be a finite number, got {moment!r}")
    pack = empty_policy() if policy is None else validate_policy(policy)
    records: tuple[OverrideRecord, ...] = tuple(overrides or ())
    for record in records:
        validate_override(record)
    known_lots = {item.lot_id for item in baseline.lots}
    unknown = sorted({record.lot_id for record in records} - known_lots)
    if unknown:
        raise ValueError(
            f"override lot_id not in baseline: {', '.join(unknown)}; "
            "refusing to drop the record silently"
        )

    lots = tuple(
        _apply_policy_and_override(
            item,
            as_of=moment,
            policy=pack,
            override=active_override(records, lot_id=item.lot_id, as_of=moment),
        )
        for item in baseline.lots
    )
    draft = {
        "scenario_id": baseline.scenario_id,
        "as_of": moment,
        "plan_seq": baseline.plan_seq,
        "baseline_hash": baseline.content_hash,
        "policy_id": pack.policy_id,
        "policy_hash": pack.content_hash,
        "lots": [item.public() for item in lots],
    }
    return PriorityView(
        scenario_id=baseline.scenario_id,
        as_of=moment,
        plan_seq=baseline.plan_seq,
        baseline_hash=baseline.content_hash,
        lots=lots,
        content_hash=_hash_payload(draft),
        policy_id=pack.policy_id,
        policy_hash=pack.content_hash,
    )


def apply_overrides(
    baseline: Any,
    overrides: Iterable[OverrideRecord],
    *,
    policy: PriorityPolicyPack | None = None,
    as_of: float | None = None,
) -> PriorityView:
    """Convenience alias: build a view with the given override set."""
    return from_baseline(baseline, overrides=tuple(overrides), policy=policy, as_of=as_of)
