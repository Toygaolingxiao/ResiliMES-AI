"""MBS and NACH batch release. Opt-in only; the simulator's batch rule is unchanged."""

from __future__ import annotations

from dataclasses import dataclass

from resilimes.optimize.config import WeightProfile


@dataclass(frozen=True)
class BatchDecision:
    start: bool
    wait_until: float | None
    reason: str
    members: tuple[int, ...]


def decide_batch(
    *,
    now: float,
    oldest_ready: float,
    member_lots: tuple[int, ...],
    batch_min: int,
    batch_max: int,
    next_arrival: float | None,
    hot: bool,
    oldest_hot_ready: float | None,
    profile: WeightProfile,
    alternative_available: bool,
    wait_saves: float = 0.0,
) -> BatchDecision:
    """Decide whether the queued same-recipe lots should open a batch now.

    ``wait_saves > 0`` means the caller already judged that waiting for
    ``next_arrival`` improves the weighted score. Without an arrival forecast
    the rule is MBS.
    """
    queued = len(member_lots)
    if queued == 0 or batch_max <= 0:
        return BatchDecision(False, None, "empty", ())
    wait_cap = oldest_ready + profile.batch_max_wait_sec
    if hot and oldest_hot_ready is not None:
        wait_cap = min(wait_cap, oldest_hot_ready + profile.hot_batch_wait_sec)
    take = member_lots[:batch_max]
    if queued >= batch_min:
        room = queued < batch_max
        if room and next_arrival is not None and next_arrival <= wait_cap and wait_saves > 0:
            return BatchDecision(False, next_arrival, "nach_wait", ())
        return BatchDecision(True, None, "min_met", take)
    if now >= wait_cap - 1e-9:
        if alternative_available:
            return BatchDecision(False, None, "alternative", ())
        return BatchDecision(True, None, "min_not_met", take)
    if next_arrival is not None and next_arrival <= wait_cap:
        return BatchDecision(False, next_arrival, "nach_wait", ())
    return BatchDecision(False, wait_cap, "mbs_wait", ())
