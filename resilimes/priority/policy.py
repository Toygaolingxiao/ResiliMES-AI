"""Shift-level PriorityPolicyPack: floors applied before lot overrides (#181).

Discrete only — band floor and class-tier ceiling by order_class. Empty pack
is a no-op so default KPI / bridge parity stays intact.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from resilimes.explain.schema import canonical_json
from resilimes.priority.bands import BANDS, band_index


def _hash_payload(payload: dict[str, Any]) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class PriorityPolicyPack:
    """Versioned shift policy for PriorityView construction.

    ``band_floor_by_class``: lots of that order_class may not be *less* urgent
    than the named band (band_index may only move toward critical).

    ``class_tier_ceil_by_class``: effective class_tier becomes
    ``min(current, ceil)`` (smaller tier = more urgent).
    """

    policy_id: str
    band_floor_by_class: Mapping[str, str] = field(default_factory=dict)
    class_tier_ceil_by_class: Mapping[str, int] = field(default_factory=dict)
    content_hash: str = ""

    def public(self) -> dict[str, Any]:
        return {
            "policy_id": self.policy_id,
            "band_floor_by_class": dict(sorted(self.band_floor_by_class.items())),
            "class_tier_ceil_by_class": {
                key: self.class_tier_ceil_by_class[key]
                for key in sorted(self.class_tier_ceil_by_class)
            },
            "content_hash": self.content_hash,
        }


def empty_policy(*, policy_id: str = "policy/empty") -> PriorityPolicyPack:
    """Identity pack: no floors, stable hash."""
    return build_policy(policy_id=policy_id)


def build_policy(
    *,
    policy_id: str,
    band_floor_by_class: Mapping[str, str] | None = None,
    class_tier_ceil_by_class: Mapping[str, int] | None = None,
) -> PriorityPolicyPack:
    """Validate and freeze a policy pack with content hash."""
    if not str(policy_id).strip():
        raise ValueError("policy_id is required")
    bands = dict(band_floor_by_class or {})
    tiers = dict(class_tier_ceil_by_class or {})
    for order_class, band in bands.items():
        if not str(order_class).strip():
            raise ValueError("band_floor_by_class keys must be non-empty")
        if band not in BANDS:
            raise ValueError(f"band floor must be one of {BANDS}, got {band!r}")
    for order_class, tier in tiers.items():
        if not str(order_class).strip():
            raise ValueError("class_tier_ceil_by_class keys must be non-empty")
        if not isinstance(tier, int) or isinstance(tier, bool) or tier not in (0, 1, 2):
            raise ValueError(
                f"class_tier ceil for {order_class!r} must be 0, 1, or 2; got {tier!r}"
            )
    bands_sorted: dict[str, str] = dict(sorted(bands.items()))
    tiers_sorted: dict[str, int] = {key: tiers[key] for key in sorted(tiers)}
    draft: dict[str, Any] = {
        "policy_id": policy_id,
        "band_floor_by_class": bands_sorted,
        "class_tier_ceil_by_class": tiers_sorted,
    }
    return PriorityPolicyPack(
        policy_id=policy_id,
        band_floor_by_class=MappingProxyType(bands_sorted),
        class_tier_ceil_by_class=MappingProxyType(tiers_sorted),
        content_hash=_hash_payload(draft),
    )


def validate_policy(pack: PriorityPolicyPack) -> PriorityPolicyPack:
    """Return a frozen copy, refusing invalid or hash-stale packs.

    ``build_policy`` is the normal constructor, but the dataclass can
    also be built directly. Rebuilding here keeps a hand-built or
    mutated pack from entering a PriorityView under a hash that no
    longer describes its contents.
    """
    rebuilt = build_policy(
        policy_id=pack.policy_id,
        band_floor_by_class=dict(pack.band_floor_by_class),
        class_tier_ceil_by_class=dict(pack.class_tier_ceil_by_class),
    )
    if rebuilt.content_hash != pack.content_hash:
        raise ValueError(
            "policy content_hash does not match policy contents; build the pack with build_policy()"
        )
    return rebuilt


def apply_band_floor(*, band: str, floor: str | None) -> str:
    """Keep the more urgent of ``band`` and ``floor`` (lower band_index wins)."""
    if floor is None:
        return band
    if band_index(floor) < band_index(band):
        return floor
    return band


def apply_class_tier_ceil(*, tier: int, ceil: int | None) -> int:
    """``min(tier, ceil)`` when ceil is set (smaller = more urgent)."""
    if ceil is None:
        return tier
    return min(tier, ceil)
