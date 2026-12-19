"""Indexed O(1)/O(log E) Sans-I/O state workspace for full-fab 48h runs (BD-04, BD-08).

Avoids O(N) per-step tuple copying across 2,156 lots and 1,313 tools while preserving
exact bit-for-bit parity with the pure immutable ``SchedulingState`` boundary.
"""

from __future__ import annotations

import heapq
from dataclasses import replace
from typing import Any

from resilimes.contracts.common import Lifecycle
from resilimes.judge.protocol import CandidateAction

from .events import EventKind, SimEvent
from .model import (
    FactEntry,
    FamilyQueueState,
    InvariantViolationError,
    LotCoreState,
    QTimeCoreState,
    SchedulingState,
    ToolCoreState,
)
from .transition import DEFAULT_REWORK_HOLD_MS


class StateWorkspace:
    """Fast indexed Sans-I/O state workspace backed by heapq and O(1) ID maps."""

    __slots__ = (
        "_clock_ms",
        "_fact_entries",
        "_facts",
        "_fam_idle",
        "_fam_order",
        "_fam_queues",
        "_heap",
        "_lot_order",
        "_lots",
        "_seq",
        "_tool_order",
        "_tools",
    )

    def __init__(self, initial: SchedulingState) -> None:
        self._clock_ms = initial.clock_ms
        self._seq = initial.seq
        self._lot_order = tuple(lot.lot_id for lot in initial.lots)
        self._lots: dict[str, LotCoreState] = {lot.lot_id: lot for lot in initial.lots}
        self._tool_order = tuple(tool.tool_id for tool in initial.tools)
        self._tools: dict[str, ToolCoreState] = {tool.tool_id: tool for tool in initial.tools}
        self._fam_order = tuple(fam.family_id for fam in initial.families)
        self._fam_queues: dict[str, list[str]] = {
            fam.family_id: list(fam.queue) for fam in initial.families
        }
        self._fam_idle: dict[str, list[str]] = {
            fam.family_id: list(fam.idle_tools) for fam in initial.families
        }
        self._heap: list[SimEvent] = list(initial.heap)
        heapq.heapify(self._heap)
        self._fact_entries: tuple[FactEntry, ...] = initial.facts
        self._facts: dict[tuple[str, Any], Any] = {
            (e.namespace, e.key): e.value for e in initial.facts
        }

    @classmethod
    def from_state(cls, state: SchedulingState) -> StateWorkspace:
        return cls(state)

    @property
    def clock_ms(self) -> int:
        return self._clock_ms

    def get_fact(self, namespace: str, key: Any, default: Any = None) -> Any:
        """O(1) read-only StateView interface over attached L1 facts and core state."""
        lookup_key = (namespace, key)
        if lookup_key in self._facts:
            return self._facts[lookup_key]
        if namespace == "earliest_start":
            lot = self._lots.get(key)
            return lot.ready_ms if lot is not None else default
        if namespace == "m12_due_ms":
            lot = self._lots.get(key)
            return lot.due_ms if lot is not None else default
        return default

    def lot(self, lot_id: str) -> LotCoreState:
        return self._lots[lot_id]

    def tool(self, tool_id: str) -> ToolCoreState:
        return self._tools[tool_id]

    def push_event(self, ev: SimEvent) -> None:
        if ev.seq > self._seq:
            self._seq = ev.seq
        heapq.heappush(self._heap, ev)

    def apply(self, action: CandidateAction) -> None:
        """O(k + log E) atomic batch apply matching transition.apply_action bit-for-bit."""
        tool = self._tools[action.tool_id]
        if tool.running_head is not None or tool.is_down:
            raise InvariantViolationError(f"Cannot apply action on busy/down tool {action.tool_id}")

        member_ids = tuple(m.lot_id for m in action.members)
        for m in action.members:
            lot = self._lots.get(m.lot_id)
            if lot is None or lot.lifecycle != Lifecycle.WAITING:
                raise InvariantViolationError(
                    f"Atomic apply rejected: lot {m.lot_id} is not WAITING"
                )
            if lot.family_id != tool.family_id:
                raise InvariantViolationError(
                    f"Atomic apply rejected: lot {m.lot_id} family {lot.family_id} != "
                    f"tool family {tool.family_id}"
                )

        new_tool_gen = tool.tool_gen + 1
        self._seq += 1
        done_ev = SimEvent(
            moment_ms=action.ends_at_ms,
            seq=self._seq,
            kind=EventKind.DONE,
            slot=tool.tool_id,
            gen=new_tool_gen,
        )

        for m in action.members:
            lot = self._lots[m.lot_id]
            new_qt = lot.qtime
            if lot.qtime.is_open and lot.qtime.target_step_id == m.step_id:
                new_qt = QTimeCoreState(gen=lot.qtime.gen + 1)
            self._lots[m.lot_id] = replace(
                lot,
                lifecycle=Lifecycle.IN_PROCESS,
                tool_id=tool.tool_id,
                qtime=new_qt,
            )

        self._tools[tool.tool_id] = replace(
            tool,
            running_head=member_ids[0],
            on_tool=member_ids,
            tool_gen=new_tool_gen,
            tool_recipe=action.logical_recipe_id,
            busy_until_ms=action.ends_at_ms,
            piece_started_ms=action.starts_at_ms,
            piece_proc_ms=action.ends_at_ms - action.starts_at_ms,
        )

        member_set = set(member_ids)
        self._fam_queues[tool.family_id] = [
            lid for lid in self._fam_queues[tool.family_id] if lid not in member_set
        ]
        idle = self._fam_idle[tool.family_id]
        if tool.tool_id in idle:
            idle.remove(tool.tool_id)

        if action.starts_at_ms > self._clock_ms:
            self._clock_ms = action.starts_at_ms
        heapq.heappush(self._heap, done_ev)

    def advance_until(
        self,
        until_ms: int,
        *,
        rework_hold_ms: int = DEFAULT_REWORK_HOLD_MS,
    ) -> tuple[SimEvent, ...]:
        """Advance workspace through all events with moment_ms <= until_ms."""
        processed: list[SimEvent] = []
        while self._heap and self._heap[0].moment_ms <= until_ms:
            ev = heapq.heappop(self._heap)
            self._clock_ms = ev.moment_ms
            processed.append(ev)

            if ev.kind == EventKind.DONE:
                self._handle_done(ev)
            elif ev.kind == EventKind.ARRIVE:
                self._handle_arrive(ev)
            elif ev.kind == EventKind.QDEADLINE:
                self._handle_qdeadline(ev, rework_hold_ms=rework_hold_ms)
            elif ev.kind == EventKind.DOWN_START:
                self._handle_down_start(ev, rework_hold_ms=rework_hold_ms)
            elif ev.kind == EventKind.DOWN_END:
                self._handle_down_end(ev)

        if self._clock_ms < until_ms:
            self._clock_ms = until_ms
        return tuple(processed)

    def to_state(self, *, verify_invariants: bool = True) -> SchedulingState:
        """Export immutable SchedulingState snapshot (BD-08)."""
        state = SchedulingState(
            clock_ms=self._clock_ms,
            seq=self._seq,
            lots=tuple(self._lots[lid] for lid in self._lot_order),
            tools=tuple(self._tools[tid] for tid in self._tool_order),
            families=tuple(
                FamilyQueueState(
                    family_id=fid,
                    queue=tuple(self._fam_queues[fid]),
                    depth=len(self._fam_queues[fid]),
                    idle_tools=tuple(self._fam_idle[fid]),
                )
                for fid in self._fam_order
            ),
            heap=tuple(sorted(self._heap)),
            facts=self._fact_entries,
        )
        if verify_invariants:
            state.check_invariants()
        return state

    def _handle_done(self, ev: SimEvent) -> None:
        tool = self._tools[ev.slot]
        if ev.gen != tool.tool_gen:
            return
        for lid in tool.on_tool:
            lot = self._lots[lid]
            self._lots[lid] = replace(
                lot, lifecycle=Lifecycle.FINISHED, tool_id=None, finished_ms=ev.moment_ms
            )
        self._tools[tool.tool_id] = replace(
            tool, running_head=None, on_tool=(), busy_until_ms=ev.moment_ms
        )
        idle = self._fam_idle[tool.family_id]
        if not tool.is_down and tool.tool_id not in idle:
            idle.append(tool.tool_id)
            idle.sort()

    def _handle_arrive(self, ev: SimEvent) -> None:
        lot = self._lots[ev.slot]
        if lot.lifecycle == Lifecycle.FINISHED:
            return
        self._lots[lot.lot_id] = replace(lot, lifecycle=Lifecycle.WAITING, ready_ms=ev.moment_ms)
        q = self._fam_queues[lot.family_id]
        if lot.lot_id not in q:
            q.append(lot.lot_id)

    def _handle_qdeadline(self, ev: SimEvent, *, rework_hold_ms: int) -> None:
        lot = self._lots[ev.slot]
        if not lot.qtime.is_open or ev.gen != lot.qtime.gen:
            return
        if lot.lifecycle == Lifecycle.WAITING:
            self._seq += 1
            release_ev = SimEvent(
                moment_ms=ev.moment_ms + rework_hold_ms,
                seq=self._seq,
                kind=EventKind.ARRIVE,
                slot=lot.lot_id,
                gen=0,
            )
            self._lots[lot.lot_id] = replace(
                lot,
                lifecycle=Lifecycle.HELD,
                ready_ms=ev.moment_ms + rework_hold_ms,
                qtime=QTimeCoreState(gen=lot.qtime.gen + 1),
            )
            q = self._fam_queues[lot.family_id]
            if lot.lot_id in q:
                q.remove(lot.lot_id)
            heapq.heappush(self._heap, release_ev)
        else:
            self._lots[lot.lot_id] = replace(lot, qtime=replace(lot.qtime, pending=True))

    def _handle_down_start(self, ev: SimEvent, *, rework_hold_ms: int) -> None:
        tool = self._tools[ev.slot]
        interrupted = tool.on_tool
        self._tools[tool.tool_id] = replace(
            tool,
            running_head=None,
            on_tool=(),
            tool_gen=tool.tool_gen + 1,
            is_down=True,
        )
        for lid in interrupted:
            self._seq += 1
            heapq.heappush(
                self._heap,
                SimEvent(
                    moment_ms=ev.moment_ms + rework_hold_ms,
                    seq=self._seq,
                    kind=EventKind.ARRIVE,
                    slot=lid,
                    gen=0,
                ),
            )
            lot = self._lots[lid]
            self._lots[lid] = replace(
                lot,
                lifecycle=Lifecycle.HELD,
                tool_id=None,
                rework_count=lot.rework_count + 1,
                ready_ms=ev.moment_ms + rework_hold_ms,
            )
        idle = self._fam_idle[tool.family_id]
        if tool.tool_id in idle:
            idle.remove(tool.tool_id)

    def _handle_down_end(self, ev: SimEvent) -> None:
        tool = self._tools[ev.slot]
        self._tools[tool.tool_id] = replace(tool, is_down=False)
        idle = self._fam_idle[tool.family_id]
        if tool.running_head is None and tool.tool_id not in idle:
            idle.append(tool.tool_id)
            idle.sort()
