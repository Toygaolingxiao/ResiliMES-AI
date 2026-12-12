"""Nested, chained, and overlapping Q-time windows on one lot.

A window opens when the origin step finishes and the target step must start
within ``limit_sec`` of that instant. Earliest starts come only from release
and precedence. A delay tightens a window when it pushes the target later
than the origin; a delay that shifts both ends leaves that window's slack
unchanged and tightens whatever sits outside it.

This module does not import the simulator. Dataset CQT rows can be imported
with ``windows_from_cqt``; that helper never runs on the default dispatch path.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum


class WindowKind(StrEnum):
    SINGLE = "single"
    NESTED = "nested"
    CHAINED = "chained"
    OVERLAPPING = "overlapping"


@dataclass(frozen=True)
class QWindow:
    window_id: str
    lot: int
    origin: int
    target: int
    limit_sec: float
    kind: WindowKind
    parent_id: str | None = None
    chain_id: str | None = None
    chain_index: int = 0
    hard: bool = True
    opened_at: float | None = None

    def __post_init__(self) -> None:
        if not self.window_id:
            raise ValueError("window_id is empty")
        if self.target <= self.origin:
            raise ValueError(f"{self.window_id}: target must be after origin")
        if self.limit_sec < 0:
            raise ValueError(f"{self.window_id}: limit must be >= 0")
        if self.kind is WindowKind.NESTED and not self.parent_id:
            raise ValueError(f"{self.window_id}: nested window needs parent_id")
        if self.kind is WindowKind.CHAINED and not self.chain_id:
            raise ValueError(f"{self.window_id}: chained window needs chain_id")
        if self.chain_index < 0:
            raise ValueError(f"{self.window_id}: chain_index must be >= 0")


@dataclass(frozen=True)
class StepTime:
    proc_sec: float
    transport_after_sec: float = 0.0

    def __post_init__(self) -> None:
        if self.proc_sec < 0 or self.transport_after_sec < 0:
            raise ValueError("process and transport must be >= 0")


@dataclass(frozen=True)
class LotRoute:
    """One lot's remaining steps. ``extra_wait[i]`` is delay added at step i."""

    lot: int
    ready_sec: float
    due_finish_sec: float
    steps: tuple[StepTime, ...]
    extra_wait: tuple[float, ...] = ()

    def __post_init__(self) -> None:
        if not self.steps:
            raise ValueError("route has no steps")
        if self.extra_wait and len(self.extra_wait) != len(self.steps):
            raise ValueError("extra_wait length must match steps")

    def waits(self) -> tuple[float, ...]:
        if not self.extra_wait:
            return tuple(0.0 for _ in self.steps)
        return self.extra_wait


@dataclass(frozen=True)
class WindowSlack:
    window_id: str
    kind: str
    origin: int
    target: int
    limit_sec: float
    slack_sec: float
    hard: bool
    opened: bool


@dataclass(frozen=True)
class Propagation:
    lot: int
    earliest: tuple[float, ...]
    latest_due: tuple[float, ...]
    latest: tuple[float, ...]
    windows: tuple[WindowSlack, ...]
    binding_window: str | None
    binding_kind: str
    binding_slack: float
    due_late: bool

    @property
    def hard_feasible(self) -> bool:
        """Hard windows still have non-negative slack. Due date is not a gate."""
        return all(item.slack_sec >= -1e-9 or not item.hard for item in self.windows)


def with_delay(route: LotRoute, step: int, delay: float) -> LotRoute:
    """Push ``step`` later by ``delay`` seconds and leave earlier steps put."""
    if delay < 0:
        raise ValueError("delay must be >= 0")
    if step < 0 or step >= len(route.steps):
        raise ValueError("step out of range")
    waits = list(route.waits())
    waits[step] += delay
    return replace(route, extra_wait=tuple(waits))


def earliest_starts(route: LotRoute) -> list[float]:
    extra = route.waits()
    starts = [0.0] * len(route.steps)
    starts[0] = route.ready_sec + extra[0]
    for index, step in enumerate(route.steps[:-1]):
        starts[index + 1] = (
            starts[index] + step.proc_sec + step.transport_after_sec + extra[index + 1]
        )
    return starts


def _due_latest(route: LotRoute) -> list[float]:
    count = len(route.steps)
    latest = [math.inf] * count
    latest[-1] = route.due_finish_sec - route.steps[-1].proc_sec
    for index in range(count - 2, -1, -1):
        step = route.steps[index]
        latest[index] = min(
            latest[index],
            latest[index + 1] - step.proc_sec - step.transport_after_sec,
        )
    return latest


def _check_nested(windows: Sequence[QWindow]) -> None:
    by_id = {window.window_id: window for window in windows}
    if len(by_id) != len(windows):
        raise ValueError("duplicate window_id")
    for window in windows:
        if window.kind is not WindowKind.NESTED:
            continue
        parent = by_id.get(window.parent_id or "")
        if parent is None or parent.lot != window.lot:
            raise ValueError(f"{window.window_id}: parent {window.parent_id} missing")
        if window.origin < parent.origin or window.target > parent.target:
            raise ValueError(f"{window.window_id}: not inside parent {parent.window_id}")


def _slack_of(window: QWindow, route: LotRoute, starts: Sequence[float]) -> float:
    if window.opened_at is not None:
        return window.opened_at + window.limit_sec - starts[window.target]
    gap = route.steps[window.origin].proc_sec + window.limit_sec
    return gap - (starts[window.target] - starts[window.origin])


def propagate(route: LotRoute, windows: Sequence[QWindow]) -> Propagation:
    """Earliest / latest starts and per-window slack for ``route.lot``."""
    mine = tuple(window for window in windows if window.lot == route.lot)
    for window in mine:
        if window.target >= len(route.steps) or window.origin >= len(route.steps):
            raise ValueError(f"{window.window_id}: step outside the route")
    _check_nested(mine)
    starts = earliest_starts(route)
    due_latest = _due_latest(route)
    latest = list(due_latest)
    for window in mine:
        if window.opened_at is None:
            continue
        deadline = window.opened_at + window.limit_sec
        latest[window.target] = min(latest[window.target], deadline)
        for index in range(window.target - 1, -1, -1):
            step = route.steps[index]
            bound = latest[index + 1] - step.proc_sec - step.transport_after_sec
            latest[index] = min(latest[index], bound)
    slacks = tuple(
        WindowSlack(
            window_id=window.window_id,
            kind=window.kind.value,
            origin=window.origin,
            target=window.target,
            limit_sec=window.limit_sec,
            slack_sec=_slack_of(window, route, starts),
            hard=window.hard,
            opened=window.opened_at is not None,
        )
        for window in mine
    )
    due_slack = [due_latest[index] - starts[index] for index in range(len(starts))]
    binding_window: str | None = None
    binding_kind = "none"
    binding_slack = math.inf
    if slacks:
        winner = min(slacks, key=lambda item: (item.slack_sec, item.window_id))
        binding_window = winner.window_id
        binding_kind = "window"
        binding_slack = winner.slack_sec
    if due_slack:
        tight_due = min(due_slack)
        if tight_due < binding_slack:
            binding_window = None
            binding_kind = "due"
            binding_slack = tight_due
    if binding_slack is math.inf:
        binding_slack = math.inf
        binding_kind = "none"
    due_late = any(starts[index] > due_latest[index] + 1e-9 for index in range(len(starts)))
    return Propagation(
        lot=route.lot,
        earliest=tuple(starts),
        latest_due=tuple(due_latest),
        latest=tuple(latest),
        windows=slacks,
        binding_window=binding_window,
        binding_kind=binding_kind,
        binding_slack=binding_slack,
        due_late=due_late,
    )


def slack_by_id(prop: Propagation) -> dict[str, float]:
    return {item.window_id: item.slack_sec for item in prop.windows}


def start_opens_broken_hard_window(prop: Propagation, step: int) -> bool:
    """True when starting ``step`` would open a hard window that is already late.

    A lot already inside an open window is not masked: stopping it cannot
    repair the window. Only the origin of a window that has not opened yet
    is refused.
    """
    for item in prop.windows:
        if item.hard and not item.opened and item.origin == step and item.slack_sec < -1e-9:
            return True
    return False


def chain_entry_blocked(
    windows: Sequence[QWindow],
    lot_steps: Mapping[int, int],
    lot: int,
    step: int,
    cap: int | None,
) -> bool:
    """Block a new entry into a chain whose committed WIP is already at ``cap``.

    A lot counts as committed once its current step is strictly after the
    chain's first origin and still before the chain's last target. Lots
    waiting on the entry step are the ones this gate can refuse. Lots already
    past the entry are not refused.
    """
    if cap is None:
        return False
    if cap < 0:
        raise ValueError("cap must be >= 0 or None")
    grouped: dict[str, list[QWindow]] = {}
    for window in windows:
        if window.chain_id:
            grouped.setdefault(window.chain_id, []).append(window)
    for members in grouped.values():
        origin0 = min(window.origin for window in members)
        end = max(window.target for window in members)
        if step != origin0:
            continue
        current = lot_steps.get(lot, step)
        if origin0 < current < end:
            continue
        committed = sum(1 for other, at in lot_steps.items() if other != lot and origin0 < at < end)
        if committed + 1 > cap:
            return True
    return False


def windows_from_cqt(
    lot: int,
    limits: Sequence[float],
    targets: Sequence[int],
) -> tuple[QWindow, ...]:
    """Turn dataset CQT columns into windows.

    Each positive limit becomes one window. When one window's target step is
    the next window's origin, those windows are one chain. Nothing here is
    consulted by the default dispatcher.
    """
    if len(limits) != len(targets):
        raise ValueError("limits and targets differ in length")
    raw: list[tuple[int, float, int]] = []
    for origin, (limit, target) in enumerate(zip(limits, targets, strict=True)):
        if limit > 0 and target > origin:
            raw.append((origin, float(limit), int(target)))
    raw.sort(key=lambda item: (item[0], item[2]))
    chains: list[list[tuple[int, float, int]]] = []
    for item in raw:
        if chains and chains[-1][-1][2] == item[0]:
            chains[-1].append(item)
        else:
            chains.append([item])
    built: list[QWindow] = []
    for group in chains:
        chained = len(group) >= 2
        chain_id = f"chain-{lot}-{group[0][0]}" if chained else None
        for index, (origin, limit, target) in enumerate(group):
            built.append(
                QWindow(
                    window_id=f"cqt-{lot}-{origin}",
                    lot=lot,
                    origin=origin,
                    target=target,
                    limit_sec=limit,
                    kind=WindowKind.CHAINED if chained else WindowKind.SINGLE,
                    chain_id=chain_id,
                    chain_index=index if chained else 0,
                )
            )
    return tuple(built)


def contract_route() -> tuple[LotRoute, tuple[QWindow, ...]]:
    """The numerical example locked in the architecture doc."""
    steps = tuple(StepTime(10.0) for _ in range(4))
    route = LotRoute(lot=7, ready_sec=0.0, due_finish_sec=80.0, steps=steps)
    windows = (
        QWindow("P", 7, 0, 3, 50.0, WindowKind.SINGLE),
        QWindow("C", 7, 1, 2, 15.0, WindowKind.NESTED, parent_id="P"),
        QWindow("A", 7, 0, 1, 20.0, WindowKind.CHAINED, chain_id="C1", chain_index=0),
        QWindow("B", 7, 1, 2, 18.0, WindowKind.CHAINED, chain_id="C1", chain_index=1),
        QWindow("OA", 7, 0, 2, 40.0, WindowKind.OVERLAPPING),
        QWindow("OB", 7, 1, 3, 35.0, WindowKind.OVERLAPPING),
    )
    return route, windows
