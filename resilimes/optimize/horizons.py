"""Targets passed down, feedback passed up, and when a plan stops being valid."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from resilimes.explain.schema import content_hash

TRIGGERS: tuple[str, ...] = (
    "expiry",
    "tool_down",
    "qtime_slack",
    "deviation_burst",
    "wip_cap",
    "manual",
)


@dataclass(frozen=True)
class HorizonThresholds:
    """Defaults from the architecture: 15 min validity, 600 s slack, 8 deviations."""

    valid_for_sec: float = 900.0
    slack_trigger_sec: float = 600.0
    deviation_burst: int = 8
    nervousness_hold: float = 0.4
    min_improve: float = 1e-6


@dataclass(frozen=True)
class TargetBundle:
    """What a slower horizon hands to a faster one."""

    horizon: str
    issued_at: float
    valid_until: float
    state_hash: str
    release_caps: tuple[tuple[str, int], ...] = ()
    step_latest: tuple[tuple[int, int, float], ...] = ()
    queue: tuple[tuple[int, tuple[int, ...]], ...] = ()
    profile_id: str = ""

    def cap_for(self, key: str) -> int | None:
        for name, cap in self.release_caps:
            if name == key:
                return cap
        return None


@dataclass(frozen=True)
class Feedback:
    """What a faster horizon reports back. It does not rewrite the slower plan."""

    horizon: str
    at: float
    deviations: int
    qtime_risk_lots: tuple[int, ...]
    bottleneck_utils: tuple[tuple[int, float], ...]
    nervousness: float
    shortfall: float


def state_hash(payload: Mapping[str, Any]) -> str:
    """Canonical hash of plain JSON-able state. No secrets belong in ``payload``."""
    return content_hash(dict(payload))


def plan_valid(bundle: TargetBundle | None, now: float, current_hash: str) -> bool:
    """A queue head is trusted only inside the window and on the same state."""
    if bundle is None:
        return False
    return now < bundle.valid_until and current_hash == bundle.state_hash


def replan_trigger(
    *,
    now: float,
    bundle: TargetBundle | None,
    tool_down: bool = False,
    min_slack: float | None = None,
    deviations: int = 0,
    wip_over: bool = False,
    manual: bool = False,
    thresholds: HorizonThresholds | None = None,
) -> str | None:
    """First matching trigger, or None when the current plan still stands."""
    limits = thresholds or HorizonThresholds()
    if manual:
        return "manual"
    if bundle is None or now >= bundle.valid_until:
        return "expiry"
    if tool_down:
        return "tool_down"
    if min_slack is not None and min_slack < limits.slack_trigger_sec:
        return "qtime_slack"
    if deviations > limits.deviation_burst:
        return "deviation_burst"
    if wip_over:
        return "wip_cap"
    return None


def queue_nervousness(previous: tuple[int, ...], current: tuple[int, ...]) -> float:
    """Share of lots whose position changed, including lots that appeared or left."""
    old_at = {lot: index for index, lot in enumerate(previous)}
    new_at = {lot: index for index, lot in enumerate(current)}
    lots = set(old_at) | set(new_at)
    if not lots:
        return 0.0
    changed = sum(1 for lot in lots if old_at.get(lot) != new_at.get(lot))
    return changed / len(lots)


def accept_replacement(
    old_objective: float,
    new_objective: float,
    nervousness: float,
    *,
    thresholds: HorizonThresholds | None = None,
) -> bool:
    """Keep a jittery plan only when the higher-better objective actually improves."""
    limits = thresholds or HorizonThresholds()
    if nervousness <= limits.nervousness_hold:
        return True
    return new_objective > old_objective + limits.min_improve
