"""CP-SAT for one bottleneck window. OR-Tools is optional.

Missing solver, infeasible model, too many jobs, or a solver error all
return the warm start (or a due-date greedy order) with a fallback reason.
The default dispatcher does not import this module.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any, cast

_MAX_JOBS = 24


def ortools_available() -> bool:
    try:
        importlib.import_module("ortools.sat.python.cp_model")
    except ImportError:
        return False
    return True


def ortools_version() -> str:
    if not ortools_available():
        return ""
    module = importlib.import_module("ortools")
    return str(getattr(module, "__version__", ""))


@dataclass(frozen=True)
class ExactJob:
    lot: int
    ready_sec: int
    proc_sec: int
    due_sec: int
    recipe: int = 0
    weight: int = 1
    latest_sec: int | None = None
    optional: bool = False

    def __post_init__(self) -> None:
        if self.proc_sec < 0 or self.ready_sec < 0 or self.weight < 1:
            raise ValueError("job times must be >= 0 and weight >= 1")


@dataclass(frozen=True)
class TimeLink:
    """start[target] <= start[origin] + gap_sec. Indexes into the job tuple."""

    origin: int
    target: int
    gap_sec: int
    window_id: str


@dataclass(frozen=True)
class EntryCap:
    indexes: tuple[int, ...]
    already: int
    cap: int
    chain_id: str


@dataclass(frozen=True)
class ExactRequest:
    jobs: tuple[ExactJob, ...]
    machines: int = 1
    horizon_sec: int = 0
    seed: int = 0
    time_limit_sec: float = 2.0
    warm_start: tuple[int, ...] = ()
    links: tuple[TimeLink, ...] = ()
    setups: tuple[tuple[int, int, int], ...] = ()
    caps: tuple[EntryCap, ...] = ()

    def __post_init__(self) -> None:
        if self.machines < 1:
            raise ValueError("machines must be >= 1")
        if self.time_limit_sec <= 0:
            raise ValueError("time_limit_sec must be positive")


@dataclass(frozen=True)
class ExactResult:
    status: str
    source: str
    starts: tuple[int, ...]
    objective: int | None
    fallback_reason: str
    binding: tuple[tuple[str, str], ...]
    solver_version: str


def _horizon(request: ExactRequest) -> int:
    if request.horizon_sec > 0:
        return request.horizon_sec
    work = sum(job.proc_sec for job in request.jobs)
    setup = sum(seconds for _left, _right, seconds in request.setups)
    due = max((job.due_sec for job in request.jobs), default=0)
    ready = max((job.ready_sec for job in request.jobs), default=0)
    return max(work + setup, due, ready) + 1


def _setup_table(request: ExactRequest) -> dict[tuple[int, int], int]:
    return {(left, right): seconds for left, right, seconds in request.setups}


def _greedy(request: ExactRequest) -> tuple[int, ...]:
    count = len(request.jobs)
    order = sorted(
        range(count), key=lambda index: (request.jobs[index].due_sec, request.jobs[index].lot)
    )
    free = [0] * request.machines
    starts = [-1] * count
    for index in order:
        job = request.jobs[index]
        machine = min(range(request.machines), key=lambda slot: (free[slot], slot))
        start = max(job.ready_sec, free[machine])
        starts[index] = start
        free[machine] = start + job.proc_sec
    return tuple(starts)


def _fallback_starts(request: ExactRequest) -> tuple[int, ...]:
    if len(request.warm_start) == len(request.jobs):
        return request.warm_start
    return _greedy(request)


def _fallback(request: ExactRequest, reason: str, status: str) -> ExactResult:
    return ExactResult(
        status=status,
        source="fallback",
        starts=_fallback_starts(request),
        objective=None,
        fallback_reason=reason,
        binding=(),
        solver_version=ortools_version(),
    )


def solve_window(request: ExactRequest) -> ExactResult:
    """Solve one tool-group window. Always returns a start vector."""
    if not request.jobs:
        return ExactResult("empty", "solver", (), 0, "", (), ortools_version())
    if len(request.jobs) > _MAX_JOBS:
        return _fallback(request, "too_big", "FALLBACK")
    if not ortools_available():
        return _fallback(request, "unavailable", "UNAVAILABLE")
    try:
        return _solve(request)
    except Exception:
        return _fallback(request, "solver_error", "ERROR")


def _solve(request: ExactRequest) -> ExactResult:
    cp_model = cast(Any, importlib.import_module("ortools.sat.python.cp_model"))
    model = cp_model.CpModel()
    horizon = _horizon(request)
    setups = _setup_table(request)
    optional = {index for cap in request.caps for index in cap.indexes}
    starts: list[Any] = []
    ends: list[Any] = []
    pres: list[Any] = []
    intervals: list[Any] = []
    for index, job in enumerate(request.jobs):
        upper = max(job.ready_sec, horizon)
        start = model.NewIntVar(job.ready_sec, upper, f"s{index}")
        end = model.NewIntVar(job.ready_sec, upper + job.proc_sec, f"e{index}")
        present = model.NewBoolVar(f"p{index}")
        if index not in optional and not job.optional:
            model.Add(present == 1)
        model.Add(end == start + job.proc_sec).OnlyEnforceIf(present)
        interval = model.NewOptionalIntervalVar(start, job.proc_sec, end, present, f"i{index}")
        if job.latest_sec is not None:
            model.Add(start <= job.latest_sec).OnlyEnforceIf(present)
        starts.append(start)
        ends.append(end)
        pres.append(present)
        intervals.append(interval)
    for cap in request.caps:
        room = max(0, cap.cap - cap.already)
        model.Add(sum(pres[index] for index in cap.indexes) <= room)
    for link in request.links:
        both = [pres[link.origin], pres[link.target]]
        model.Add(starts[link.target] <= starts[link.origin] + link.gap_sec).OnlyEnforceIf(both)
    if request.machines == 1:
        for left in range(len(request.jobs)):
            for right in range(left + 1, len(request.jobs)):
                before = model.NewBoolVar(f"{left}_before_{right}")
                left_job = request.jobs[left]
                right_job = request.jobs[right]
                left_setup = setups.get((left_job.recipe, right_job.recipe), 0)
                right_setup = setups.get((right_job.recipe, left_job.recipe), 0)
                both = [before, pres[left], pres[right]]
                model.Add(ends[left] + left_setup <= starts[right]).OnlyEnforceIf(both)
                model.Add(ends[right] + right_setup <= starts[left]).OnlyEnforceIf(
                    [before.Not(), pres[left], pres[right]]
                )
    else:
        model.AddCumulative(intervals, [1] * len(intervals), request.machines)
    terms: list[Any] = []
    big = horizon + 1
    for index, job in enumerate(request.jobs):
        tardy = model.NewIntVar(0, horizon + job.proc_sec, f"td{index}")
        model.Add(tardy >= ends[index] - job.due_sec).OnlyEnforceIf(pres[index])
        model.Add(tardy == 0).OnlyEnforceIf(pres[index].Not())
        terms.append(job.weight * tardy)
        if index in optional or job.optional:
            terms.append(big * (1 - pres[index]))
    model.Minimize(sum(terms) if terms else 0)
    if len(request.warm_start) == len(request.jobs):
        for index, guess in enumerate(request.warm_start):
            if request.jobs[index].ready_sec <= guess <= horizon:
                model.AddHint(starts[index], guess)
                model.AddHint(pres[index], 1)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = request.time_limit_sec
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = request.seed
    status = solver.Solve(model)
    feasible = status in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    if not feasible:
        reason = "infeasible" if status == cp_model.INFEASIBLE else "time_limit"
        if status == cp_model.MODEL_INVALID:
            reason = "solver_error"
        return _fallback(request, reason, solver.StatusName(status))
    solved_starts: list[int] = []
    binding: list[tuple[str, str]] = []
    for index, job in enumerate(request.jobs):
        if solver.Value(pres[index]) == 0:
            solved_starts.append(-1)
            continue
        start_at = int(solver.Value(starts[index]))
        solved_starts.append(start_at)
        if job.latest_sec is not None and start_at == job.latest_sec:
            binding.append(("qtime", str(job.lot)))
    for link in request.links:
        origin = solved_starts[link.origin]
        target = solved_starts[link.target]
        if origin >= 0 and target >= 0 and target == origin + link.gap_sec:
            binding.append(("window", link.window_id))
    for cap in request.caps:
        used = sum(1 for index in cap.indexes if solved_starts[index] >= 0)
        if used == max(0, cap.cap - cap.already):
            binding.append(("entry", cap.chain_id))
    return ExactResult(
        status=solver.StatusName(status),
        source="solver",
        starts=tuple(solved_starts),
        objective=int(solver.ObjectiveValue()),
        fallback_reason="",
        binding=tuple(binding),
        solver_version=ortools_version(),
    )
