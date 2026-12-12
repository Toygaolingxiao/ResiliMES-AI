"""P4 priority package: unified band + rank for planning and dispatch.

Canonical home for ``class_tier``, ``tiered_key``, and ``band_of``.
``kernel.score`` and ``smt.planning`` re-export the same callables.

PriorityView / OverrideRecord (#181 / #176) are the P4→P2/P3 handoff.
"""

from resilimes.priority.api import Priority, plan_lot_priority, priority
from resilimes.priority.bands import BANDS, band_index, band_of
from resilimes.priority.override import (
    OverrideRecord,
    active_override,
    revoke_override,
    validate_override,
)
from resilimes.priority.policy import (
    PriorityPolicyPack,
    build_policy,
    empty_policy,
    validate_policy,
)
from resilimes.priority.tiers import CLASS_TIER, class_tier, tiered_key
from resilimes.priority.view import (
    LotPriorityView,
    PriorityView,
    apply_overrides,
    from_baseline,
    urgency_key_of,
)

__all__ = [
    "BANDS",
    "CLASS_TIER",
    "LotPriorityView",
    "OverrideRecord",
    "Priority",
    "PriorityPolicyPack",
    "PriorityView",
    "active_override",
    "apply_overrides",
    "band_index",
    "band_of",
    "build_policy",
    "class_tier",
    "empty_policy",
    "from_baseline",
    "plan_lot_priority",
    "priority",
    "revoke_override",
    "tiered_key",
    "urgency_key_of",
    "validate_override",
    "validate_policy",
]
