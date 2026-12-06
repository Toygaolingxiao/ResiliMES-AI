"""P4 priority package: unified band + rank for planning and dispatch.

Canonical home for ``class_tier``, ``tiered_key``, and ``band_of``.
``kernel.score`` and ``smt.planning`` re-export the same callables.
"""

from resilimes.priority.api import Priority, plan_lot_priority, priority
from resilimes.priority.bands import BANDS, band_index, band_of
from resilimes.priority.tiers import CLASS_TIER, class_tier, tiered_key

__all__ = [
    "BANDS",
    "CLASS_TIER",
    "Priority",
    "band_index",
    "band_of",
    "class_tier",
    "plan_lot_priority",
    "priority",
    "tiered_key",
]
