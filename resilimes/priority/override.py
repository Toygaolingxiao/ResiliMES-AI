"""Manual priority overrides: an append-only log of band / rank / class_tier
changes with audit fields (#176 P4).

Contract (owner ruling 2026-12-19):

1. **No revocation.** The log only appends; the newest active record for a
   lot wins. To change a priority back, append a new record — every change,
   including the change back, stays in the log. There is no revoke entry
   point and no ``revoked_at`` field.
2. **Schema/format is fixed at the door.** A record is validated when it is
   constructed; anomalous values (NaN/inf times, inverted windows, bool or
   string where a number belongs, out-of-domain values) cannot be stored at
   all — construction raises ``ValueError``.
3. **Unknown lots are refused loudly.** Applying records to a baseline that
   does not contain the lot raises instead of silently dropping the record
   (enforced in ``view.from_baseline``).

Overrides sit above PlanningBaseline and below hard safety gates. They never
touch continuous scores — only discrete band, plan rank, or class tier.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from typing import Any, Literal

from resilimes.priority.bands import BANDS
from resilimes.priority.tiers import CLASS_TIER

OverrideKind = Literal["band", "rank", "class_tier"]

_KIND_VALUES = frozenset({"band", "rank", "class_tier"})
_TIER_TO_CLASS = {0: "VIP", 1: "hot", 2: "normal"}


def _require_text(name: str, value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} is required and must be a non-empty string")
    return value


def _require_finite_time(name: str, value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number, got {type(value).__name__}")
    moment = float(value)
    if not math.isfinite(moment):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return moment


def _validate_fields(
    *,
    override_id: Any,
    lot_id: Any,
    kind: Any,
    value: Any,
    reason: Any,
    operator: Any,
    created_at: Any,
    expires_at: Any,
) -> None:
    _require_text("override_id", override_id)
    _require_text("lot_id", lot_id)
    _require_text("reason", reason)
    _require_text("operator", operator)
    if kind not in _KIND_VALUES:
        raise ValueError(f"unknown override kind: {kind!r}")
    if kind == "band":
        if value not in BANDS:
            raise ValueError(f"band must be one of {BANDS}, got {value!r}")
    elif kind == "rank":
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError("rank override value must be an int")
        if value < 0:
            raise ValueError("rank override must be >= 0")
    elif kind == "class_tier":
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError("class_tier override value must be an int")
        if value not in (0, 1, 2):
            raise ValueError("class_tier must be 0 (VIP), 1 (hot), or 2 (normal)")
    created = _require_finite_time("created_at", created_at)
    if expires_at is not None:
        expires = _require_finite_time("expires_at", expires_at)
        if expires <= created:
            raise ValueError("expires_at must be after created_at")


@dataclass(frozen=True)
class OverrideRecord:
    """One auditable manual adjustment for a lot.

    Construction is validation: an invalid record cannot exist. The log is
    append-only and there is no revocation — append a newer record to change
    a priority back.
    """

    override_id: str
    lot_id: str
    kind: OverrideKind
    value: str | int
    reason: str
    operator: str
    created_at: float
    expires_at: float | None = None

    def __post_init__(self) -> None:
        _validate_fields(
            override_id=self.override_id,
            lot_id=self.lot_id,
            kind=self.kind,
            value=self.value,
            reason=self.reason,
            operator=self.operator,
            created_at=self.created_at,
            expires_at=self.expires_at,
        )

    def public(self) -> dict[str, Any]:
        return asdict(self)

    def active_at(self, as_of: float) -> bool:
        """True when the override applies at ``as_of`` (created, not expired)."""
        moment = _require_finite_time("as_of", as_of)
        if self.created_at > moment:
            return False
        return not (self.expires_at is not None and self.expires_at <= moment)


def validate_override(record: OverrideRecord) -> None:
    """Re-validate a record's fields before it enters a view.

    Construction already validates; this catches objects tampered with after
    construction (e.g. via ``object.__setattr__``).
    """
    if not isinstance(record, OverrideRecord):
        raise ValueError(f"expected OverrideRecord, got {type(record).__name__}")
    _validate_fields(
        override_id=record.override_id,
        lot_id=record.lot_id,
        kind=record.kind,
        value=record.value,
        reason=record.reason,
        operator=record.operator,
        created_at=record.created_at,
        expires_at=record.expires_at,
    )


def active_override(
    records: Iterable[OverrideRecord],
    *,
    lot_id: str,
    as_of: float,
) -> OverrideRecord | None:
    """Newest active override for ``lot_id`` at ``as_of``, or None.

    The log is append-only: the newest active record wins, so changing a
    priority back means appending a newer record. Ties on ``created_at``
    break by ``override_id`` (lexicographically larger wins) for determinism.
    """
    moment = _require_finite_time("as_of", as_of)
    chosen: OverrideRecord | None = None
    for record in records:
        if record.lot_id != lot_id:
            continue
        validate_override(record)
        if not record.active_at(moment):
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
