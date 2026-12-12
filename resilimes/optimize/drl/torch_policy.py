"""Small CPU actor-critic. Torch is an optional extra; import it only here.

The actor masks illegal actions, including the padding past the feasible
set. Those slots already exclude lots the hard Q-time gate refused.
``act`` matches the chooser hook: it returns ``(action, log_prob)``.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import numpy as np


def torch_available() -> bool:
    try:
        importlib.import_module("torch")
    except ImportError:
        return False
    return True


class MaskedActorCritic:
    """Two-layer net. The critic is used by PPO; GDPO updates the actor only."""

    def __init__(
        self, obs_dim: int, n_act: int, *, hidden: int = 64, seed: int = 0, lr: float = 1e-3
    ) -> None:
        torch = importlib.import_module("torch")
        torch.manual_seed(seed)
        self._torch: Any = torch
        self.obs_dim = obs_dim
        self.n_act = n_act
        self.hidden = hidden
        self.greedy = False
        self.net = torch.nn.Sequential(
            torch.nn.Linear(obs_dim, hidden),
            torch.nn.Tanh(),
            torch.nn.Linear(hidden, hidden),
            torch.nn.Tanh(),
        )
        self.actor = torch.nn.Linear(hidden, n_act)
        self.critic = torch.nn.Linear(hidden, 1)
        self.opt = torch.optim.Adam(
            [*self.net.parameters(), *self.actor.parameters(), *self.critic.parameters()],
            lr=lr,
        )
        self._recording = False
        self._steps: list[dict[str, Any]] = []

    def begin_rollout(self) -> None:
        self._steps = []
        self._recording = True

    def end_rollout(self) -> list[dict[str, Any]]:
        self._recording = False
        steps = self._steps
        self._steps = []
        return steps

    def act(
        self, obs: tuple[float, ...] | list[float], mask: tuple[bool, ...] | list[bool]
    ) -> tuple[int, float]:
        torch = self._torch
        obs_t = torch.tensor(list(obs), dtype=torch.float32)
        mask_t = torch.tensor(list(mask), dtype=torch.bool)
        with torch.no_grad():
            hidden = self.net(obs_t)
            logits = self.actor(hidden).masked_fill(~mask_t, -1.0e9)
            if not bool(mask_t.any()):
                action, logp, value = 0, 0.0, 0.0
            else:
                dist = torch.distributions.Categorical(logits=logits)
                if self.greedy:
                    action = int(torch.argmax(logits).item())
                else:
                    action = int(dist.sample().item())
                logp = float(dist.log_prob(torch.tensor(action)).item())
                value = float(self.critic(hidden).squeeze().item())
        if self._recording:
            self._steps.append(
                {
                    "obs": [float(x) for x in obs],
                    "mask": [bool(bit) for bit in mask],
                    "action": action,
                    "logp": logp,
                    "value": value,
                }
            )
        return action, logp

    def _batch(
        self, rollouts: list[list[dict[str, Any]]], advantages: list[np.ndarray]
    ) -> tuple[Any, Any, Any, Any, Any]:
        torch = self._torch
        obs: list[list[float]] = []
        mask: list[list[bool]] = []
        action: list[int] = []
        old_logp: list[float] = []
        adv: list[float] = []
        for steps, step_adv in zip(rollouts, advantages, strict=True):
            for step, gain in zip(steps, step_adv, strict=True):
                if not any(step["mask"]):
                    continue
                obs.append(step["obs"])
                mask.append(step["mask"])
                action.append(int(step["action"]))
                old_logp.append(float(step["logp"]))
                adv.append(float(gain))
        if not obs:
            empty = torch.zeros(0)
            return empty, empty, empty, empty, empty
        return (
            torch.tensor(obs, dtype=torch.float32),
            torch.tensor(mask, dtype=torch.bool),
            torch.tensor(action, dtype=torch.int64),
            torch.tensor(old_logp, dtype=torch.float32),
            torch.tensor(adv, dtype=torch.float32),
        )

    def gdpo_update(
        self,
        rollouts: list[list[dict[str, Any]]],
        advantages: np.ndarray,
        *,
        epochs: int = 2,
        clip: float = 0.2,
        kl_coef: float = 0.0,
    ) -> float:
        """Clipped ratio against the stored behavior log-prob. KL coef defaults to 0.

        ``advantages`` is one number per rollout (the GDPO advantage). It is
        copied onto every decision of that rollout.
        """
        torch = self._torch
        per_step = [
            np.full(len(steps), float(gain))
            for steps, gain in zip(rollouts, advantages, strict=True)
        ]
        obs, mask, action, old_logp, adv = self._batch(rollouts, per_step)
        if obs.shape[0] == 0:
            return 0.0
        last = 0.0
        for _epoch in range(epochs):
            hidden = self.net(obs)
            logits = self.actor(hidden).masked_fill(~mask, -1.0e9)
            dist = torch.distributions.Categorical(logits=logits)
            logp = dist.log_prob(action)
            ratio = torch.exp(logp - old_logp)
            unclipped = ratio * adv
            clipped = torch.clamp(ratio, 1.0 - clip, 1.0 + clip) * adv
            loss = -torch.minimum(unclipped, clipped).mean()
            if kl_coef != 0.0:
                loss = loss + kl_coef * (logp - old_logp).mean()
            self.opt.zero_grad()
            loss.backward()
            self.opt.step()
            last = float(loss.detach())
        return last

    def ppo_update(
        self,
        obs: Any,
        mask: Any,
        action: Any,
        old_logp: Any,
        advantage: Any,
        returns: Any,
        *,
        epochs: int = 2,
        clip: float = 0.2,
        value_coef: float = 0.5,
    ) -> float:
        """Clipped policy loss plus a squared value error. Entropy is not added."""
        torch = self._torch
        if obs.shape[0] == 0:
            return 0.0
        last = 0.0
        for _epoch in range(epochs):
            hidden = self.net(obs)
            logits = self.actor(hidden).masked_fill(~mask, -1.0e9)
            dist = torch.distributions.Categorical(logits=logits)
            logp = dist.log_prob(action)
            value = self.critic(hidden).squeeze(-1)
            ratio = torch.exp(logp - old_logp)
            unclipped = ratio * advantage
            clipped = torch.clamp(ratio, 1.0 - clip, 1.0 + clip) * advantage
            policy_loss = -torch.minimum(unclipped, clipped).mean()
            value_loss = torch.mean((value - returns) ** 2)
            loss = policy_loss + value_coef * value_loss
            self.opt.zero_grad()
            loss.backward()
            self.opt.step()
            last = float(loss.detach())
        return last

    def save(self, path: Path) -> None:
        torch = self._torch
        torch.save(
            {
                "obs_dim": self.obs_dim,
                "n_act": self.n_act,
                "hidden": self.hidden,
                "net": self.net.state_dict(),
                "actor": self.actor.state_dict(),
                "critic": self.critic.state_dict(),
            },
            path,
        )

    @classmethod
    def load(cls, path: Path, *, lr: float = 1e-3) -> MaskedActorCritic:
        torch = importlib.import_module("torch")
        blob = torch.load(path, map_location="cpu", weights_only=True)
        policy = cls(int(blob["obs_dim"]), int(blob["n_act"]), hidden=int(blob["hidden"]), lr=lr)
        policy.net.load_state_dict(blob["net"])
        policy.actor.load_state_dict(blob["actor"])
        policy.critic.load_state_dict(blob["critic"])
        return policy
