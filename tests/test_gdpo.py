"""Lock GDPO to the numbers in Liu et al., arXiv:2601.05242, Figure 2."""

from __future__ import annotations

import numpy as np

from resilimes.optimize.drl.gdpo import clipped_surrogate, gdpo_advantages, group_normalize


def test_both_rewards_versus_zero_matches_the_paper() -> None:
    # (1, 1) against (0, 0). The paper's (0, 2) case: sum of normalized
    # advantages has magnitude sqrt(2) * sqrt(2) = 2/sqrt(2) = 1.4142
    # before the batch whitening the figure skips.
    rewards = np.array([[1.0, 1.0], [0.0, 0.0]])
    summed = group_normalize(rewards).sum(axis=1)
    assert abs(summed[0] - 1.41421356237) < 1e-9
    assert abs(summed[1] + 1.41421356237) < 1e-9


def test_one_reward_versus_zero_is_one_over_sqrt_two() -> None:
    rewards = np.array([[0.0, 1.0], [0.0, 0.0]])
    summed = group_normalize(rewards).sum(axis=1)
    assert abs(summed[0] - 0.70710678118) < 1e-9
    assert abs(summed[1] + 0.70710678118) < 1e-9


def test_weights_apply_after_normalization() -> None:
    rewards = np.array([[1.0, 1.0], [0.0, 0.0]])
    weighted = group_normalize(rewards) @ np.array([1.0, 5.0])
    unweighted = group_normalize(rewards).sum(axis=1)
    assert abs(weighted[0] - 3.0 * unweighted[0]) < 1e-9


def test_batch_whitening_uses_sample_std_and_epsilon() -> None:
    rewards = np.array([[1.0, 1.0], [0.0, 0.0]])
    advantages = gdpo_advantages(rewards, weights=(1.0, 1.0), eps=1e-8)
    # Pre-whiten sum is ±sqrt(2). Sample std of that pair is 2.
    # Whitened value is sqrt(2) / (2 + eps).
    expect = 1.41421356237 / (2.0 + 1e-8)
    assert abs(float(advantages[0]) - expect) < 1e-9
    assert abs(float(advantages[0] + advantages[1])) < 1e-9


def test_zero_std_reward_contributes_nothing() -> None:
    rewards = np.array([[1.0, 3.0], [0.0, 3.0]])
    normalized = group_normalize(rewards)
    assert np.allclose(normalized[:, 1], 0.0)
    assert normalized[0, 0] > 0.0


def test_clipped_ratio_stops_the_unclipped_branch_outside_the_window() -> None:
    ratio = np.array([2.0, 0.1])
    advantage = np.array([1.0, -1.0])
    term = clipped_surrogate(ratio, advantage, epsilon=0.2)
    # Positive advantage: clip ratio at 1.2, term = 1.2.
    assert abs(float(term[0]) - 1.2) < 1e-12
    # Negative advantage and ratio below 1-ε: min picks the clipped term.
    assert abs(float(term[1]) - (-0.8)) < 1e-12
