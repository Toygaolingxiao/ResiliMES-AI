"""Versioned weights and the opt-in engine switch.

``from_env`` reads only ``RESILIMES_OPT_ENGINE``. It does not read, copy,
or log any other variable.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from resilimes.explain.schema import content_hash

OPT_MODES: tuple[str, ...] = ("off", "heuristic", "exact", "drl")
HORIZONS: tuple[str, ...] = ("planning", "release", "rolling", "dispatch")
METHODS: tuple[str, ...] = ("weighted", "lexicographic", "pareto")
DRL_ROLES: tuple[str, ...] = ("dispatch", "release", "weight_tune")

FACTOR_NAMES: tuple[str, ...] = (
    "priority",
    "due_slack",
    "cr",
    "atc",
    "qtime_urgency",
    "downstream_starvation",
    "setup_affinity",
    "batch_fill",
)
ASPECT_NAMES: tuple[str, ...] = (
    "throughput",
    "cycle_time",
    "on_time",
    "qtime_risk",
    "wip_balance",
    "bottleneck_util",
    "setup",
    "batch_fill",
)
KNOWN_WEIGHTS: frozenset[str] = frozenset(FACTOR_NAMES) | frozenset(ASPECT_NAMES)

# Same numbers as resilimes.smt.fab, copied so this package does not import
# the simulator. Used only by opt-in batching.
_BATCH_MAX_WAIT_SEC = 1800.0
_HOT_BATCH_WAIT_SEC = 600.0

_PROFILE_FIELDS = (
    "profile_id",
    "horizon",
    "method",
    "version",
    "weights",
    "lex_order",
    "slack_scale_sec",
    "atc_k",
    "lookahead_depth",
    "lookahead_width",
    "alns_iters",
    "alns_q",
    "alns_fraction",
    "alns_t0",
    "alns_cool",
    "alns_time_sec",
    "local_search_moves",
    "batch_max_wait_sec",
    "hot_batch_wait_sec",
    "weight_step",
    "weight_cap",
    "min_improve",
)


@dataclass(frozen=True)
class WeightProfile:
    """Immutable weights. The content hash changes when any field changes."""

    profile_id: str
    horizon: str
    method: str
    version: int
    weights: tuple[tuple[str, float], ...]
    lex_order: tuple[str, ...]
    slack_scale_sec: float = 3600.0
    atc_k: float = 2.0
    lookahead_depth: int = 0
    lookahead_width: int = 8
    alns_iters: int = 0
    alns_q: int = 2
    alns_fraction: float = 0.2
    alns_t0: float = 1.0
    alns_cool: float = 0.9
    alns_time_sec: float = 1.0
    local_search_moves: int = 64
    batch_max_wait_sec: float = _BATCH_MAX_WAIT_SEC
    hot_batch_wait_sec: float = _HOT_BATCH_WAIT_SEC
    weight_step: float = 0.1
    weight_cap: float = 10.0
    min_improve: float = 1e-6

    def __post_init__(self) -> None:
        if self.horizon not in HORIZONS:
            raise ValueError(f"unknown horizon {self.horizon}")
        if self.method not in METHODS:
            raise ValueError(f"unknown method {self.method}")
        if not self.profile_id:
            raise ValueError("profile_id is empty")
        if self.version < 1:
            raise ValueError("version must be >= 1")
        names = [name for name, _weight in self.weights]
        if len(names) != len(set(names)):
            raise ValueError("duplicate weight name")
        unknown = [name for name in names if name not in KNOWN_WEIGHTS]
        if unknown:
            raise ValueError(f"unknown weight {unknown[0]}")
        for name in self.lex_order:
            if name not in KNOWN_WEIGHTS:
                raise ValueError(f"unknown lex key {name}")
        if self.slack_scale_sec <= 0 or self.atc_k <= 0:
            raise ValueError("scales must be positive")
        if self.lookahead_depth not in (0, 1):
            raise ValueError("lookahead_depth must be 0 or 1")
        if self.lookahead_width < 1 or self.alns_iters < 0 or self.alns_q < 1:
            raise ValueError("lookahead width, alns iters, or alns q out of range")
        if not 0.0 <= self.alns_fraction <= 1.0:
            raise ValueError("alns_fraction must be in [0, 1]")
        if self.weight_step <= 0 or self.weight_cap <= 0:
            raise ValueError("weight step and cap must be positive")

    def weight_of(self, name: str) -> float:
        for key, weight in self.weights:
            if key == name:
                return weight
        return 0.0

    def to_body(self) -> dict[str, Any]:
        return {
            "profile_id": self.profile_id,
            "horizon": self.horizon,
            "method": self.method,
            "version": self.version,
            "weights": [[name, weight] for name, weight in self.weights],
            "lex_order": list(self.lex_order),
            "slack_scale_sec": self.slack_scale_sec,
            "atc_k": self.atc_k,
            "lookahead_depth": self.lookahead_depth,
            "lookahead_width": self.lookahead_width,
            "alns_iters": self.alns_iters,
            "alns_q": self.alns_q,
            "alns_fraction": self.alns_fraction,
            "alns_t0": self.alns_t0,
            "alns_cool": self.alns_cool,
            "alns_time_sec": self.alns_time_sec,
            "local_search_moves": self.local_search_moves,
            "batch_max_wait_sec": self.batch_max_wait_sec,
            "hot_batch_wait_sec": self.hot_batch_wait_sec,
            "weight_step": self.weight_step,
            "weight_cap": self.weight_cap,
            "min_improve": self.min_improve,
        }

    def content_hash(self) -> str:
        return content_hash(self.to_body())


def profile_from_mapping(data: Mapping[str, Any]) -> WeightProfile:
    """Build a profile. Unknown keys are rejected."""
    extra = set(data) - set(_PROFILE_FIELDS)
    if extra:
        raise ValueError(f"unknown profile fields: {sorted(extra)}")
    missing = [
        key for key in ("profile_id", "horizon", "method", "version", "weights") if key not in data
    ]
    if missing:
        raise ValueError(f"missing profile fields: {missing}")
    weights = tuple((str(name), float(weight)) for name, weight in data["weights"])
    lex = tuple(str(name) for name in data.get("lex_order", ()))
    kwargs: dict[str, Any] = {
        "profile_id": str(data["profile_id"]),
        "horizon": str(data["horizon"]),
        "method": str(data["method"]),
        "version": int(data["version"]),
        "weights": weights,
        "lex_order": lex,
    }
    for key in _PROFILE_FIELDS:
        if key in kwargs or key not in data:
            continue
        kwargs[key] = data[key]
    return WeightProfile(**kwargs)


def profile_from_json(text: str) -> WeightProfile:
    loaded = json.loads(text)
    if not isinstance(loaded, dict):
        raise ValueError("profile JSON must be an object")
    return profile_from_mapping(loaded)


def dispatch_default() -> WeightProfile:
    return WeightProfile(
        profile_id="dispatch-default",
        horizon="dispatch",
        method="weighted",
        version=1,
        weights=(
            ("qtime_urgency", 3.0),
            ("due_slack", 1.0),
            ("cr", 0.5),
            ("atc", 0.5),
            ("priority", 2.0),
            ("setup_affinity", 1.0),
            ("batch_fill", 0.8),
            ("downstream_starvation", 0.7),
        ),
        lex_order=("qtime_urgency", "on_time", "throughput"),
        lookahead_depth=0,
        alns_iters=0,
    )


def rolling_default() -> WeightProfile:
    return WeightProfile(
        profile_id="rolling-default",
        horizon="rolling",
        method="weighted",
        version=1,
        weights=(
            ("bottleneck_util", 2.0),
            ("qtime_risk", 3.0),
            ("setup", 1.0),
            ("batch_fill", 1.0),
            ("on_time", 1.5),
            ("throughput", 1.0),
        ),
        lex_order=("qtime_risk", "on_time", "throughput"),
        alns_iters=20,
    )


def planning_default() -> WeightProfile:
    return WeightProfile(
        profile_id="planning-default",
        horizon="planning",
        method="lexicographic",
        version=1,
        weights=(("on_time", 1.0), ("bottleneck_util", 1.0), ("throughput", 1.0)),
        lex_order=("on_time", "bottleneck_util", "throughput"),
    )


def release_default() -> WeightProfile:
    return WeightProfile(
        profile_id="release-default",
        horizon="release",
        method="lexicographic",
        version=1,
        weights=(("qtime_risk", 1.0), ("on_time", 1.0), ("wip_balance", 1.0)),
        lex_order=("qtime_risk", "on_time", "wip_balance"),
    )


@dataclass(frozen=True)
class EngineConfig:
    """Runtime switch. ``mode='off'`` means the engine is not consulted."""

    mode: str = "off"
    seed: int = 0
    horizon: str = "dispatch"
    bottleneck_k: int = 1
    exact_time_limit_sec: float = 2.0
    drl_role: str = "weight_tune"
    min_confidence: float = 0.0

    def __post_init__(self) -> None:
        if self.mode not in OPT_MODES:
            raise ValueError(f"Unknown RESILIMES_OPT_ENGINE {self.mode}")
        if self.horizon not in HORIZONS:
            raise ValueError(f"unknown horizon {self.horizon}")
        if self.drl_role not in DRL_ROLES:
            raise ValueError(f"unknown drl_role {self.drl_role}")
        if self.bottleneck_k < 1:
            raise ValueError("bottleneck_k must be >= 1")
        if self.exact_time_limit_sec <= 0:
            raise ValueError("exact_time_limit_sec must be positive")
        if self.min_confidence < 0:
            raise ValueError("min_confidence must be >= 0")

    @staticmethod
    def from_env(environ: Mapping[str, str] | None = None) -> EngineConfig:
        """Read the mode switch and nothing else."""
        env = os.environ if environ is None else environ
        raw = env.get("RESILIMES_OPT_ENGINE", "").strip() or "off"
        return EngineConfig(mode=raw)
