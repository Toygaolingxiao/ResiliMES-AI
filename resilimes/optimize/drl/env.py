"""Gym-style dispatch environments. No gymnasium dependency.

``ScriptedEnv`` is the CI smoke environment. ``LiveDispatchEnv`` drives a
caller-supplied runner (the simulator, in the evaluation script) through a
chooser callback and a pair of queues.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from queue import Empty, Queue
from threading import Thread
from typing import Any

OBS_PER = 4


class ScriptedEnv:
    """Tiny legal-action environment. Reward prefers a low tier and non-negative slack."""

    def __init__(self, width: int = 16, episode_steps: int = 8) -> None:
        self.width = width
        self.episode_steps = episode_steps
        self.steps = 0
        self._rng = random.Random(0)
        self._scores: list[float] = [0.0] * width

    def reset(self, seed: int = 0) -> tuple[tuple[float, ...], tuple[bool, ...]]:
        self._rng = random.Random(seed)
        self.steps = 0
        return self._draw()

    def _draw(self) -> tuple[tuple[float, ...], tuple[bool, ...]]:
        count = self._rng.randint(1, min(4, self.width))
        obs: list[float] = []
        mask: list[bool] = []
        scores: list[float] = []
        for index in range(self.width):
            if index >= count:
                obs.extend((0.0, 0.0, 0.0, 0.0))
                mask.append(False)
                scores.append(-1e9)
                continue
            tier = float(self._rng.randint(0, 2))
            slack = self._rng.uniform(-1.0, 4.0)
            obs.extend((2.0 - tier, slack, 1.0, 0.1))
            mask.append(True)
            scores.append((2.0 - tier) - max(0.0, -slack))
        self._scores = scores
        return tuple(obs), tuple(mask)

    def step(self, action: int) -> tuple[tuple[float, ...], float, bool, dict[str, Any]]:
        legal = [index for index, score in enumerate(self._scores) if score > -1e8]
        fallback = action < 0 or action >= self.width or action not in legal
        chosen = max(legal, key=lambda index: self._scores[index]) if fallback else action
        reward = self._scores[chosen]
        self.steps += 1
        done = self.steps >= self.episode_steps
        obs, mask = (
            ((0.0,) * (self.width * OBS_PER), (False,) * self.width) if done else self._draw()
        )
        return obs, reward, done, {"fallback": fallback, "chosen": chosen, "mask": mask}

    def action_mask_width(self) -> int:
        return self.width


class LiveDispatchEnv:
    """One thread runs ``runner(chooser)``; ``step`` feeds it the next action.

    ``runner`` must call ``chooser(sim, tool, moment)`` for each decision and
    return when the episode is over. The chooser blocks until ``step``.
    """

    def __init__(self, runner: Callable[[Chooser], None], width: int = 16) -> None:
        self.runner = runner
        self.width = width
        self._actions: Queue[int] = Queue()
        self._obs: Queue[tuple[Any, Any, bool]] = Queue()
        self._thread: Thread | None = None

    def reset(self, seed: int = 0) -> tuple[tuple[float, ...], tuple[bool, ...]]:
        del seed
        self._actions = Queue()
        self._obs = Queue()
        self._thread = Thread(target=self._run, daemon=True)
        self._thread.start()
        obs, mask, done = self._obs.get(timeout=10)
        if done:
            raise RuntimeError("runner finished before a decision")
        return obs, mask

    def step(self, action: int) -> tuple[tuple[float, ...], float, bool, dict[str, Any]]:
        self._actions.put(action)
        try:
            obs, _mask, done = self._obs.get(timeout=10)
        except Empty as exc:
            raise RuntimeError("runner did not produce the next observation") from exc
        if done:
            return (0.0,) * (self.width * OBS_PER), 0.0, True, {"fallback": False}
        return obs, 0.0, False, {"fallback": False}

    def _run(self) -> None:
        try:
            self.runner(self._chooser)
        finally:
            self._obs.put((None, None, True))

    def _chooser(self, sim: Any, tool: int, moment: float) -> tuple[list[int], float | None, str]:
        from resilimes.optimize.sim_hook import featurize

        probe = list(getattr(sim, "_opt_probe", []) or [])
        if not probe:
            probe = [0]
        obs, mask = featurize(sim, tool, moment, probe, self.width)
        self._obs.put((obs, mask, False))
        action = self._actions.get()
        if action < 0 or action >= len(probe) or not mask[action]:
            return [probe[0]], None, "opt-drl-fallback"
        return [probe[action]], None, "opt-drl"


Chooser = Callable[[Any, int, float], tuple[list[int], float | None, str]]
