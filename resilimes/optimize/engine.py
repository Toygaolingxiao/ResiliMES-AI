"""Mode switch. ``off`` returns without scoring. Exact and DRL fall back here until those modes are linked.

Fallback is the heuristic score with ``source='fallback'``. The default
simulator does not call ``dispatch``.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from resilimes.optimize.config import EngineConfig
from resilimes.optimize.explain_bridge import DecisionProvenance
from resilimes.optimize.factors import ScoreContext
from resilimes.optimize.heuristic import choose
from resilimes.optimize.qtime_graph import Propagation
from resilimes.optimize.scoring import rank_candidates


@dataclass(frozen=True)
class DispatchOutcome:
    used: bool
    lot: int | None
    source: str
    provenance: DecisionProvenance | None
    ranked: tuple[int, ...]


def dispatch(
    config: EngineConfig,
    ctx: ScoreContext | None = None,
    *,
    propagation: Propagation | None = None,
) -> DispatchOutcome:
    """One opt-in decision. ``mode='off'`` does not look at candidates."""
    if config.mode == "off":
        return DispatchOutcome(False, None, "off", None, ())
    if ctx is None:
        raise ValueError("dispatch needs a score context when the engine is on")
    profile_hash = ctx.profile.content_hash()
    selected, provenance = choose(ctx, profile_hash=profile_hash, propagation=propagation)
    ranked = tuple(item.candidate.lot for item in rank_candidates(ctx))
    lot = None if selected is None else selected.candidate.lot
    if config.mode == "heuristic":
        return DispatchOutcome(True, lot, "rule", provenance, ranked)
    reason = "unavailable"
    fallback = replace(
        provenance,
        source="fallback",
        fallback_reason=reason,
        tier="recorded",
    )
    return DispatchOutcome(True, lot, "fallback", fallback, ranked)
