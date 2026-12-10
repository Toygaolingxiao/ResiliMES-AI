"""Manual priority overrides: band / rank / class_tier with audit fields (#176 P4).

Overrides sit above PlanningBaseline and below hard safety gates. They never
touch continuous scores — only discrete band, plan rank, or class tier.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Iterable, Literal

from resilimes.priority.bands import BANDS
from resilimes.priority.tiers import CLASS_TIER

OverrideKind = Literal["band", "rank", "class_tier"]

_KIND_VALUES = frozenset({"band", "rank", "class_tier"})
_TIER_TO_CLASS = {0: "VIP", 1: "hot", 2: "normal"}


@dataclass(frozen=True)
class OverrideRecord:
    """One auditable manual adjustment for a lot."""

    override_id: str
    lot_id: str
    kind: OverrideKind
    value: str | int
    reason: str
    operator: str
    created_at: float
    expires_at: float | None = None
    revoked_at: float | None = None

    def public(self) -> dict[str, Any]:
        return asdict(self)

    def active_at(self, as_of: float) -> bool:
        """True when the override applies at ``as_of`` (not revoked, not expired)."""
        if self.revoked_at is not None and self.revoked_at <= as_of:
            return False
        if self.created_at > as_of:
            return False
        if self.expires_at is not None and self.expires_at <= as_of:
            return False
        return True


def validate_override(record: OverrideRecord) -> None:
    """Reject incomplete or out-of-domain overrides before they enter a view."""
    if not record.override_id.strip():
        raise ValueError("override_id is required")
    if not record.lot_id.strip():
        raise ValueError("lot_id is required")
    if record.kind not in _KIND_VALUES:
        raise ValueError(f"unknown override kind: {record.kind!r}")
    if not str(record.reason).strip():
        raise ValueError("reason is required")
    if not str(record.operator).strip():
        raise ValueError("operator is required")
    if record.kind == "band":
        if record.value not in BANDS:
            raise ValueError(f"band must be one of {BANDS}, got {record.value!r}")
    elif record.kind == "rank":
        if not isinstance(record.value, int) or isinstance(record.value, bool):
            raise ValueError("rank override value must be an int")
        if record.value < 0:
            raise ValueError("rank override must be >= 0")
    elif record.kind == "class_tier":
        if not isinstance(record.value, int) or isinstance(record.value, bool):
            raise ValueError("class_tier override value must be an int")
        if record.value not in (0, 1, 2):
            raise ValueError("class_tier must be 0 (VIP), 1 (hot), or 2 (normal)")
    if record.expires_at is not None and record.expires_at <= record.created_at:
        raise ValueError("expires_at must be after created_at")
    if record.revoked_at is not None and record.revoked_at < record.created_at:
        raise ValueError("revoked_at must be on or after created_at")


def revoke_override(record: OverrideRecord, *, revoked_at: float) -> OverrideRecord:
    """Return a copy marked revoked (append-only style: callers keep both if needed)."""
    if revoked_at < record.created_at:
        raise ValueError("revoked_at must be on or after created_at")
    return OverrideRecord(
        override_id=record.override_id,
        lot_id=record.lot_id,
        kind=record.kind,
        value=record.value,
        reason=record.reason,
        operator=record.operator,
        created_at=record.created_at,
        expires_at=record.expires_at,
        revoked_at=revoked_at,
    )


def active_override(
    records: Iterable[OverrideRecord],
    *,
    lot_id: str,
    as_of: float,
) -> OverrideRecord | None:
    """Newest active override for ``lot_id`` at ``as_of``, or None."""
    chosen: OverrideRecord | None = None
    for record in records:
        if record.lot_id != lot_id:
            continue
        validate_override(record)
        if not record.active_at(as_of):
            continue
        if chosen is None or record.created_at >= chosen.created_at:
            if (
                chosen is not None
                and record.created_at == chosen.created_at
                and record.override_id < chosen.override_id
            ):
                continue
            chosen = record
    return chosen


def class_name_for_tier(tier: int) -> str:
    """Stable label for a class_tier override value."""
    return _TIER_TO_CLASS[tier]


def tier_from_order_class(order_class: str) -> int:
    return CLASS_TIER.get(order_class, 2)
