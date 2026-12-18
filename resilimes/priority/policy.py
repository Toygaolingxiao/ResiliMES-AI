"""Shift-level PriorityPolicyPack: floors applied before lot overrides (#181).

Discrete only — band floor and class-tier ceiling by order_class. Empty pack
is a no-op so default KPI / bridge parity stays intact.

Contract (owner ruling 2026-12-19): schema/format is fixed at the door.
Construction is validation — a pack with out-of-domain values, mutable
mappings, or a ``content_hash`` that does not match its contents cannot be
constructed at all, whether via ``build_policy`` or directly.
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


def _validate_and_freeze(
    *,
    policy_id: Any,
    band_floor_by_class: Any,
    class_tier_ceil_by_class: Any,
) -> tuple[Mapping[str, str], Mapping[str, int], str]:
    """Validate raw fields; return frozen mappings and the content hash."""
    if not isinstance(policy_id, str) or not policy_id.strip():
        raise ValueError("policy_id is required and must be a non-empty string")
    if not isinstance(band_floor_by_class, Mapping):
        raise ValueError("band_floor_by_class must be a mapping")
    if not isinstance(class_tier_ceil_by_class, Mapping):
        raise ValueError("class_tier_ceil_by_class must be a mapping")
    bands: dict[str, str] = {}
    for order_class, band in band_floor_by_class.items():
        if not isinstance(order_class, str) or not order_class.strip():
            raise ValueError("band_floor_by_class keys must be non-empty strings")
        if band not in BANDS:
            raise ValueError(f"band floor must be one of {BANDS}, got {band!r}")
        bands[order_class] = band
    tiers: dict[str, int] = {}
    for order_class, tier in class_tier_ceil_by_class.items():
        if not isinstance(order_class, str) or not order_class.strip():
            raise ValueError("class_tier_ceil_by_class keys must be non-empty strings")
        if not isinstance(tier, int) or isinstance(tier, bool) or tier not in (0, 1, 2):
            raise ValueError(
                f"class_tier ceil for {order_class!r} must be 0, 1, or 2; got {tier!r}"
            )
        tiers[order_class] = tier
    bands_sorted: dict[str, str] = dict(sorted(bands.items()))
    tiers_sorted: dict[str, int] = {key: tiers[key] for key in sorted(tiers)}
    draft: dict[str, Any] = {
        "policy_id": policy_id,
        "band_floor_by_class": bands_sorted,
        "class_tier_ceil_by_class": tiers_sorted,
    }
    return (
        MappingProxyType(bands_sorted),
        MappingProxyType(tiers_sorted),
        _hash_payload(draft),
    )


@dataclass(frozen=True)
class PriorityPolicyPack:
    """Versioned shift policy for PriorityView construction.

    ``band_floor_by_class``: lots of that order_class may not be *less* urgent
    than the named band (band_index may only move toward critical).

    ``class_tier_ceil_by_class``: effective class_tier becomes
    ``min(current, ceil)`` (smaller tier = more urgent).

    Construction validates and freezes: mappings are copied behind a
    read-only proxy, and ``content_hash`` is recomputed from the contents —
    a supplied hash that disagrees is refused, an empty one is filled in.
    """

    policy_id: str
    band_floor_by_class: Mapping[str, str] = field(default_factory=dict)
    class_tier_ceil_by_class: Mapping[str, int] = field(default_factory=dict)
    content_hash: str = ""

    def __post_init__(self) -> None:
        bands, tiers, computed = _validate_and_freeze(
            policy_id=self.policy_id,
            band_floor_by_class=self.band_floor_by_class,
            class_tier_ceil_by_class=self.class_tier_ceil_by_class,
        )
        if not isinstance(self.content_hash, str):
            raise ValueError("content_hash must be a string")
        if self.content_hash and self.content_hash != computed:
            raise ValueError(
                "policy content_hash does not match policy contents; "
                "the hash is computed from the contents, not supplied"
            )
        object.__setattr__(self, "band_floor_by_class", bands)
        object.__setattr__(self, "class_tier_ceil_by_class", tiers)
        object.__setattr__(self, "content_hash", computed)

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
    """Build a policy pack; construction validates, freezes, and hashes."""
    return PriorityPolicyPack(
        policy_id=policy_id,
        band_floor_by_class=dict(band_floor_by_class or {}),
        class_tier_ceil_by_class=dict(class_tier_ceil_by_class or {}),
    )


def validate_policy(pack: PriorityPolicyPack) -> PriorityPolicyPack:
    """Return a rebuilt pack, refusing invalid or hash-stale contents.

    Construction already validates; rebuilding here catches objects tampered
    with after construction (e.g. via ``object.__setattr__``) before they
    enter a PriorityView under a hash that no longer describes them.
    """
    if not isinstance(pack, PriorityPolicyPack):
        raise ValueError(f"expected PriorityPolicyPack, got {type(pack).__name__}")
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
    if band not in BANDS:
        raise ValueError(f"band must be one of {BANDS}, got {band!r}")
    if floor is None:
        return band
    if floor not in BANDS:
        raise ValueError(f"band floor must be one of {BANDS}, got {floor!r}")
    if band_index(floor) < band_index(band):
        return floor
    return band


def apply_class_tier_ceil(*, tier: int, ceil: int | None) -> int:
    """``min(tier, ceil)`` when ceil is set (smaller = more urgent)."""
    if not isinstance(tier, int) or isinstance(tier, bool) or tier not in (0, 1, 2):
        raise ValueError(f"class_tier must be 0, 1, or 2; got {tier!r}")
    if ceil is None:
        return tier
    if not isinstance(ceil, int) or isinstance(ceil, bool) or ceil not in (0, 1, 2):
        raise ValueError(f"class_tier ceil must be 0, 1, or 2; got {ceil!r}")
    return min(tier, ceil)
