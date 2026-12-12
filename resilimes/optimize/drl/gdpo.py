"""GDPO advantages from Liu et al., arXiv:2601.05242.

Group-wise sample standard deviation (ddof=1) per reward, weighted sum of
those normalized advantages, then one batch whitening. A zero within-group
standard deviation yields a zero advantage for that reward. The clipped
ratio below is the objective the paper writes down; it omits the KL term.
"""

from __future__ import annotations

import numpy as np

REWARD_NAMES: tuple[str, ...] = (
    "throughput",
    "on_time",
    "qtime",
    "cycle_time",
    "wip_balance",
)
# Q-time is the guardrail: its weight multiplies the already-normalized advantage.
DEFAULT_WEIGHTS: tuple[float, ...] = (1.0, 1.0, 5.0, 1.0, 1.0)


def group_normalize(rewards: np.ndarray) -> np.ndarray:
    """Normalize each reward column inside one group.

    ``rewards`` has shape ``(G, n)``. Standard deviation is the sample
    statistic (ddof=1), which is what the paper's worked numbers use.
    """
    values = np.asarray(rewards, dtype=float)
    if values.ndim != 2:
        raise ValueError("group rewards must have shape (G, n)")
    mean = values.mean(axis=0)
    centered = values - mean
    if values.shape[0] < 2:
        return np.zeros_like(values)
    variance = np.sum(centered * centered, axis=0) / (values.shape[0] - 1)
    std = np.sqrt(variance)
    out = np.zeros_like(values)
    usable = std > 0.0
    out[:, usable] = centered[:, usable] / std[usable]
    return out


def gdpo_advantages(
    rewards: np.ndarray,
    weights: np.ndarray | tuple[float, ...] | None = None,
    *,
    eps: float = 1e-8,
) -> np.ndarray:
    """Decoupled advantages.

    ``rewards`` is ``(G, n)`` for one group or ``(B, G, n)`` for a batch of
    groups. The return has shape ``(G,)`` or ``(B, G)`` after batch whitening.
    """
    values = np.asarray(rewards, dtype=float)
    squeezed = False
    if values.ndim == 2:
        values = values[None, :, :]
        squeezed = True
    if values.ndim != 3:
        raise ValueError("rewards must have shape (G, n) or (B, G, n)")
    batch, _group, n_rewards = values.shape
    chosen = (
        np.ones(n_rewards, dtype=float) if weights is None else np.asarray(weights, dtype=float)
    )
    if chosen.shape != (n_rewards,):
        raise ValueError(f"weights must have length {n_rewards}")
    summed = np.zeros((batch, values.shape[1]), dtype=float)
    for index in range(batch):
        normalized = group_normalize(values[index])
        summed[index] = normalized @ chosen
    flat = summed.reshape(-1)
    if flat.size < 2:
        whitened = np.zeros_like(flat)
    else:
        centered = flat - flat.mean()
        std = float(np.sqrt(np.sum(centered * centered) / (flat.size - 1)))
        whitened = centered / (std + eps)
    shaped = whitened.reshape(summed.shape)
    return shaped[0] if squeezed else shaped


def clipped_surrogate(ratio: np.ndarray, advantage: np.ndarray, epsilon: float) -> np.ndarray:
    """Paper objective term: min(s A, clip(s, 1-ε, 1+ε) A). Maximized, not minimized."""
    if epsilon <= 0:
        raise ValueError("epsilon must be positive")
    scaled = np.asarray(ratio, dtype=float) * np.asarray(advantage, dtype=float)
    clipped = np.clip(np.asarray(ratio, dtype=float), 1.0 - epsilon, 1.0 + epsilon)
    clipped = clipped * np.asarray(advantage, dtype=float)
    return np.minimum(scaled, clipped)
