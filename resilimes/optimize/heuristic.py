"""Heuristic entry: score one dispatch, or build a rolling-window schedule."""

from __future__ import annotations

from resilimes.optimize.config import WeightProfile
from resilimes.optimize.explain_bridge import DecisionProvenance, WindowBoundReport
from resilimes.optimize.factors import ScoreContext
from resilimes.optimize.improve import Job, Schedule, alns, construct, local_search
from resilimes.optimize.qtime_graph import Propagation
from resilimes.optimize.scoring import ScoredCandidate, select_one


def _window_report(scored: ScoredCandidate, prop: Propagation | None) -> WindowBoundReport | None:
    if prop is None or prop.binding_kind == "none":
        return None
    if prop.binding_kind == "due":
        return WindowBoundReport(
            window_id="",
            kind="",
            origin=-1,
            target=-1,
            limit_sec=0.0,
            slack_sec=prop.binding_slack,
            bound_kind="due",
        )
    match = next((item for item in prop.windows if item.window_id == prop.binding_window), None)
    if match is None:
        return None
    return WindowBoundReport(
        window_id=match.window_id,
        kind=match.kind,
        origin=match.origin,
        target=match.target,
        limit_sec=match.limit_sec,
        slack_sec=match.slack_sec,
        bound_kind="window",
    )


def choose(
    ctx: ScoreContext,
    *,
    profile_hash: str,
    propagation: Propagation | None = None,
) -> tuple[ScoredCandidate | None, DecisionProvenance]:
    """Pick one lot and attach a rule-score provenance."""
    selected = select_one(ctx)
    factors = () if selected is None else selected.factors
    provenance = DecisionProvenance(
        source="rule",
        profile_id=ctx.profile.profile_id,
        profile_hash=profile_hash,
        factors=factors,
        window_bound=_window_report(selected, propagation) if selected is not None else None,
        tier="recorded",
    )
    return selected, provenance


def build_schedule(
    jobs: tuple[Job, ...] | list[Job],
    profile: WeightProfile,
    *,
    seed: int,
    window_start: float = 0.0,
    frozen: frozenset[int] | None = None,
) -> Schedule:
    """Construct, local-search, then ALNS when the profile asks for it."""
    built = construct(jobs, profile, window_start=window_start)
    improved = local_search(built, jobs, profile, frozen=frozen)
    if profile.alns_iters <= 0:
        return improved
    return alns(improved, jobs, profile, seed)
