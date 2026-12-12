"""Masked policy, scripted env, and the opt-in dispatch hook."""

from __future__ import annotations

import numpy as np
import pytest

from resilimes.dispatch.select import _select_lots_detailed
from resilimes.optimize.drl.env import LiveDispatchEnv, ScriptedEnv
from resilimes.optimize.drl.evaluate import scripted_comparison
from resilimes.optimize.drl.policy import NumpyPolicy
from resilimes.optimize.drl.train import torch_available, train_numpy, train_torch_smoke


def test_opt_chooser_replaces_the_decision_and_default_needs_no_attribute() -> None:
    def chooser(sim: object, tool: int, moment: float) -> tuple[list[int], None, str]:
        del sim, tool, moment
        return [9], None, "opt"

    sim = type("Sim", (), {})()
    sim.opt_chooser = chooser
    chosen, wake, reason, _detail, _err = _select_lots_detailed(sim, 0, 0.0, collect_detail=False)
    assert chosen == [9]
    assert wake is None
    assert reason == "opt"


def test_scripted_env_rejects_an_illegal_action_without_using_it() -> None:
    env = ScriptedEnv(width=8, episode_steps=2)
    _obs, mask = env.reset(1)
    illegal = mask.index(False)
    _obs, reward, done, info = env.step(illegal)
    assert info["fallback"] is True
    assert info["chosen"] != illegal
    assert reward > -1e8
    assert done is False


def test_policy_never_samples_a_masked_action() -> None:
    policy = NumpyPolicy(8, 4, seed=2)
    obs = np.zeros(8)
    mask = np.array([False, True, True, False])
    seen = {policy.act(obs, mask)[0] for _ in range(40)}
    assert seen <= {1, 2}


def test_numpy_smoke_training_is_finite() -> None:
    result = train_numpy(updates=2, seed=0, rollout_steps=8)
    assert result["finite"] is True
    assert len(result["losses"]) == 2


def test_scripted_comparison_reports_both_arms() -> None:
    report = scripted_comparison(updates=1, seeds=(0, 1))
    assert report["finite"] is True
    assert {row["seed"] for row in report["rows"]} == {0, 1}
    for row in report["rows"]:
        assert np.isfinite(row["policy"])
        assert np.isfinite(row["heuristic"])


def test_live_env_returns_the_probed_lot() -> None:
    route = type("Route", (), {"recipe": (1,), "cycle": (1.0,), "remain": (1.0,)})()
    fab = type("Fab", (), {"routes": (route,), "lot_route": (0, 0, 0, 0, 0), "tool_family": (0,)})()
    sim = type("Sim", (), {})()
    sim.fab = fab
    sim.step = (0, 0, 0, 0, 0)
    sim.ready = (0.0, 0.0, 0.0, 0.0, 0.0)
    sim.due = (10.0, 10.0, 10.0, 10.0, 10.0)
    sim.deadline = (0.0, 0.0, 0.0, 0.0, 0.0)
    sim.cqt_at = (-1, -1, -1, -1, -1)
    sim.tool_recipe = (1,)
    sim._opt_probe = (4,)
    sim.tier = lambda lot: 1
    sim.piece_seconds = lambda lot, tool: 2.0

    seen: list[tuple[list[int], float | None, str]] = []

    def runner(chooser: object) -> None:
        seen.append(chooser(sim, 0, 0.0))  # type: ignore[operator]

    env = LiveDispatchEnv(runner, width=4)
    _obs, mask = env.reset()
    assert mask[0] is True
    assert mask[1] is False
    _obs2, _reward, done, _info = env.step(0)
    assert done is True
    assert seen[0][0] == [4]
    assert seen[0][2] == "opt-drl"


def test_torch_smoke_skips_when_missing() -> None:
    if not torch_available():
        pytest.skip("torch is not installed")
    result = train_torch_smoke()
    assert result["loss"] == result["loss"]
