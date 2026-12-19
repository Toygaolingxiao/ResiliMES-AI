"""Core immutable state model and five runtime invariants (DD-STA-01, REQ-E-07)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from resilimes.contracts.common import Lifecycle

from .events import EventKind, SimEvent


class InvariantViolationError(RuntimeError):
    """Raised immediately when any of the 5 state invariants is violated (REQ-E-07)."""


@dataclass(frozen=True, slots=True)
class QTimeCoreState:
    """Per-lot active Q-time state (DD-STA-01 §1.2)."""

    target_step_id: str | None = None
    origin_step_id: str | None = None
    deadline_ms: int = 0
    limit_ms: int = 0
    inherited: bool = False
    gen: int = 0
    pending: bool = False

    @property
    def is_open(self) -> bool:
        return self.target_step_id is not None


@dataclass(frozen=True, slots=True)
class LotCoreState:
    """Core per-lot execution state (DD-STA-01 §1.1)."""

    lot_id: str
    family_id: str
    step_id: str
    sequence: int
    lifecycle: Lifecycle
    ready_ms: int = 0
    entry_ms: int = 0
    tool_id: str | None = None
    dedicate_tool_id: str | None = None
    rework_count: int = 0
    finished_ms: int | None = None
    due_ms: int | None = None
    value: float = 1.0
    start_gen: int = 0
    qtime: QTimeCoreState = QTimeCoreState()


@dataclass(frozen=True, slots=True)
class ToolCoreState:
    """Core per-tool execution state (DD-STA-01 §1.3)."""

    tool_id: str
    family_id: str
    running_head: str | None = None
    on_tool: tuple[str, ...] = ()
    tool_gen: int = 0
    tool_recipe: str | None = None
    busy_until_ms: int = 0
    piece_started_ms: int = 0
    piece_proc_ms: int = 0
    wakes: int = 0
    is_down: bool = False


@dataclass(frozen=True, slots=True)
class FamilyQueueState:
    """Core per-family queue & idle tool state (DD-STA-01 §1.4)."""

    family_id: str
    queue: tuple[str, ...] = ()
    depth: int = 0
    idle_tools: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class FactEntry:
    """Read-only fact entry attached from L1 cut/master data for judge <-> state wiring."""

    namespace: str
    key: Any
    value: Any


@dataclass(frozen=True, slots=True)
class SchedulingState:
    """Immutable Sans-I/O scheduling state snapshot (BD-08, DD-STA-01)."""

    clock_ms: int
    seq: int
    lots: tuple[LotCoreState, ...]
    tools: tuple[ToolCoreState, ...]
    families: tuple[FamilyQueueState, ...]
    heap: tuple[SimEvent, ...] = ()
    facts: tuple[FactEntry, ...] = ()

    def lot_by_id(self, lot_id: str) -> LotCoreState:
        for lot in self.lots:
            if lot.lot_id == lot_id:
                return lot
        raise KeyError(f"Unknown lot_id: {lot_id!r}")

    def tool_by_id(self, tool_id: str) -> ToolCoreState:
        for tool in self.tools:
            if tool.tool_id == tool_id:
                return tool
        raise KeyError(f"Unknown tool_id: {tool_id!r}")

    def family_by_id(self, family_id: str) -> FamilyQueueState:
        for fam in self.families:
            if fam.family_id == family_id:
                return fam
        raise KeyError(f"Unknown family_id: {family_id!r}")

    def get_fact(self, namespace: str, key: Any, default: Any = None) -> Any:
        """Read-only StateView adapter over core state + attached L1 cut facts."""
        for entry in self.facts:
            if entry.namespace == namespace and entry.key == key:
                return entry.value
        if namespace == "earliest_start":
            for lot in self.lots:
                if lot.lot_id == key:
                    return lot.ready_ms
        elif namespace == "m12_due_ms":
            for lot in self.lots:
                if lot.lot_id == key:
                    return lot.due_ms
        return default

    def check_invariants(self) -> None:
        """Assert all 5 state invariants from DD-STA (REQ-E-07, UT-04)."""
        lots_map = {lot.lot_id: lot for lot in self.lots}
        tools_map = {tool.tool_id: tool for tool in self.tools}

        # Invariant 1: Every lot is in exactly one valid lifecycle state with consistent pointers.
        in_transit_slots = {e.slot for e in self.heap if e.kind == EventKind.ARRIVE}
        for lot in self.lots:
            if lot.lifecycle == Lifecycle.IN_PROCESS:
                if lot.tool_id is None or lot.tool_id not in tools_map:
                    raise InvariantViolationError(
                        f"Inv1: IN_PROCESS lot {lot.lot_id} missing valid tool_id"
                    )
                if lot.lot_id not in tools_map[lot.tool_id].on_tool:
                    raise InvariantViolationError(
                        f"Inv3: lot {lot.lot_id}.tool_id={lot.tool_id} not in tool.on_tool"
                    )
            else:
                if lot.tool_id is not None:
                    raise InvariantViolationError(
                        f"Inv1: non-IN_PROCESS lot {lot.lot_id} still has tool_id={lot.tool_id}"
                    )
            if lot.lifecycle == Lifecycle.IN_TRANSIT and lot.lot_id not in in_transit_slots:
                raise InvariantViolationError(
                    f"Inv1: IN_TRANSIT lot {lot.lot_id} has no ARRIVE event in heap"
                )
            if lot.lifecycle == Lifecycle.FINISHED and lot.finished_ms is None:
                raise InvariantViolationError(
                    f"Inv1: FINISHED lot {lot.lot_id} missing finished_ms"
                )

        # Invariant 2: depth[fam] == number of waiting matching lots in queues[fam].
        for fam in self.families:
            waiting_count = sum(
                1
                for lid in fam.queue
                if lid in lots_map
                and lots_map[lid].lifecycle == Lifecycle.WAITING
                and lots_map[lid].family_id == fam.family_id
            )
            if fam.depth != waiting_count:
                raise InvariantViolationError(
                    f"Inv2: family {fam.family_id} depth={fam.depth} != waiting={waiting_count}"
                )

        # Invariant 3: running_head is not None <=> on_tool non-empty; lot_tool <-> on_tool inverse.
        for tool in self.tools:
            if (tool.running_head is not None) != bool(tool.on_tool):
                raise InvariantViolationError(
                    f"Inv3: tool {tool.tool_id} running_head={tool.running_head} vs on_tool={tool.on_tool}"
                )
            for lid in tool.on_tool:
                if lid not in lots_map or lots_map[lid].tool_id != tool.tool_id:
                    raise InvariantViolationError(
                        f"Inv3: tool {tool.tool_id}.on_tool has {lid} without matching lot.tool_id"
                    )

        # Invariant 4: open Q-time => deadline_ms > 0.
        for lot in self.lots:
            if lot.qtime.is_open and lot.qtime.deadline_ms <= 0:
                raise InvariantViolationError(
                    f"Inv4: lot {lot.lot_id} has open Q-time with deadline_ms={lot.qtime.deadline_ms}"
                )

        # Invariant 5: heap events are non-decreasing in moment_ms and >= clock_ms.
        for idx, ev in enumerate(self.heap):
            if ev.moment_ms < self.clock_ms:
                raise InvariantViolationError(
                    f"Inv5: event {ev} has moment_ms < clock_ms ({self.clock_ms})"
                )
            if idx > 0 and self.heap[idx - 1] > ev:
                raise InvariantViolationError(
                    f"Inv5: heap not sorted at index {idx}: {self.heap[idx - 1]} > {ev}"
                )
