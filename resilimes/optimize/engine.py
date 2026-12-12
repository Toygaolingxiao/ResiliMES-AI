"""Mode switch. ``off`` does not score. ``exact`` solves the current queue.

``drl`` still falls back to the heuristic until a policy is linked.
A solver miss falls back to the heuristic score. The default simulator
does not call ``dispatch``.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from resilimes.optimize.config import EngineConfig
from resilimes.optimize.exact import ExactJob, ExactRequest, solve_window
from resilimes.optimize.explain_bridge import DecisionProvenance
from resilimes.optimize.factors import Candidate, ScoreContext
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
    if config.mode == "exact":
        return _exact_dispatch(config, ctx, selected_lot=lot, provenance=provenance, ranked=ranked)
    fallback = replace(
        provenance, source="fallback", fallback_reason="unavailable", tier="recorded"
    )
    return DispatchOutcome(True, lot, "fallback", fallback, ranked)


def _request_from_context(ctx: ScoreContext, config: EngineConfig) -> ExactRequest:
    """One-machine ordering of the lots waiting at this tool."""
    ranked = rank_candidates(ctx)
    jobs: list[ExactJob] = []
    warm: list[int] = []
    clock = round(ctx.now)
    for item in ranked:
        candidate: Candidate = item.candidate
        ready = round(max(candidate.ready_sec, ctx.now))
        proc = max(0, round(candidate.proc_sec))
        latest: int | None = None
        if candidate.qtime_slack is not None and candidate.qtime_slack >= 0:
            latest = max(ready, round(ctx.now + candidate.qtime_slack))
        jobs.append(
            ExactJob(
                lot=candidate.lot,
                ready_sec=ready,
                proc_sec=proc,
                due_sec=round(candidate.due_sec),
                recipe=candidate.recipe,
                weight=1,
                latest_sec=latest,
            )
        )
        warm.append(max(clock, ready))
        clock = warm[-1] + proc
    return ExactRequest(
        jobs=tuple(jobs),
        machines=1,
        seed=config.seed,
        time_limit_sec=config.exact_time_limit_sec,
        warm_start=tuple(warm),
    )


def _exact_dispatch(
    config: EngineConfig,
    ctx: ScoreContext,
    *,
    selected_lot: int | None,
    provenance: DecisionProvenance,
    ranked: tuple[int, ...],
) -> DispatchOutcome:
    request = _request_from_context(ctx, config)
    result = solve_window(request)
    if result.source != "solver":
        fallback = replace(
            provenance,
            source="fallback",
            fallback_reason=result.fallback_reason,
            tier="recorded",
        )
        return DispatchOutcome(True, selected_lot, "fallback", fallback, ranked)
    present = sorted(
        (start, job.lot)
        for start, job in zip(result.starts, request.jobs, strict=True)
        if start >= 0
    )
    chosen = selected_lot if not present else present[0][1]
    solved = replace(
        provenance,
        source="solver",
        tier="attributed",
        factors=(),
        binding=result.binding,
        fallback_reason="",
    )
    return DispatchOutcome(True, chosen, "solver", solved, ranked)
