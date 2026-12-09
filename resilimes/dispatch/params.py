"""Versioned scheduling parameter pack (Issue #170 §3.1, S1).

Every tunable numeric threshold the dispatcher, the tick and the freezer
read is gathered here as one frozen, versioned value object. The pack is
the single place where environment overrides land (``pack_from_env``);
everything downstream reads the pack, never the environment or a module
constant, for the fields the pack owns.

Scope, stated exactly (the absolute version of this claim was false):
the hash covers the pack's fields only — the 13 numeric / switch fields
below. Behaviour dimensions outside the pack are listed in
``OUT_OF_PACK_BEHAVIOUR``; the same ``(pack_id, content_hash)`` can still
mean different behaviour if those dimensions differ. Identity is the
``(pack_id, content_hash)`` pair: ``pack_id`` alone is only the version
(``params/v1``); derived packs keep it and differ by hash.

Defaults are the live constants, field by field (source file and line in
each comment). Nothing is tuned: ``default_pack()`` must reproduce the
pre-S1 behaviour exactly, which the golden tests pin.
"""

from __future__ import annotations

import hashlib
import math
import os
from dataclasses import asdict, dataclass, replace
from typing import Any

from resilimes.dispatch.constants import HQ_FALLBACK_SEC, SLACK_CANDIDATE_SEC
from resilimes.explain.schema import canonical_json
from resilimes.smt.fab import LOOKAHEAD, WIP_FLOOR, WIP_PER_TOOL
from resilimes.smt.freeze import (
    DEFAULT_FREEZE_LOTS,
    DEFAULT_FREEZE_SEC,
    FreezeConfig,
)

PACK_ID = "params/v1"

# Behaviour dimensions that change dispatch but are NOT pack fields (and
# therefore not in the hash). They are recorded elsewhere where one exists
# (RunResult.plan_used / hard_qtime / sched_freeze / layout) or declared
# here so no reader mistakes the pack hash for a whole-run fingerprint.
OUT_OF_PACK_BEHAVIOUR = (
    "sched_mode (RESILIMES_SCHED_MODE: plan vs strict_qtime)",
    "hard_qtime (RESILIMES_HARD_QTIME)",
    "fab layout (RESILIMES_FAB_LAYOUT)",
    "freeze log path (RESILIMES_TICK_LOG: output path only, does not change dispatch decisions)",
    "explicit plan / shift_lead / gap_recorder passed to make_sim",
)

# Q-time r2 fix numbers known to the engine (simulate.default_r2_fixes).
_KNOWN_R2_FIXES = (1, 2, 3)


@dataclass(frozen=True)
class ParameterPack:
    """All tunable scheduling thresholds, plus S6 placeholders.

    Placeholders (``bottleneck_load_threshold``, ``rolling_plan``,
    ``planned_families``) are registered in v1 and consumed only from S6;
    v1 runs read them nowhere, so registering them changes no behaviour.
    """

    pack_id: str = PACK_ID
    # Dispatch candidate cap: smt/fab.py:37 LOOKAHEAD (read via sim).
    candidate_cap: int = LOOKAHEAD
    # Candidate cap while the family queue is over its WIP threshold:
    # dispatch/select.py literal (``limit = 8 if over_cap ...``).
    over_cap_limit: int = 8
    # dispatch/constants.py:12 SLACK_CANDIDATE_SEC.
    slack_candidate_sec: float = SLACK_CANDIDATE_SEC
    # dispatch/constants.py:10 HQ_FALLBACK_SEC.
    hq_fallback_sec: float = HQ_FALLBACK_SEC
    # smt/fab.py:73 WIP_PER_TOOL.
    wip_per_tool: int = WIP_PER_TOOL
    # smt/fab.py:74 WIP_FLOOR (threshold formula in smt/simulate.py).
    wip_floor: int = WIP_FLOOR
    # smt/simulate.py:409 DEFAULT_R2_FIXES; env RESILIMES_QTIME_FIX1=1 gives
    # (1, 2, 3) (same rule as simulate.default_r2_fixes()).
    r2_fixes: tuple[int, ...] = (2, 3)
    # smt/freeze.py:58 DEFAULT_FREEZE_LOTS.
    freeze_lots: int = DEFAULT_FREEZE_LOTS
    # smt/freeze.py:59 DEFAULT_FREEZE_SEC (30 * 60.0).
    freeze_sec: float = DEFAULT_FREEZE_SEC
    # Frozen-zone switch (smt/freeze.py FreezeConfig.enabled); off by default.
    freeze_enabled: bool = False
    # Frozen-zone tracking switch (smt/freeze.py FreezeConfig.track).
    freeze_track: bool = False
    # smt/simulate.py:79 REPLAN_SEC.
    replan_sec: float = 300.0
    # S6 placeholder: bottleneck load-ratio threshold (not consumed in v1).
    bottleneck_load_threshold: float | None = None
    # S6 placeholder: tick-triggered rolling-plan rebuild (not consumed in v1).
    rolling_plan: bool = False
    # S6 placeholder: families with materialised backward placement.
    planned_families: tuple[str, ...] = ("litho",)

    def __post_init__(self) -> None:
        """Normalize spellings and reject invalid values, at construction.

        The hash must track behaviour, not spelling: ``300`` and ``300.0``
        are the same tick period, ``(3, 2)`` and ``(2, 3)`` select the same
        fixes, and a list-typed ``r2_fixes`` must not smuggle mutability
        into a frozen pack. ``with_updates`` goes through here too, so the
        pack is the only behaviour-change channel and it fails fast.
        ``object.__setattr__`` can still bypass a frozen dataclass; that is
        a known Python limitation, not a security boundary — do not rely on
        freezing against hostile code.
        """
        if not isinstance(self.pack_id, str) or self.pack_id != PACK_ID:
            raise ValueError(f"pack_id must be {PACK_ID!r}, got {self.pack_id!r}")
        object.__setattr__(self, "candidate_cap", _as_int(self.candidate_cap, "candidate_cap"))
        object.__setattr__(self, "over_cap_limit", _as_int(self.over_cap_limit, "over_cap_limit"))
        object.__setattr__(self, "wip_per_tool", _as_int(self.wip_per_tool, "wip_per_tool"))
        object.__setattr__(self, "wip_floor", _as_int(self.wip_floor, "wip_floor"))
        object.__setattr__(self, "freeze_lots", _as_int(self.freeze_lots, "freeze_lots"))
        object.__setattr__(
            self,
            "slack_candidate_sec",
            _as_finite_float(self.slack_candidate_sec, "slack_candidate_sec"),
        )
        object.__setattr__(
            self, "hq_fallback_sec", _as_finite_float(self.hq_fallback_sec, "hq_fallback_sec")
        )
        object.__setattr__(self, "freeze_sec", _as_finite_float(self.freeze_sec, "freeze_sec"))
        object.__setattr__(self, "replan_sec", _as_finite_float(self.replan_sec, "replan_sec"))
        object.__setattr__(self, "freeze_enabled", _as_bool(self.freeze_enabled, "freeze_enabled"))
        object.__setattr__(self, "freeze_track", _as_bool(self.freeze_track, "freeze_track"))
        object.__setattr__(self, "rolling_plan", _as_bool(self.rolling_plan, "rolling_plan"))
        if self.bottleneck_load_threshold is not None:
            object.__setattr__(
                self,
                "bottleneck_load_threshold",
                _as_finite_float(self.bottleneck_load_threshold, "bottleneck_load_threshold"),
            )
        object.__setattr__(self, "r2_fixes", _as_fix_tuple(self.r2_fixes))
        object.__setattr__(self, "planned_families", _as_str_tuple(self.planned_families))
        if self.candidate_cap < 1:
            raise ValueError(f"candidate_cap must be >= 1, got {self.candidate_cap}")
        for name in ("over_cap_limit", "wip_per_tool", "wip_floor", "freeze_lots"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must be >= 0, got {getattr(self, name)}")
        for name in (
            "slack_candidate_sec",
            "hq_fallback_sec",
            "freeze_sec",
            "replan_sec",
            "bottleneck_load_threshold",
        ):
            value = getattr(self, name)
            if value is not None and value < 0:
                raise ValueError(f"{name} must be >= 0, got {value}")

    def body(self) -> dict[str, Any]:
        """Everything the hash covers: the full field set, pack_id included."""
        return asdict(self)

    def content_hash(self) -> str:
        """``sha256:`` + hex of the canonical JSON of the pack body.

        Same mode as the evidence seal (``resilimes.explain.schema``):
        sorted keys, compact separators, so field order never matters.
        This is a *content* hash, not a behaviour-equivalence class: two
        packs can hash differently yet behave identically (e.g. an S6
        placeholder changed, or a field spelled differently before
        normalisation) — the safe direction for a governance hash.
        """
        return "sha256:" + hashlib.sha256(canonical_json(self.body()).encode("utf-8")).hexdigest()

    def with_updates(self, **changes: Any) -> ParameterPack:
        """A new pack with ``changes`` applied; the original is untouched.

        Any behaviour change must go through here so the hash always moves
        with the behaviour it describes. Validation runs in ``__post_init__``.
        """
        return replace(self, **changes)


def _as_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be an int, got {value!r}")
    if isinstance(value, float):
        if not value.is_integer():
            raise ValueError(f"{name} must be an integer, got {value!r}")
        return int(value)
    return value


def _as_finite_float(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number, got {value!r}")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return result


def _as_bool(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise TypeError(f"{name} must be a bool, got {value!r}")
    return value


def _as_fix_tuple(value: Any) -> tuple[int, ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, (tuple, list)):
        raise TypeError(f"r2_fixes must be a tuple of ints, got {value!r}")
    fixes = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, int):
            raise TypeError(f"r2_fixes entries must be ints, got {item!r}")
        if item not in _KNOWN_R2_FIXES:
            raise ValueError(f"unknown r2 fix {item!r} (known: {_KNOWN_R2_FIXES})")
        fixes.append(item)
    return tuple(sorted(set(fixes)))


def _as_str_tuple(value: Any) -> tuple[str, ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, (tuple, list)):
        raise TypeError(f"planned_families must be a tuple of str, got {value!r}")
    names = []
    for item in value:
        if not isinstance(item, str) or not item:
            raise TypeError(f"planned_families entries must be non-empty str, got {item!r}")
        names.append(item)
    return tuple(sorted(set(names)))


def default_pack() -> ParameterPack:
    """The pack that reproduces pre-S1 behaviour exactly."""
    return ParameterPack()


def pack_from_env(freeze_cfg: FreezeConfig | None = None) -> ParameterPack:
    """Default pack with the environment overrides applied, in this one place.

    ``RESILIMES_QTIME_FIX1=1`` turns on Q-time r2 fix 1 (``r2_fixes``
    ``(1, 2, 3)``). Freeze fields come from ``FreezeConfig.from_env()``
    (``RESILIMES_SCHED_FREEZE`` / ``RESILIMES_SCHED_TRACK`` /
    ``RESILIMES_FREEZE_LOTS`` / ``RESILIMES_FREEZE_MIN``); the freeze log
    path (``RESILIMES_TICK_LOG``) is not a pack field and stays with the
    ``FreezeConfig``. The effective values enter the hash, so an
    env-overridden run can never masquerade as the default pack.
    Pass an already-read ``FreezeConfig`` to avoid reading the environment
    twice in one ``make_sim`` call; otherwise it is read here.
    Direct ``_Sim`` construction also goes through here, so an illegal
    freeze env value (e.g. ``RESILIMES_FREEZE_LOTS=abc``) fails fast with
    ``ValueError`` even on runs that never use the frozen zone.
    """
    pack = default_pack()
    cfg = freeze_cfg if freeze_cfg is not None else FreezeConfig.from_env()
    r2_fixes: tuple[int, ...] = (
        (1, 2, 3) if os.environ.get("RESILIMES_QTIME_FIX1", "").strip() == "1" else pack.r2_fixes
    )
    return pack.with_updates(
        r2_fixes=r2_fixes,
        freeze_lots=cfg.max_lots,
        freeze_sec=cfg.max_sec,
        freeze_enabled=cfg.enabled,
        freeze_track=cfg.track,
    )
