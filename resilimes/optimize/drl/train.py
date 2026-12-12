"""Short CPU training. The default path is numpy; torch is a separate smoke helper."""

from __future__ import annotations

import importlib
from typing import Any

import numpy as np

from resilimes.optimize.drl.env import ScriptedEnv
from resilimes.optimize.drl.policy import NumpyPolicy, Transition


def train_numpy(updates: int = 2, seed: int = 0, rollout_steps: int = 16) -> dict[str, Any]:
    """A few PPO-style updates on ``ScriptedEnv``. Losses are returned, not hidden."""
    env = ScriptedEnv()
    obs, mask = env.reset(seed)
    policy = NumpyPolicy(len(obs), env.width, seed)
    losses: list[float] = []
    for update in range(updates):
        batch: list[Transition] = []
        obs, mask = env.reset(seed + update)
        for _step in range(rollout_steps):
            action, logp = policy.act(obs, mask)
            nxt, reward, done, info = env.step(action)
            batch.append(Transition(np.asarray(obs, dtype=float), action, logp, float(reward)))
            if done:
                obs, mask = env.reset(seed + update)
            else:
                obs, mask = nxt, info["mask"]
        losses.append(float(policy.update(batch)))
    return {
        "updates": updates,
        "losses": losses,
        "finite": all(np.isfinite(loss) for loss in losses),
        "policy": policy,
    }


def torch_available() -> bool:
    try:
        importlib.import_module("torch")
    except ImportError:
        return False
    return True


def train_torch_smoke(steps: int = 4, seed: int = 0) -> dict[str, float]:
    """One Adam step on a masked linear layer. Raises if torch is missing."""
    torch = importlib.import_module("torch")
    generator = torch.Generator().manual_seed(seed)
    weight = torch.nn.Parameter(torch.randn(4, 8, generator=generator) * 0.01)
    opt = torch.optim.Adam([weight], lr=0.01)
    obs = torch.randn(8, generator=generator)
    mask = torch.tensor([True, True, False, False])
    logits = weight @ obs
    logits = logits.masked_fill(~mask, -1e9)
    logp = torch.log_softmax(logits, dim=0)
    loss = -logp[0]
    opt.zero_grad()
    loss.backward()
    opt.step()
    return {"loss": float(loss.detach()), "steps": float(steps)}
