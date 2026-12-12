"""Torch policy, PPO's GAE, and the training-seed guard. Skipped without torch."""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("torch")

from resilimes.optimize.drl.ppo import generalized_advantage
from resilimes.optimize.drl.torch_policy import MaskedActorCritic
from resilimes.optimize.drl.train_fab import assert_training_seed, reward_vector


def test_masked_actor_never_picks_an_illegal_slot() -> None:
    policy = MaskedActorCritic(8, 4, seed=1)
    obs = [0.0] * 8
    mask = [False, True, True, False]
    seen = {policy.act(obs, mask)[0] for _ in range(40)}
    assert seen <= {1, 2}


def test_gdpo_update_on_a_fake_rollout_is_finite() -> None:
    policy = MaskedActorCritic(4, 2, seed=2)
    step = {
        "obs": [0.1, 0.2, 0.0, 0.0],
        "mask": [True, False],
        "action": 0,
        "logp": -0.2,
        "value": 0.0,
    }
    other = {
        "obs": [0.3, 0.0, 0.1, 0.0],
        "mask": [True, True],
        "action": 1,
        "logp": -0.4,
        "value": 0.1,
    }
    loss = policy.gdpo_update([[step], [other]], np.array([1.0, -1.0]))
    assert loss == loss


def test_ppo_gae_credits_the_terminal_reward_backward() -> None:
    rewards = np.array([0.0, 0.0, 1.0])
    values = np.array([0.0, 0.0, 0.0])
    advantage, returns = generalized_advantage(rewards, values, gamma=1.0, lam=0.0)
    assert np.allclose(advantage, [0.0, 0.0, 1.0])
    assert np.allclose(returns, advantage)
    full, _returns = generalized_advantage(rewards, values, gamma=1.0, lam=1.0)
    assert np.allclose(full, [1.0, 1.0, 1.0])


def test_training_refuses_kpi_and_held_out_seeds() -> None:
    assert_training_seed(3)
    for seed in (1, 2, 9, 14):
        with pytest.raises(ValueError):
            assert_training_seed(seed)


def test_reward_vector_negates_qtime_and_cycle() -> None:
    result = type("R", (), {})()
    result.completed_routes = 4
    result.on_time_pct = 50.0
    result.qtime_violations = 3
    result.cycle_time_h = 2.5
    result.downstream_queue_max = 7
    vector = reward_vector(result)
    assert vector.tolist() == [4.0, 50.0, -3.0, -2.5, -7.0]
