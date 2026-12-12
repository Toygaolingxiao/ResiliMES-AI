"""Turn one opt-in decision into evidence-layer provenance.

Rule scores are recorded: they are the calculation that picked the lot.
Solver bindings are attributed: they are model constraints, not a shop-floor
cause. A fallback reason is recorded because the fallback happened.
"""

from __future__ import annotations

from dataclasses import dataclass

from resilimes.explain.factcheck import FactRegistry
from resilimes.optimize.factors import FactorScore

TIERS: tuple[str, ...] = ("recorded", "attributed", "unknown")
SOURCES: tuple[str, ...] = ("rule", "solver", "rl", "fallback")


@dataclass(frozen=True)
class WindowBoundReport:
    window_id: str
    kind: str
    origin: int
    target: int
    limit_sec: float
    slack_sec: float
    bound_kind: str


@dataclass(frozen=True)
class DecisionProvenance:
    source: str
    profile_id: str
    profile_hash: str
    factors: tuple[FactorScore, ...] = ()
    binding: tuple[tuple[str, str], ...] = ()
    window_bound: WindowBoundReport | None = None
    policy_id: str = ""
    fallback_reason: str = ""
    tier: str = "recorded"

    def __post_init__(self) -> None:
        if self.source not in SOURCES:
            raise ValueError(f"unknown provenance source {self.source}")
        if self.tier not in TIERS:
            raise ValueError(f"unknown provenance tier {self.tier}")


def tier_for(source: str, *, explaining_weights: bool = False) -> str:
    """Map a decision source onto the evidence schema's three tiers."""
    if source == "solver":
        return "attributed"
    if source == "rl" and explaining_weights:
        return "unknown"
    return "recorded"


def provenance_text(provenance: DecisionProvenance) -> str:
    """One line of ids and numbers for ``FactRegistry``. No secrets."""
    parts = [
        provenance.profile_id,
        provenance.source,
        provenance.profile_hash,
    ]
    if provenance.fallback_reason:
        parts.append(provenance.fallback_reason)
    if provenance.policy_id:
        parts.append(provenance.policy_id)
    if provenance.window_bound is not None:
        bound = provenance.window_bound
        parts.append(bound.window_id)
        parts.append(bound.kind)
        parts.append(bound.bound_kind)
        parts.append(f"{bound.slack_sec:.3f}")
        parts.append(f"{bound.limit_sec:.3f}")
    for name, value in provenance.binding:
        parts.append(name)
        parts.append(value)
    for factor in provenance.factors:
        parts.append(factor.name)
        parts.append(f"{factor.raw:.3f}")
        if factor.note:
            parts.append(factor.note)
    return " ".join(parts)


def register_provenance(registry: FactRegistry, provenance: DecisionProvenance) -> None:
    """Record the decision text under ``opt:<source>``. Explain does not import us."""
    label = f"opt:{provenance.source}"
    registry.add_text(provenance_text(provenance), source=label)
