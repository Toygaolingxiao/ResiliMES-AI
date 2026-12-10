"""Pure-ish dispatch decision entry (#137 F2 / #145).

``decide(sim, tool, moment)`` wraps ``select_lots`` so simulation and future
P3 services share one return type. Ranking inputs can also be frozen into a
``RankSnapshot`` and scored without a live ``_Sim``.

When ``sim.decision_recorder`` is attached, ``select_lots`` additionally
leaves one ``DecisionRecord`` per call (Issue #170 S2: named gates G0-G7,
the winner's rank and priority parts, per-decision gap-reason counts, the
Q-time urgent override); the ``Decision`` return value is unchanged.

When ``sim.shadow_run`` is attached (Issue #170 S3), each decision is
first shadow-evaluated under the shadow ParameterPack on an isolated
same-state view, then the real decision runs and the pair is compared.
Shadow failures are counted on the ShadowRun and never reach the real
decision.

``kernel.dispatch.choose`` remains the small-bay sample path and is not the
product decide entry.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
from typing import Any

from resilimes.dispatch.select import _select_lots_detailed, select_lots
from resilimes.dispatch.types import Decision
from resilimes.priority import priority as build_priority
from resilimes.priority import tiered_key


@dataclass(frozen=True)
class RankSnapshot:
    """Frozen inputs for a single-lot ranking (replayable in unit tests)."""

    policy: str
    order_class: str
    slack_sec: float
    setup_sec: float
    ped: float
    ready_sec: float
    due_sec: float
    lot: int


def rank_from_snapshot(snapshot: RankSnapshot) -> tuple[float, ...]:
    """Lexicographic key for one lot from a frozen snapshot. Smaller wins."""
    if snapshot.policy == "fifo":
        return (snapshot.ready_sec, snapshot.due_sec, float(snapshot.lot))
    if snapshot.policy == "edd":
        return (snapshot.due_sec, snapshot.ready_sec, float(snapshot.lot))
    if snapshot.policy == "cr":
        remain = max(snapshot.slack_sec + (snapshot.due_sec - snapshot.ready_sec), 1e-9)
        cr = (snapshot.due_sec - snapshot.ready_sec) / remain
        return (cr, snapshot.due_sec, float(snapshot.lot))
    # Default / resilimes: same tiered key the live path uses.
    key = tiered_key(
        order_class=snapshot.order_class,
        slack_sec=snapshot.slack_sec,
        setup_sec=snapshot.setup_sec,
        ped=snapshot.ped,
    )
    return (*key, snapshot.ready_sec, float(snapshot.lot))


def decide_from_ranks(
    *,
    singles: tuple[tuple[int, tuple[float, ...]], ...],
    wake_at: float | None = None,
    reason: str = "",
) -> Decision:
    """Pick the best single lot from precomputed ranks. No ``_Sim`` needed."""
    if not singles:
        return Decision(lots=(), wake_at=wake_at, reason=reason)
    best_lot, _ = min(singles, key=lambda item: item[1])
    return Decision(lots=(best_lot,), wake_at=None, reason=reason)


def decide(sim: Any, tool: int, moment: float, priority: Any = None) -> Decision:
    """Select lots for ``tool`` at ``moment`` on a live (or fake) sim.

    ``priority`` is reserved for a future schedule/priority bag; unused today
    because the sim already carries plan bands and the tiered key is computed
    inside ranking. Signature matches epic ``decide(snapshot, schedule, priority)``
    with ``sim`` standing in for the live snapshot.
    """
    del priority
    shadow = getattr(sim, "shadow_run", None)
    if shadow is None:
        lots, wake_at, reason = select_lots(sim, tool, moment)
        return Decision(lots=tuple(lots), wake_at=wake_at, reason=reason)
    shadow_detail = None
    shadow_error = None
    try:
        shadow_detail = shadow._evaluate(sim, tool, moment)
    except Exception as exc:  # shadow must never break the real decision
        shadow_error = type(exc).__name__
    lots, wake_at, reason, detail, detail_error = _select_lots_detailed(
        sim, tool, moment, collect_detail=True
    )
    try:
        shadow._observe(
            detail,
            shadow_detail,
            actual_error=detail_error,
            shadow_error=shadow_error,
            tool=tool,
            moment=moment,
        )
    except Exception as exc:  # comparison failure is a shadow error, counted
        with contextlib.suppress(Exception):
            shadow._note_error(exc)
    return Decision(lots=tuple(lots), wake_at=wake_at, reason=reason)


def priority_for_snapshot(snapshot: RankSnapshot) -> Any:
    """``priority/`` view of the same frozen inputs (parity helper)."""
    return build_priority(
        order_class=snapshot.order_class,
        slack_sec=snapshot.slack_sec,
        setup_sec=snapshot.setup_sec,
        ped=snapshot.ped,
        ready_sec=snapshot.ready_sec,
        lot=snapshot.lot,
    )
