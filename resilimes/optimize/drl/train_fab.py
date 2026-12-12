"""Train GDPO or PPO on the fab simulator. Not imported by the test suite's default path.

Training seeds are 3, 4 and 5. Seeds 1 and 2 stay the KPI lock. Seeds from 9
up are held-out or previously exposed and are refused here.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import numpy as np

from resilimes.optimize.drl.gdpo import DEFAULT_WEIGHTS, REWARD_NAMES, gdpo_advantages
from resilimes.optimize.drl.ppo import generalized_advantage

TRAIN_SEEDS: tuple[int, ...] = (3, 4, 5)
_REFUSED = frozenset({1, 2, *range(9, 10_000)})


def assert_training_seed(seed: int) -> None:
    if seed in _REFUSED or seed not in TRAIN_SEEDS:
        raise ValueError(f"seed {seed} is not a training seed {TRAIN_SEEDS}")


def reward_vector(result: Any) -> np.ndarray:
    """Five higher-is-better numbers. Q-time violations are negated."""
    cycle = result.cycle_time_h
    cycle_term = 0.0 if cycle is None else -float(cycle)
    return np.array(
        [
            float(result.completed_routes),
            float(result.on_time_pct),
            -float(result.qtime_violations),
            cycle_term,
            -float(result.downstream_queue_max),
        ],
        dtype=float,
    )


def _run_rollout(
    fab: Any, seed: int, horizon_h: float, policy: Any, sample_seed: int
) -> tuple[np.ndarray, list[dict[str, Any]], float]:
    os.environ.pop("RESILIMES_SCHED_MODE", None)
    os.environ["RESILIMES_STUDY_HORIZON_H"] = str(horizon_h)
    from resilimes.optimize.config import EngineConfig
    from resilimes.optimize.sim_hook import install
    from resilimes.smt.qtime_study import _setup
    from resilimes.smt.simulate import make_sim

    _torch = policy._torch
    _torch.manual_seed(sample_seed)
    plant, kwargs = _setup(fab, "published", seed, "resilimes")
    sim = make_sim(plant, **kwargs)
    policy.greedy = False
    policy.begin_rollout()
    install(sim, "drl", EngineConfig(mode="drl", seed=seed), policy=policy)
    started = time.perf_counter()
    result = sim.run()
    elapsed = time.perf_counter() - started
    steps = policy.end_rollout()
    return reward_vector(result), steps, elapsed


def _ppo_tensors(
    policy: Any, rollouts: list[list[dict[str, Any]]], rewards: np.ndarray, weights: np.ndarray
) -> tuple[Any, ...]:
    torch = policy._torch
    obs: list[list[float]] = []
    mask: list[list[bool]] = []
    action: list[int] = []
    old_logp: list[float] = []
    advantages: list[float] = []
    returns: list[float] = []
    scalar = rewards @ weights
    for steps, score in zip(rollouts, scalar, strict=True):
        if not steps:
            continue
        step_rewards = np.zeros(len(steps), dtype=float)
        step_rewards[-1] = float(score)
        values = np.array([float(step["value"]) for step in steps], dtype=float)
        adv, ret = generalized_advantage(step_rewards, values)
        for step, gain, target in zip(steps, adv, ret, strict=True):
            if not any(step["mask"]):
                continue
            obs.append(step["obs"])
            mask.append(step["mask"])
            action.append(int(step["action"]))
            old_logp.append(float(step["logp"]))
            advantages.append(float(gain))
            returns.append(float(target))
    if not obs:
        empty = torch.zeros(0)
        return empty, empty, empty, empty, empty, empty
    adv_t = torch.tensor(advantages, dtype=torch.float32)
    centered = adv_t - adv_t.mean()
    adv_t = centered / (centered.std(unbiased=False) + 1e-8)
    return (
        torch.tensor(obs, dtype=torch.float32),
        torch.tensor(mask, dtype=torch.bool),
        torch.tensor(action, dtype=torch.int64),
        torch.tensor(old_logp, dtype=torch.float32),
        adv_t,
        torch.tensor(returns, dtype=torch.float32),
    )


def train(
    method: str,
    *,
    updates: int = 4,
    group_size: int = 4,
    horizon_h: float = 2.0,
    seeds: tuple[int, ...] = TRAIN_SEEDS,
    max_seconds: float = 90 * 60,
    hidden: int = 64,
    seed: int = 0,
) -> dict[str, Any]:
    """One method, ``gdpo`` or ``ppo``, on the real simulator."""
    if method not in ("gdpo", "ppo"):
        raise ValueError(f"unknown method {method}")
    for item in seeds:
        assert_training_seed(item)
    from resilimes.optimize.drl.torch_policy import MaskedActorCritic
    from resilimes.smt.fab import load_fab

    fab = load_fab()
    # Feature width is fixed: 16 candidate slots, 4 numbers each.
    policy = MaskedActorCritic(obs_dim=16 * 4, n_act=16, hidden=hidden, seed=seed)
    weights = np.array(DEFAULT_WEIGHTS, dtype=float)
    curves: list[dict[str, Any]] = []
    started = time.perf_counter()
    sample = 0
    for update in range(updates):
        if time.perf_counter() - started > max_seconds:
            break
        fab_seed = seeds[update % len(seeds)]
        rewards: list[np.ndarray] = []
        rollouts: list[list[dict[str, Any]]] = []
        sim_seconds = 0.0
        for _member in range(group_size):
            reward, steps, elapsed = _run_rollout(
                fab, fab_seed, horizon_h, policy, seed * 1009 + sample
            )
            sample += 1
            rewards.append(reward)
            rollouts.append(steps)
            sim_seconds += elapsed
        reward_matrix = np.stack(rewards)
        if method == "gdpo":
            advantages = gdpo_advantages(reward_matrix, weights)
            loss = policy.gdpo_update(rollouts, advantages)
        else:
            packed = _ppo_tensors(policy, rollouts, reward_matrix, weights)
            loss = policy.ppo_update(*packed)
        row = {
            "update": update,
            "seed": fab_seed,
            "method": method,
            "loss": loss,
            "sim_s": round(sim_seconds, 2),
            "rewards": {
                name: [float(item) for item in reward_matrix[:, index]]
                for index, name in enumerate(REWARD_NAMES)
            },
        }
        curves.append(row)
        print(
            f"{method} update={update} seed={fab_seed} loss={loss:.4f} sim_s={sim_seconds:.1f}",
            flush=True,
        )
    return {
        "method": method,
        "updates": len(curves),
        "wall_s": round(time.perf_counter() - started, 2),
        "horizon_h": horizon_h,
        "group_size": group_size,
        "seeds": list(seeds),
        "weights": {
            name: float(weight) for name, weight in zip(REWARD_NAMES, weights, strict=True)
        },
        "curves": curves,
        "policy": policy,
    }


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Train GDPO or PPO on training seeds 3-5")
    parser.add_argument("--method", choices=("gdpo", "ppo"), required=True)
    parser.add_argument("--updates", type=int, default=4)
    parser.add_argument("--group", type=int, default=4)
    parser.add_argument("--horizon-h", type=float, default=2.0)
    parser.add_argument("--max-minutes", type=float, default=90.0)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = train(
        args.method,
        updates=args.updates,
        group_size=args.group,
        horizon_h=args.horizon_h,
        max_seconds=args.max_minutes * 60.0,
    )
    policy = result.pop("policy")
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    policy.save(out / f"{args.method}_policy.pt")
    (out / f"{args.method}_curve.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    print(f"wrote {out} wall_s={result['wall_s']}", flush=True)


if __name__ == "__main__":
    main()
