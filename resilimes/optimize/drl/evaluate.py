"""Compare a frozen greedy policy with the scripted heuristic. No fab data here."""

from __future__ import annotations

from typing import Any

from resilimes.optimize.drl.env import ScriptedEnv
from resilimes.optimize.drl.policy import NumpyPolicy
from resilimes.optimize.drl.train import train_numpy


def _greedy_feature(obs: tuple[float, ...], mask: tuple[bool, ...]) -> int:
    width = len(mask)
    per = len(obs) // width
    best = 0
    best_score = -1e18
    for index, legal in enumerate(mask):
        if not legal:
            continue
        score = obs[index * per]
        if score > best_score:
            best = index
            best_score = score
    return best


def episode_return(policy: NumpyPolicy | None, seed: int) -> float:
    env = ScriptedEnv()
    obs, mask = env.reset(seed)
    total = 0.0
    done = False
    while not done:
        if policy is None:
            action = _greedy_feature(obs, mask)
        else:
            action, _logp = policy.act(obs, mask)
        obs, reward, done, info = env.step(action)
        mask = info["mask"]
        total += float(reward)
    return total


def scripted_comparison(
    updates: int = 2, seeds: tuple[int, ...] = (0, 1, 2, 3, 4)
) -> dict[str, Any]:
    """Train on the scripted env and score the greedy policy against the feature heuristic.

    These seeds are the environment's own seeds, not the fab held-out registry.
    """
    trained = train_numpy(updates=updates, seed=0)
    policy: NumpyPolicy = trained["policy"]
    policy.greedy = True
    rows = [
        {
            "seed": seed,
            "policy": episode_return(policy, seed),
            "heuristic": episode_return(None, seed),
        }
        for seed in seeds
    ]
    return {"rows": rows, "losses": trained["losses"], "finite": trained["finite"]}
