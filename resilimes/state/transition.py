"""Pure Sans-I/O state transition functions (DD-STA-02..08, BD-08)."""

from __future__ import annotations

from dataclasses import replace

from resilimes.contracts.common import Lifecycle
from resilimes.judge.protocol import CandidateAction

from .events import EventKind, SimEvent
from .model import (
    FamilyQueueState,
    InvariantViolationError,
    LotCoreState,
    QTimeCoreState,
    SchedulingState,
    ToolCoreState,
)

DEFAULT_REWORK_HOLD_MS = 1_800_000  # 30 min (matches resilimes/smt/simulate.py)


def _insert_event(heap: tuple[SimEvent, ...], ev: SimEvent) -> tuple[SimEvent, ...]:
    return tuple(sorted((*heap, ev)))


def apply_action(
    state: SchedulingState,
    action: CandidateAction,
    *,
    verify_invariants: bool = True,
) -> SchedulingState:
    """Atomically apply an allowed CandidateAction to SchedulingState (DD-STA-02)."""
    tool = state.tool_by_id(action.tool_id)
    if tool.running_head is not None or tool.is_down:
        raise InvariantViolationError(f"Cannot apply action on busy/down tool {action.tool_id}")

    member_ids = tuple(m.lot_id for m in action.members)
    lots_map = {lot.lot_id: lot for lot in state.lots}
    for m in action.members:
        lot = lots_map.get(m.lot_id)
        if lot is None or lot.lifecycle != Lifecycle.WAITING:
            raise InvariantViolationError(f"Atomic apply rejected: lot {m.lot_id} is not WAITING")
        if lot.family_id != tool.family_id:
            raise InvariantViolationError(
                f"Atomic apply rejected: lot {m.lot_id} family {lot.family_id} != tool family {tool.family_id}"
            )

    new_tool_gen = tool.tool_gen + 1
    new_seq = state.seq + 1
    done_ev = SimEvent(
        moment_ms=action.ends_at_ms,
        seq=new_seq,
        kind=EventKind.DONE,
        slot=tool.tool_id,
        gen=new_tool_gen,
    )

    # Update lots (close Q-time if target reached).
    updated_lots: list[LotCoreState] = []
    member_step_map = {m.lot_id: m.step_id for m in action.members}
    for lot in state.lots:
        if lot.lot_id in member_step_map:
            new_qt = lot.qtime
            if lot.qtime.is_open and lot.qtime.target_step_id == member_step_map[lot.lot_id]:
                new_qt = QTimeCoreState(gen=lot.qtime.gen + 1)
            updated_lots.append(
                replace(
                    lot,
                    lifecycle=Lifecycle.IN_PROCESS,
                    tool_id=tool.tool_id,
                    qtime=new_qt,
                )
            )
        else:
            updated_lots.append(lot)

    # Update tool.
    updated_tools: list[ToolCoreState] = []
    for t in state.tools:
        if t.tool_id == tool.tool_id:
            updated_tools.append(
                replace(
                    t,
                    running_head=member_ids[0],
                    on_tool=member_ids,
                    tool_gen=new_tool_gen,
                    tool_recipe=action.logical_recipe_id,
                    busy_until_ms=action.ends_at_ms,
                    piece_started_ms=action.starts_at_ms,
                    piece_proc_ms=action.ends_at_ms - action.starts_at_ms,
                )
            )
        else:
            updated_tools.append(t)

    # Update family queue and idle tools.
    member_id_set = set(member_ids)
    updated_families: list[FamilyQueueState] = []
    for fam in state.families:
        if fam.family_id == tool.family_id:
            new_q = tuple(lid for lid in fam.queue if lid not in member_id_set)
            new_idle = tuple(tid for tid in fam.idle_tools if tid != tool.tool_id)
            updated_families.append(
                replace(fam, queue=new_q, depth=len(new_q), idle_tools=new_idle)
            )
        else:
            updated_families.append(fam)

    next_state = SchedulingState(
        clock_ms=max(state.clock_ms, action.starts_at_ms),
        seq=new_seq,
        lots=tuple(updated_lots),
        tools=tuple(updated_tools),
        families=tuple(updated_families),
        heap=_insert_event(state.heap, done_ev),
        facts=state.facts,
    )
    if verify_invariants:
        next_state.check_invariants()
    return next_state


def advance_until(
    state: SchedulingState,
    until_ms: int,
    *,
    rework_hold_ms: int = DEFAULT_REWORK_HOLD_MS,
    verify_invariants: bool = True,
) -> tuple[SchedulingState, tuple[SimEvent, ...]]:
    """Advance state deterministically through all events with moment_ms <= until_ms."""
    cur = state
    processed: list[SimEvent] = []

    while cur.heap and cur.heap[0].moment_ms <= until_ms:
        ev = cur.heap[0]
        remaining_heap = cur.heap[1:]
        cur = replace(cur, clock_ms=ev.moment_ms, heap=remaining_heap)
        processed.append(ev)

        if ev.kind == EventKind.DONE:
            cur = _handle_done(cur, ev)
        elif ev.kind == EventKind.ARRIVE:
            cur = _handle_arrive(cur, ev)
        elif ev.kind == EventKind.QDEADLINE:
            cur = _handle_qdeadline(cur, ev, rework_hold_ms=rework_hold_ms)
        elif ev.kind == EventKind.DOWN_START:
            cur = _handle_down_start(cur, ev, rework_hold_ms=rework_hold_ms)
        elif ev.kind == EventKind.DOWN_END:
            cur = _handle_down_end(cur, ev)
        elif ev.kind in (EventKind.TICK, EventKind.WAKE):
            # Pure state kernel records clock advancement; dispatch/tick hooks stay outside.
            pass

        if verify_invariants:
            cur.check_invariants()

    if cur.clock_ms < until_ms:
        cur = replace(cur, clock_ms=until_ms)
    return cur, tuple(processed)


def _handle_done(state: SchedulingState, ev: SimEvent) -> SchedulingState:
    tool = state.tool_by_id(ev.slot)
    if ev.gen != tool.tool_gen:
        return state  # Stale DONE event discarded (DD-STA-03).

    finished_ids = set(tool.on_tool)
    updated_lots = tuple(
        replace(lot, lifecycle=Lifecycle.FINISHED, tool_id=None, finished_ms=ev.moment_ms)
        if lot.lot_id in finished_ids
        else lot
        for lot in state.lots
    )
    updated_tools = tuple(
        replace(t, running_head=None, on_tool=(), busy_until_ms=ev.moment_ms)
        if t.tool_id == tool.tool_id
        else t
        for t in state.tools
    )
    updated_families = tuple(
        replace(
            fam,
            idle_tools=tuple(sorted((*fam.idle_tools, tool.tool_id)))
            if tool.tool_id not in fam.idle_tools and not tool.is_down
            else fam.idle_tools,
        )
        if fam.family_id == tool.family_id
        else fam
        for fam in state.families
    )
    return replace(
        state,
        lots=updated_lots,
        tools=updated_tools,
        families=updated_families,
    )


def _handle_arrive(state: SchedulingState, ev: SimEvent) -> SchedulingState:
    lot = state.lot_by_id(ev.slot)
    if lot.lifecycle == Lifecycle.FINISHED:
        return state

    updated_lots = tuple(
        replace(lot, lifecycle=Lifecycle.WAITING, ready_ms=ev.moment_ms)
        if item.lot_id == lot.lot_id
        else item
        for item in state.lots
    )
    updated_families = tuple(
        replace(
            fam,
            queue=(*fam.queue, lot.lot_id) if lot.lot_id not in fam.queue else fam.queue,
            depth=(len(fam.queue) + 1) if lot.lot_id not in fam.queue else len(fam.queue),
        )
        if fam.family_id == lot.family_id
        else fam
        for fam in state.families
    )
    return replace(state, lots=updated_lots, families=updated_families)


def _handle_qdeadline(
    state: SchedulingState,
    ev: SimEvent,
    *,
    rework_hold_ms: int,
) -> SchedulingState:
    lot = state.lot_by_id(ev.slot)
    if not lot.qtime.is_open or ev.gen != lot.qtime.gen:
        return state  # Stale QDEADLINE discarded (DD-STA-06).

    if lot.lifecycle == Lifecycle.WAITING:
        new_seq = state.seq + 1
        release_ev = SimEvent(
            moment_ms=ev.moment_ms + rework_hold_ms,
            seq=new_seq,
            kind=EventKind.ARRIVE,
            slot=lot.lot_id,
            gen=0,
        )
        updated_lots = tuple(
            replace(
                item,
                lifecycle=Lifecycle.HELD,
                ready_ms=ev.moment_ms + rework_hold_ms,
                qtime=QTimeCoreState(gen=item.qtime.gen + 1),
            )
            if item.lot_id == lot.lot_id
            else item
            for item in state.lots
        )
        updated_families = tuple(
            replace(
                fam,
                queue=tuple(lid for lid in fam.queue if lid != lot.lot_id),
                depth=len(tuple(lid for lid in fam.queue if lid != lot.lot_id)),
            )
            if fam.family_id == lot.family_id
            else fam
            for fam in state.families
        )
        return replace(
            state,
            seq=new_seq,
            lots=updated_lots,
            families=updated_families,
            heap=_insert_event(state.heap, release_ev),
        )

    # Not currently waiting -> mark pending so next ARRIVE handles expiry.
    updated_lots = tuple(
        replace(item, qtime=replace(item.qtime, pending=True))
        if item.lot_id == lot.lot_id
        else item
        for item in state.lots
    )
    return replace(state, lots=updated_lots)


def _handle_down_start(
    state: SchedulingState,
    ev: SimEvent,
    *,
    rework_hold_ms: int,
) -> SchedulingState:
    tool = state.tool_by_id(ev.slot)
    interrupted_ids = tool.on_tool
    new_seq = state.seq
    new_heap = state.heap

    # Invalidate in-flight DONE via tool_gen + 1 (DD-STA-07).
    updated_tools = tuple(
        replace(
            t,
            running_head=None,
            on_tool=(),
            tool_gen=t.tool_gen + 1,
            is_down=True,
        )
        if t.tool_id == tool.tool_id
        else t
        for t in state.tools
    )

    interrupted_set = set(interrupted_ids)
    for lid in interrupted_ids:
        new_seq += 1
        new_heap = _insert_event(
            new_heap,
            SimEvent(
                moment_ms=ev.moment_ms + rework_hold_ms,
                seq=new_seq,
                kind=EventKind.ARRIVE,
                slot=lid,
                gen=0,
            ),
        )

    updated_lots = tuple(
        replace(
            item,
            lifecycle=Lifecycle.HELD,
            tool_id=None,
            rework_count=item.rework_count + 1,
            ready_ms=ev.moment_ms + rework_hold_ms,
        )
        if item.lot_id in interrupted_set
        else item
        for item in state.lots
    )

    updated_families = tuple(
        replace(fam, idle_tools=tuple(tid for tid in fam.idle_tools if tid != tool.tool_id))
        if fam.family_id == tool.family_id
        else fam
        for fam in state.families
    )
    return replace(
        state,
        seq=new_seq,
        lots=updated_lots,
        tools=updated_tools,
        families=updated_families,
        heap=new_heap,
    )


def _handle_down_end(state: SchedulingState, ev: SimEvent) -> SchedulingState:
    tool = state.tool_by_id(ev.slot)
    updated_tools = tuple(
        replace(t, is_down=False) if t.tool_id == tool.tool_id else t for t in state.tools
    )
    updated_families = tuple(
        replace(
            fam,
            idle_tools=tuple(sorted((*fam.idle_tools, tool.tool_id)))
            if tool.tool_id not in fam.idle_tools and tool.running_head is None
            else fam.idle_tools,
        )
        if fam.family_id == tool.family_id
        else fam
        for fam in state.families
    )
    return replace(state, tools=updated_tools, families=updated_families)
