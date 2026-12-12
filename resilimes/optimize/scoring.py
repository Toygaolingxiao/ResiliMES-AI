"""Score every candidate with the profile's factors, then break ties stably."""

from __future__ import annotations

from dataclasses import dataclass, replace

from resilimes.optimize.factors import (
    FACTORS,
    Candidate,
    FactorScore,
    ScoreContext,
    factor_order,
    make_context,
)
from resilimes.optimize.objectives import lex_key


@dataclass(frozen=True)
class ScoredCandidate:
    candidate: Candidate
    factors: tuple[FactorScore, ...]
    total: float
    lex: tuple[float, ...]


def score_candidate(ctx: ScoreContext, candidate: Candidate) -> ScoredCandidate:
    parts: list[FactorScore] = []
    raws: dict[str, float] = {}
    for name in factor_order(ctx.profile):
        raw, note = FACTORS[name](ctx, candidate)
        weight = ctx.profile.weight_of(name)
        parts.append(
            FactorScore(
                name=name,
                raw=raw,
                weight=weight,
                contribution=weight * raw,
                note=note,
            )
        )
        raws[name] = raw
    total = sum(part.contribution for part in parts)
    return ScoredCandidate(
        candidate=candidate,
        factors=tuple(parts),
        total=total,
        lex=lex_key(raws, ctx.profile),
    )


def _sort_key(item: ScoredCandidate, lexicographic: bool) -> tuple[float, ...]:
    head = tuple(-value for value in item.lex) if lexicographic else (-item.total,)
    return (*head, item.candidate.ready_sec, float(item.candidate.lot))


def rank_candidates(ctx: ScoreContext) -> tuple[ScoredCandidate, ...]:
    scored = [score_candidate(ctx, candidate) for candidate in ctx.candidates if candidate.eligible]
    lexicographic = ctx.profile.method == "lexicographic"
    return tuple(sorted(scored, key=lambda item: _sort_key(item, lexicographic)))


def _hypothesize(ctx: ScoreContext, chosen: Candidate) -> ScoreContext:
    """Tool recipe becomes ``chosen``'s recipe; that recipe's queue loses one."""
    updated: list[Candidate] = []
    for candidate in ctx.candidates:
        match = candidate.recipe == chosen.recipe
        queued = candidate.batch_queued
        if match and candidate.lot != chosen.lot:
            queued = max(0, queued - 1)
        updated.append(
            replace(
                candidate,
                recipe_match=match,
                setup_sec=0.0 if match else candidate.setup_sec,
                batch_queued=queued,
            )
        )
    return make_context(ctx.now, ctx.tool, ctx.profile, updated)


def _better(left: ScoredCandidate, right: ScoredCandidate, lexicographic: bool) -> bool:
    return _sort_key(left, lexicographic) < _sort_key(right, lexicographic)


def select_one(ctx: ScoreContext) -> ScoredCandidate | None:
    """Best candidate. Depth-1 lookahead rescores the shortlist after a hypothetical start."""
    ranked = rank_candidates(ctx)
    if not ranked:
        return None
    if ctx.profile.lookahead_depth == 0:
        return ranked[0]
    shortlist = ranked[: ctx.profile.lookahead_width]
    lexicographic = ctx.profile.method == "lexicographic"
    best: ScoredCandidate | None = None
    best_post: ScoredCandidate | None = None
    for item in shortlist:
        hypothetical = rank_candidates(_hypothesize(ctx, item.candidate))
        post = next(
            (scored for scored in hypothetical if scored.candidate.lot == item.candidate.lot),
            None,
        )
        if post is None:
            continue
        if best is None or best_post is None or _better(post, best_post, lexicographic):
            best = item
            best_post = post
    return best if best is not None else ranked[0]
