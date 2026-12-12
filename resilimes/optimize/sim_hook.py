"""Opt-in chooser installed on a simulator. Default runs never call this.

The chooser asks the normal gates for the feasible set (``_opt_probe``),
then re-ranks that set. A batch the gates already formed is left alone.
Any error returns the gates' own choice.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from resilimes.dispatch.select import select_lots
from resilimes.optimize.config import EngineConfig, WeightProfile, dispatch_default
from resilimes.optimize.exact import ExactJob, ExactRequest, solve_window
from resilimes.optimize.factors import Candidate, make_context
from resilimes.optimize.scoring import select_one

Chooser = Callable[[Any, int, float], tuple[list[int], float | None, str]]

_EXACT_DECISION_SEC = 0.05


def install(
    sim: Any,
    mode: str,
    config: EngineConfig | None = None,
    policy: Any = None,
    profile: WeightProfile | None = None,
) -> None:
    """Attach a chooser. ``mode='off'`` removes it."""
    if mode == "off":
        sim.opt_chooser = None
        return
    sim.opt_errors = []
    sim.opt_chooser = make_chooser(
        mode,
        config or EngineConfig(mode=mode),
        policy=policy,
        profile=profile or dispatch_default(),
    )


def make_chooser(
    mode: str,
    config: EngineConfig,
    policy: Any = None,
    profile: WeightProfile | None = None,
) -> Chooser:
    weights = profile or dispatch_default()

    def chooser(sim: Any, tool: int, moment: float) -> tuple[list[int], float | None, str]:
        saved = getattr(sim, "opt_chooser", None)
        sim.opt_chooser = None
        probe: list[int] = []
        sim._opt_probe = probe
        try:
            lots, wake, reason = select_lots(sim, tool, moment)
        finally:
            sim.opt_chooser = saved
            sim._opt_probe = None
        if len(lots) != 1 or not probe:
            return list(lots), wake, reason
        try:
            if mode == "exact":
                return _exact(sim, tool, moment, probe, lots, config, weights)
            if mode == "drl" and policy is not None:
                return _drl(sim, tool, moment, probe, policy, weights)
            return _heuristic(sim, tool, moment, probe, weights)
        except Exception:
            errors = getattr(sim, "opt_errors", None)
            if isinstance(errors, list):
                errors.append("engine_error")
            return list(lots), wake, reason

    return chooser


def _candidate(sim: Any, lot: int, tool: int, moment: float) -> Candidate:
    route = sim.fab.routes[sim.fab.lot_route[lot]]
    step = sim.step[lot]
    recipe = route.recipe[step]
    proc = float(sim.piece_seconds(lot, tool))
    match = int(sim.tool_recipe[tool]) == int(recipe)
    slack = _qtime_slack(sim, lot, moment)
    return Candidate(
        lot=int(lot),
        step=int(step),
        family=int(sim.fab.tool_family[tool]),
        recipe=int(recipe),
        ready_sec=float(sim.ready[lot]),
        proc_sec=proc,
        due_sec=float(sim.due[lot]),
        priority_tier=int(sim.tier(lot)),
        setup_sec=0.0 if match else max(proc - float(route.cycle[step]), 0.0),
        remaining_sec=float(route.remain[step]),
        recipe_match=match,
        qtime_slack=slack,
        qtime_need=_qtime_need(sim, lot) if slack is not None else None,
        qtime_window_id=f"cqt-{lot}-{step}" if slack is not None else None,
    )


def _qtime_slack(sim: Any, lot: int, moment: float) -> float | None:
    target = int(sim.cqt_at[lot])
    deadline = float(sim.deadline[lot])
    if target < 0 or deadline <= 0 or int(sim.step[lot]) > target:
        return None
    return deadline - moment - _qtime_need(sim, lot)


def _qtime_need(sim: Any, lot: int) -> float:
    need = getattr(sim, "qtime_need", None)
    if callable(need):
        return float(need(lot))
    return 0.0


def _heuristic(
    sim: Any,
    tool: int,
    moment: float,
    probe: list[int],
    profile: WeightProfile,
) -> tuple[list[int], float | None, str]:
    candidates = tuple(_candidate(sim, lot, tool, moment) for lot in probe)
    chosen = select_one(make_context(moment, tool, profile, candidates))
    if chosen is None:
        return [probe[0]], None, "opt-heuristic"
    return [chosen.candidate.lot], None, "opt-heuristic"


def _exact(
    sim: Any,
    tool: int,
    moment: float,
    probe: list[int],
    default_lots: list[int],
    config: EngineConfig,
    profile: WeightProfile,
) -> tuple[list[int], float | None, str]:
    if len(probe) > 12:
        return _heuristic(sim, tool, moment, probe, profile)
    jobs: list[ExactJob] = []
    for lot in probe:
        cand = _candidate(sim, lot, tool, moment)
        ready = max(0, round(max(cand.ready_sec, moment)))
        latest = None
        if cand.qtime_slack is not None and cand.qtime_slack >= 0:
            latest = max(ready, round(moment + cand.qtime_slack))
        jobs.append(
            ExactJob(
                lot=cand.lot,
                ready_sec=ready,
                proc_sec=max(0, round(cand.proc_sec)),
                due_sec=round(cand.due_sec),
                recipe=cand.recipe,
                latest_sec=latest,
            )
        )
    result = solve_window(
        ExactRequest(
            jobs=tuple(jobs),
            machines=1,
            seed=config.seed,
            time_limit_sec=min(config.exact_time_limit_sec, _EXACT_DECISION_SEC),
        )
    )
    if result.source != "solver":
        return _heuristic(sim, tool, moment, probe, profile)
    present = [
        (start, job.lot) for start, job in zip(result.starts, jobs, strict=True) if start >= 0
    ]
    if not present:
        return list(default_lots), None, "opt-exact"
    present.sort()
    return [present[0][1]], None, "opt-exact"


def _drl(
    sim: Any,
    tool: int,
    moment: float,
    probe: list[int],
    policy: Any,
    profile: WeightProfile,
) -> tuple[list[int], float | None, str]:
    obs, mask = featurize(sim, tool, moment, probe, width=policy.n_act)
    action, _logp = policy.act(obs, mask)
    if action < 0 or action >= len(probe) or not mask[action]:
        return _heuristic(sim, tool, moment, probe, profile)
    return [probe[action]], None, "opt-drl"


def featurize(
    sim: Any,
    tool: int,
    moment: float,
    probe: list[int],
    width: int,
) -> tuple[tuple[float, ...], tuple[bool, ...]]:
    """Fixed-width features. Legal actions are the first ``len(probe)`` slots."""
    obs: list[float] = []
    mask: list[bool] = []
    for index in range(width):
        if index >= len(probe):
            obs.extend((0.0, 0.0, 0.0, 0.0))
            mask.append(False)
            continue
        cand = _candidate(sim, probe[index], tool, moment)
        slack = 0.0 if cand.qtime_slack is None else cand.qtime_slack / 3600.0
        obs.extend(
            (
                float(2 - cand.priority_tier),
                slack,
                1.0 if cand.recipe_match else 0.0,
                cand.proc_sec / 3600.0,
            )
        )
        mask.append(True)
    return tuple(obs), tuple(mask)
