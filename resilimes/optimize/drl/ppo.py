"""PPO with a critic and GAE. This is the control, not the GDPO paper.

Advantages are per decision. The fab trainer puts the trajectory reward on
the last decision and zeros the earlier ones, then runs GAE along that sequence.
"""

from __future__ import annotations

import numpy as np


def generalized_advantage(
    rewards: np.ndarray,
    values: np.ndarray,
    *,
    gamma: float = 0.99,
    lam: float = 0.95,
) -> tuple[np.ndarray, np.ndarray]:
    """GAE-Lambda. The bootstrap after the last step is 0 (the window ended)."""
    reward = np.asarray(rewards, dtype=float)
    value = np.asarray(values, dtype=float)
    if reward.shape != value.shape or reward.ndim != 1:
        raise ValueError("rewards and values must be the same 1-d length")
    advantage = np.zeros_like(reward)
    running = 0.0
    nxt = 0.0
    for index in range(reward.size - 1, -1, -1):
        delta = float(reward[index]) + gamma * nxt - float(value[index])
        running = delta + gamma * lam * running
        advantage[index] = running
        nxt = float(value[index])
    return advantage, advantage + value
