"""Built-in dispatch factors. A larger raw value is more urgent.

Coefficients that look like tuning knobs (ATC k, slack scale) come from the
weight profile, not from literals inside the formulas.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from resilimes.optimize.config import FACTOR_NAMES, WeightProfile

QTIME_LATE_SCORE = 1_000_000.0
_EPS = 1e-9


@dataclass(frozen=True)
class Candidate:
    lot: int
    step: int
    family: int
    recipe: int
    ready_sec: float
    proc_sec: float
    due_sec: float
    priority_tier: int
    setup_sec: float
    remaining_sec: float
    recipe_match: bool = False
    batch_queued: int = 0
    batch_min: int = 1
    batch_max: int = 1
    downstream_wip: float = 0.0
    downstream_target: float = 0.0
    qtime_slack: float | None = None
    qtime_need: float | None = None
    qtime_window_id: str | None = None
    eligible: bool = True


@dataclass(frozen=True)
class ScoreContext:
    now: float
    tool: int
    profile: WeightProfile
    candidates: tuple[Candidate, ...]
    p_bar: float


@dataclass(frozen=True)
class FactorScore:
    name: str
    raw: float
    weight: float
    contribution: float
    note: str = ""


FactorFn = Callable[[ScoreContext, Candidate], tuple[float, str]]


def _due_slack(ctx: ScoreContext, candidate: Candidate) -> float:
    return candidate.due_sec - ctx.now - candidate.remaining_sec


def _priority(ctx: ScoreContext, candidate: Candidate) -> tuple[float, str]:
    del ctx
    return float(2 - candidate.priority_tier), f"tier={candidate.priority_tier}"


def _due(ctx: ScoreContext, candidate: Candidate) -> tuple[float, str]:
    slack = _due_slack(ctx, candidate)
    return -slack / ctx.profile.slack_scale_sec, f"slack_sec={slack}"


def _cr(ctx: ScoreContext, candidate: Candidate) -> tuple[float, str]:
    remaining = candidate.remaining_sec if candidate.remaining_sec > _EPS else _EPS
    ratio = (candidate.due_sec - ctx.now) / remaining
    return -ratio, f"cr={ratio}"


def _atc(ctx: ScoreContext, candidate: Candidate) -> tuple[float, str]:
    slack = _due_slack(ctx, candidate)
    proc = candidate.proc_sec if candidate.proc_sec > _EPS else _EPS
    p_bar = ctx.p_bar if ctx.p_bar > _EPS else _EPS
    raw = (1.0 / proc) * math.exp(-max(slack, 0.0) / (ctx.profile.atc_k * p_bar))
    return raw, f"k={ctx.profile.atc_k}"


def _qtime(ctx: ScoreContext, candidate: Candidate) -> tuple[float, str]:
    del ctx
    if candidate.qtime_slack is None:
        return 0.0, ""
    note = candidate.qtime_window_id or ""
    if candidate.qtime_slack <= 0:
        return QTIME_LATE_SCORE, note
    need = candidate.qtime_need if candidate.qtime_need and candidate.qtime_need > _EPS else _EPS
    qtcr = candidate.qtime_slack / need
    return -qtcr, note


def _starvation(ctx: ScoreContext, candidate: Candidate) -> tuple[float, str]:
    del ctx
    target = candidate.downstream_target
    if target <= 0:
        return 0.0, ""
    raw = max(0.0, target - candidate.downstream_wip) / target
    return raw, f"wip={candidate.downstream_wip}"


def _setup(ctx: ScoreContext, candidate: Candidate) -> tuple[float, str]:
    del ctx
    raw = 1.0 if candidate.recipe_match else 0.0
    return raw, f"setup_sec={candidate.setup_sec}"


def _batch(ctx: ScoreContext, candidate: Candidate) -> tuple[float, str]:
    del ctx
    if candidate.batch_queued <= 0 or candidate.batch_max <= 0:
        return 0.0, ""
    return candidate.batch_queued / max(candidate.batch_max, 1), f"queued={candidate.batch_queued}"


FACTORS: dict[str, FactorFn] = {
    "priority": _priority,
    "due_slack": _due,
    "cr": _cr,
    "atc": _atc,
    "qtime_urgency": _qtime,
    "downstream_starvation": _starvation,
    "setup_affinity": _setup,
    "batch_fill": _batch,
}


def factor_order(profile: WeightProfile) -> tuple[str, ...]:
    """Profile order first, then any built-in the profile does not name."""
    named = [name for name, _weight in profile.weights if name in FACTORS]
    rest = [name for name in FACTOR_NAMES if name not in named]
    return tuple(named + rest)


def make_context(
    now: float,
    tool: int,
    profile: WeightProfile,
    candidates: tuple[Candidate, ...] | list[Candidate],
) -> ScoreContext:
    procs = [candidate.proc_sec for candidate in candidates]
    p_bar = sum(procs) / len(procs) if procs else 1.0
    return ScoreContext(
        now=now,
        tool=tool,
        profile=profile,
        candidates=tuple(candidates),
        p_bar=p_bar,
    )
