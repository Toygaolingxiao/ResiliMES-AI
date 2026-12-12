"""CP-SAT window: improves a bad warm start, enforces links, falls back honestly."""

from __future__ import annotations

import pytest

from resilimes.optimize.config import EngineConfig, WeightProfile
from resilimes.optimize.engine import dispatch
from resilimes.optimize.exact import (
    EntryCap,
    ExactJob,
    ExactRequest,
    TimeLink,
    ortools_available,
    solve_window,
)
from resilimes.optimize.factors import Candidate, make_context


def _job(lot: int, due: int, proc: int = 5, **kwargs: object) -> ExactJob:
    base: dict[str, object] = {
        "lot": lot,
        "ready_sec": 0,
        "proc_sec": proc,
        "due_sec": due,
    }
    base.update(kwargs)
    return ExactJob(**base)  # type: ignore[arg-type]


def test_solver_repairs_a_tardy_warm_start() -> None:
    if not ortools_available():
        pytest.skip("ortools is not installed")
    request = ExactRequest(
        jobs=(_job(1, 100), _job(2, 5)),
        machines=1,
        horizon_sec=30,
        seed=1,
        time_limit_sec=2.0,
        warm_start=(0, 5),
    )
    result = solve_window(request)
    assert result.source == "solver"
    assert result.starts == (5, 0)
    assert result.fallback_reason == ""
    assert result.solver_version


def test_time_link_is_enforced_against_the_warm_start() -> None:
    if not ortools_available():
        pytest.skip("ortools is not installed")
    request = ExactRequest(
        jobs=(_job(1, 100, proc=4), _job(2, 100, proc=10), _job(3, 100, proc=4)),
        machines=1,
        horizon_sec=40,
        seed=2,
        warm_start=(0, 4, 14),
        links=(TimeLink(0, 2, 6, "W"),),
    )
    result = solve_window(request)
    assert result.source == "solver"
    origin, _filler, target = result.starts
    assert target <= origin + 6


def test_setup_separates_recipes_on_one_machine() -> None:
    if not ortools_available():
        pytest.skip("ortools is not installed")
    request = ExactRequest(
        jobs=(
            _job(1, 0, proc=4, recipe=1),
            _job(2, 0, proc=4, recipe=2),
        ),
        machines=1,
        horizon_sec=30,
        seed=3,
        setups=((1, 2, 3), (2, 1, 3)),
    )
    result = solve_window(request)
    assert result.source == "solver"
    first, second = sorted(result.starts)
    assert second >= first + 4 + 3


def test_entry_cap_schedules_only_the_allowed_count() -> None:
    if not ortools_available():
        pytest.skip("ortools is not installed")
    request = ExactRequest(
        jobs=(_job(1, 10, proc=1), _job(2, 10, proc=1), _job(3, 10, proc=1)),
        machines=1,
        horizon_sec=10,
        seed=4,
        caps=(EntryCap((0, 1, 2), already=0, cap=1, chain_id="C1"),),
    )
    result = solve_window(request)
    assert result.source == "solver"
    assert sum(start >= 0 for start in result.starts) == 1
    assert ("entry", "C1") in result.binding


def test_infeasible_hard_windows_fall_back_to_the_warm_start() -> None:
    if not ortools_available():
        pytest.skip("ortools is not installed")
    request = ExactRequest(
        jobs=(
            _job(1, 10, latest_sec=0),
            _job(2, 10, latest_sec=0),
        ),
        machines=1,
        horizon_sec=20,
        seed=5,
        warm_start=(0, 5),
    )
    result = solve_window(request)
    assert result.source == "fallback"
    assert result.fallback_reason == "infeasible"
    assert result.starts == (0, 5)


def test_missing_solver_reports_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("resilimes.optimize.exact.ortools_available", lambda: False)
    request = ExactRequest(jobs=(_job(1, 10),), warm_start=(3,), seed=0)
    result = solve_window(request)
    assert result.source == "fallback"
    assert result.fallback_reason == "unavailable"
    assert result.starts == (3,)


def test_dispatch_exact_picks_the_tight_due_not_the_vip() -> None:
    if not ortools_available():
        pytest.skip("ortools is not installed")
    profile = WeightProfile(
        profile_id="t",
        horizon="dispatch",
        method="weighted",
        version=1,
        weights=(("priority", 1.0),),
        lex_order=("priority",),
    )
    vip = Candidate(
        lot=1,
        step=0,
        family=1,
        recipe=1,
        ready_sec=0.0,
        proc_sec=10.0,
        due_sec=1000.0,
        priority_tier=0,
        setup_sec=0.0,
        remaining_sec=10.0,
    )
    tight = Candidate(
        lot=2,
        step=0,
        family=1,
        recipe=1,
        ready_sec=0.0,
        proc_sec=10.0,
        due_sec=10.0,
        priority_tier=2,
        setup_sec=0.0,
        remaining_sec=10.0,
    )
    ctx = make_context(0.0, 0, profile, (vip, tight))
    heuristic = dispatch(EngineConfig(mode="heuristic"), ctx)
    exact = dispatch(EngineConfig(mode="exact", seed=1), ctx)
    assert heuristic.lot == 1
    assert exact.source == "solver"
    assert exact.lot == 2
    assert exact.provenance is not None
    assert exact.provenance.tier == "attributed"
    assert exact.provenance.factors == ()
