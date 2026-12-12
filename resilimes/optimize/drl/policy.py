"""Masked linear policy and a small PPO-style update. Numpy only.

Illegal actions get probability zero. ``greedy=True`` picks the mode;
training samples. Torch is not imported here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass
class Transition:
    obs: np.ndarray
    action: int
    logp: float
    reward: float


class NumpyPolicy:
    def __init__(
        self, obs_dim: int, n_act: int, seed: int, lr: float = 0.05, clip: float = 0.2
    ) -> None:
        self.obs_dim = obs_dim
        self.n_act = n_act
        self.lr = lr
        self.clip = clip
        self.greedy = False
        self.rng = np.random.default_rng(seed)
        self.w = self.rng.normal(0.0, 0.01, size=(n_act, obs_dim))

    def distribution(self, obs: np.ndarray, mask: np.ndarray) -> np.ndarray:
        logits = self.w @ obs
        legal = mask.astype(bool)
        shifted = np.where(legal, logits, -1e9)
        shifted = shifted - np.max(shifted)
        exp = np.exp(shifted)
        exp = np.where(legal, exp, 0.0)
        total = float(exp.sum())
        if total <= 0.0:
            exp = legal.astype(float)
            total = float(exp.sum())
        return exp / total

    def act(
        self, obs: tuple[float, ...] | np.ndarray, mask: tuple[bool, ...] | np.ndarray
    ) -> tuple[int, float]:
        obs_v = np.asarray(obs, dtype=float)
        mask_v = np.asarray(mask, dtype=bool)
        probs = self.distribution(obs_v, mask_v)
        if self.greedy:
            action = (
                int(np.flatnonzero(mask_v)[int(np.argmax(probs[mask_v]))]) if mask_v.any() else 0
            )
        else:
            action = int(self.rng.choice(self.n_act, p=probs))
        return action, float(math.log(float(probs[action]) + 1e-12))

    def update(self, batch: list[Transition]) -> float:
        """One clipped step. Returns the mean surrogate, which is finite."""
        if not batch:
            return 0.0
        rewards = np.array([item.reward for item in batch], dtype=float)
        baseline = float(rewards.mean())
        advantages = rewards - baseline
        total = 0.0
        for item, adv in zip(batch, advantages, strict=True):
            probs = self.distribution(item.obs, np.ones(self.n_act, dtype=bool))
            new_logp = float(math.log(float(probs[item.action]) + 1e-12))
            ratio = math.exp(new_logp - item.logp)
            clipped = min(max(ratio, 1.0 - self.clip), 1.0 + self.clip)
            coef = float(adv) * (ratio if abs(ratio - 1.0) <= abs(clipped - 1.0) else clipped)
            grad = -probs
            grad[item.action] += 1.0
            self.w += self.lr * coef * np.outer(grad, item.obs)
            total += coef
        return total / len(batch)
