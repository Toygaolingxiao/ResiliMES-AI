"""Construct a window schedule, then improve it by local search and ALNS.

Higher objective is better. Randomness exists only inside ALNS and only
through ``random.Random(seed)``.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace

from resilimes.optimize.config import ASPECT_NAMES, WeightProfile
from resilimes.optimize.factors import Candidate, make_context
from resilimes.optimize.objectives import pareto_front
from resilimes.optimize.scoring import rank_candidates


@dataclass(frozen=True)
class Job:
    lot: int
    family: int
    recipe: int
    ready_sec: float
    proc_sec: float
    due_sec: float
    priority_tier: int
    step: int = 0
    remaining_sec: float = 0.0
    setup_sec: float = 1.0
    qtime_slack: float | None = None
    qtime_need: float | None = None
    qtime_window_id: str | None = None
    batch_min: int = 1
    batch_max: int = 1


@dataclass(frozen=True)
class ScheduledOp:
    lot: int
    family: int
    machine: int
    recipe: int
    start: float
    end: float


@dataclass(frozen=True)
class Schedule:
    ops: tuple[ScheduledOp, ...]
    aspects: tuple[tuple[str, float], ...]
    objective: float
    archive: tuple[tuple[tuple[str, float], ...], ...] = ()

    def aspect_map(self) -> dict[str, float]:
        return dict(self.aspects)


def _objective(aspects: dict[str, float], profile: WeightProfile) -> float:
    return sum(profile.weight_of(name) * aspects[name] for name in ASPECT_NAMES)


def _aspects(
    ops: tuple[ScheduledOp, ...] | list[ScheduledOp], jobs: dict[int, Job]
) -> dict[str, float]:
    wait = 0.0
    tardy = 0.0
    qtime_penalty = 0.0
    for op in ops:
        job = jobs[op.lot]
        wait += max(0.0, op.start - job.ready_sec)
        tardy += max(0.0, op.end - job.due_sec)
        if job.qtime_slack is not None and job.qtime_slack < 0:
            qtime_penalty += -job.qtime_slack
    setups = 0
    last: dict[tuple[int, int], int] = {}
    for op in ops:
        key = (op.family, op.machine)
        prev = last.get(key)
        if prev is not None and prev != op.recipe:
            setups += 1
        last[key] = op.recipe
    return {
        "throughput": float(len(ops)),
        "cycle_time": -wait,
        "on_time": -tardy,
        "qtime_risk": -qtime_penalty,
        "wip_balance": 0.0,
        "bottleneck_util": 0.0,
        "setup": -float(setups),
        "batch_fill": 0.0,
    }


def _pack(
    ops: list[ScheduledOp], jobs: dict[int, Job], aspects: dict[str, float], profile: WeightProfile
) -> Schedule:
    body = tuple(sorted(aspects.items()))
    return Schedule(ops=tuple(ops), aspects=body, objective=_objective(aspects, profile))


def retime(order: list[ScheduledOp], jobs: dict[int, Job]) -> list[ScheduledOp]:
    """Replay ``order`` per machine. List order is the sequence."""
    cursors: dict[tuple[int, int], float] = {}
    timed: list[ScheduledOp] = []
    for op in order:
        job = jobs[op.lot]
        key = (op.family, op.machine)
        start = max(job.ready_sec, cursors.get(key, 0.0))
        end = start + job.proc_sec
        cursors[key] = end
        timed.append(replace(op, start=start, end=end, recipe=job.recipe))
    return timed


def _candidate(job: Job, now: float, recipe_match: bool) -> Candidate:
    return Candidate(
        lot=job.lot,
        step=job.step,
        family=job.family,
        recipe=job.recipe,
        ready_sec=job.ready_sec,
        proc_sec=job.proc_sec,
        due_sec=job.due_sec,
        priority_tier=job.priority_tier,
        setup_sec=0.0 if recipe_match else job.setup_sec,
        remaining_sec=job.remaining_sec or job.proc_sec,
        recipe_match=recipe_match,
        batch_queued=0,
        batch_min=job.batch_min,
        batch_max=job.batch_max,
        qtime_slack=job.qtime_slack,
        qtime_need=job.qtime_need,
        qtime_window_id=job.qtime_window_id,
    )


def construct(
    jobs: tuple[Job, ...] | list[Job],
    profile: WeightProfile,
    *,
    window_start: float = 0.0,
    capacity: dict[int, int] | None = None,
) -> Schedule:
    """Greedy placement. Families are scanned in ascending id; lots tie-break by id."""
    by_family: dict[int, list[Job]] = {}
    for job in jobs:
        by_family.setdefault(job.family, []).append(job)
    ops: list[ScheduledOp] = []
    for family in sorted(by_family):
        remaining = list(by_family[family])
        machines = 1 if capacity is None else max(1, capacity.get(family, 1))
        free = [window_start] * machines
        last_recipe: list[int | None] = [None] * machines
        while remaining:
            machine = min(range(machines), key=lambda index: (free[index], index))
            moment = free[machine]
            ready = [job for job in remaining if job.ready_sec <= moment + 1e-9]
            if not ready:
                moment = min(job.ready_sec for job in remaining)
                free[machine] = moment
                ready = [job for job in remaining if job.ready_sec <= moment + 1e-9]
            current = last_recipe[machine]
            candidates = tuple(
                _candidate(job, moment, current is None or current == job.recipe) for job in ready
            )
            picked = rank_candidates(make_context(moment, machine, profile, candidates))
            if not picked:
                break
            chosen = next(job for job in ready if job.lot == picked[0].candidate.lot)
            block = [chosen]
            if chosen.batch_max > 1:
                same = [
                    job for job in ready if job.lot != chosen.lot and job.recipe == chosen.recipe
                ]
                same.sort(key=lambda job: (job.ready_sec, job.lot))
                for job in same:
                    if len(block) >= chosen.batch_max:
                        break
                    block.append(job)
                if len(block) < chosen.batch_min:
                    block = [chosen]
            start = moment
            proc = max(job.proc_sec for job in block)
            for job in block:
                ops.append(
                    ScheduledOp(
                        lot=job.lot,
                        family=family,
                        machine=machine,
                        recipe=job.recipe,
                        start=start,
                        end=start + proc,
                    )
                )
                remaining.remove(job)
            free[machine] = start + proc
            last_recipe[machine] = chosen.recipe
    job_map = {job.lot: job for job in jobs}
    return _pack(ops, job_map, _aspects(ops, job_map), profile)


def _swap_once(
    order: list[ScheduledOp],
    jobs: dict[int, Job],
    profile: WeightProfile,
    frozen: frozenset[int],
) -> list[ScheduledOp] | None:
    current = _objective(_aspects(order, jobs), profile)
    for index in range(len(order) - 1):
        left, right = order[index], order[index + 1]
        if left.family != right.family or left.machine != right.machine:
            continue
        if left.lot in frozen or right.lot in frozen:
            continue
        if left.start == right.start:
            continue
        trial = list(order)
        trial[index], trial[index + 1] = trial[index + 1], trial[index]
        trial = retime(trial, jobs)
        if _objective(_aspects(trial, jobs), profile) > current + 1e-9:
            return trial
    return None


def local_search(
    schedule: Schedule,
    jobs: tuple[Job, ...] | list[Job],
    profile: WeightProfile,
    *,
    frozen: frozenset[int] | None = None,
) -> Schedule:
    """Adjacent swaps, first improvement, at most ``local_search_moves`` accepts."""
    job_map = {job.lot: job for job in jobs}
    held = frozen or frozenset()
    order = list(schedule.ops)
    accepted = 0
    while accepted < profile.local_search_moves:
        trial = _swap_once(order, job_map, profile, held)
        if trial is None:
            break
        order = trial
        accepted += 1
    return _pack(order, job_map, _aspects(order, job_map), profile)


def destroy_worst_qtime(jobs: list[Job], count: int) -> list[int]:
    ranked = sorted(
        jobs,
        key=lambda job: (
            math.inf if job.qtime_slack is None else job.qtime_slack,
            job.lot,
        ),
    )
    return [job.lot for job in ranked[:count] if job.qtime_slack is not None]


def destroy_random(
    lots: tuple[int, ...] | list[int], fraction: float, rng: random.Random
) -> list[int]:
    ordered = list(lots)
    rng.shuffle(ordered)
    count = round(len(ordered) * fraction)
    return ordered[: max(count, 0)]


def _insert_best(
    order: list[ScheduledOp],
    job: Job,
    jobs: dict[int, Job],
    profile: WeightProfile,
    machine: int,
) -> list[ScheduledOp]:
    best_order = order
    best_value = -math.inf
    for index in range(len(order) + 1):
        stub = ScheduledOp(
            lot=job.lot,
            family=job.family,
            machine=machine,
            recipe=job.recipe,
            start=0.0,
            end=job.proc_sec,
        )
        trial = [*order[:index], stub, *order[index:]]
        trial = retime(trial, jobs)
        value = _objective(_aspects(trial, jobs), profile)
        if value > best_value + 1e-12:
            best_value = value
            best_order = trial
    return best_order


def alns(
    schedule: Schedule,
    jobs: tuple[Job, ...] | list[Job],
    profile: WeightProfile,
    seed: int,
) -> Schedule:
    """Destroy and repair. The seed fixes the random destroy operator."""
    if profile.alns_iters <= 0:
        return schedule
    job_map = {job.lot: job for job in jobs}
    rng = random.Random(seed)
    current_ops = list(schedule.ops)
    current_value = schedule.objective
    best_ops = list(current_ops)
    best_value = current_value
    archive: list[dict[str, float]] = [_aspects(current_ops, job_map)]
    temperature = profile.alns_t0
    for iteration in range(profile.alns_iters):
        present = [job_map[op.lot] for op in current_ops if op.lot in job_map]
        if iteration % 2 == 0:
            removed = destroy_worst_qtime(present, profile.alns_q)
        else:
            removed = destroy_random(tuple(job.lot for job in present), profile.alns_fraction, rng)
        if not removed:
            temperature *= profile.alns_cool
            continue
        removed_set = set(removed)
        kept = [op for op in current_ops if op.lot not in removed_set]
        for lot in removed:
            kept = _insert_best(
                kept, job_map[lot], job_map, profile, kept[0].machine if kept else 0
            )
        kept = retime(kept, job_map)
        aspects = _aspects(kept, job_map)
        value = _objective(aspects, profile)
        worsening = current_value - value
        accept = worsening <= 1e-9 or rng.random() < math.exp(-worsening / max(temperature, 1e-9))
        if accept:
            current_ops = kept
            current_value = value
            archive.append(aspects)
        if current_value > best_value:
            best_ops = list(current_ops)
            best_value = current_value
        temperature *= profile.alns_cool
    front = pareto_front(archive)
    packed = _pack(best_ops, job_map, _aspects(best_ops, job_map), profile)
    return replace(
        packed,
        archive=tuple(tuple(sorted(point.items())) for point in front),
    )
