"""Hydrate SchedulingState from a ScheduleInput cut.

CutBuilder stops at ScheduleInput. State owns the L2 hydrate, including the
fact surface that judge mechanisms look up.
"""

from __future__ import annotations

from resilimes.contracts.common import E10State, Lifecycle
from resilimes.contracts.input import ScheduleInput
from resilimes.judge.mechanisms.m02_time_window import TimeWindowRecord
from resilimes.judge.mechanisms.m03_route_stack import PrecedenceRecord
from resilimes.judge.mechanisms.m09_time_lag import TimeLagWindowRecord
from resilimes.state.events import EventKind, SimEvent
from resilimes.state.model import (
    FactEntry,
    FamilyQueueState,
    LotCoreState,
    QTimeCoreState,
    SchedulingState,
    ToolCoreState,
)


def hydrate_from_cut(inp: ScheduleInput) -> SchedulingState:
    """Build a wired SchedulingState, including the FactEntry surface, from a cut."""
    fam_queues: dict[str, list[str]] = {}
    fam_idle: dict[str, list[str]] = {}
    facts: list[FactEntry] = []

    tools_core: list[ToolCoreState] = []
    for tool in inp.tools:
        fam_queues.setdefault(tool.family_id, [])
        fam_idle.setdefault(tool.family_id, [])
        is_down = tool.e10_state in (E10State.UDT, E10State.ENG, E10State.NST)
        tools_core.append(
            ToolCoreState(
                tool_id=tool.tool_id,
                family_id=tool.family_id,
                is_down=is_down,
            )
        )
        if not is_down:
            fam_idle[tool.family_id].append(tool.tool_id)
        pm_wins = tuple(
            TimeWindowRecord(
                instance_id=w.instance_id,
                starts_at_ms=w.starts_at_ms,
                ends_at_ms=w.ends_at_ms,
            )
            for w in tool.unavailable_windows
            if w.kind == "pm"
        )
        facts.append(FactEntry("pm", tool.tool_id, pm_wins))

    lots_core: list[LotCoreState] = []
    heap_events: list[SimEvent] = []
    seq = 0

    for lot in inp.lots:
        qt_core = QTimeCoreState()
        if lot.open_qtime_windows:
            first_qt = lot.open_qtime_windows[0]
            deadline = first_qt.opened_at_ms + first_qt.limit_ms
            qt_core = QTimeCoreState(
                target_step_id=first_qt.target_step_id,
                origin_step_id=first_qt.origin_step_id,
                deadline_ms=deadline,
                limit_ms=first_qt.limit_ms,
                inherited=first_qt.inherited,
                gen=1,
            )
            seq += 1
            heap_events.append(
                SimEvent(
                    moment_ms=max(inp.meta.as_of_ms, deadline),
                    seq=seq,
                    kind=EventKind.QDEADLINE,
                    slot=lot.lot_id,
                    gen=1,
                )
            )

        lots_core.append(
            LotCoreState(
                lot_id=lot.lot_id,
                family_id=lot.family_id,
                step_id=lot.step_id,
                sequence=lot.sequence,
                lifecycle=lot.lifecycle,
                ready_ms=lot.earliest_ready_at_ms,
                entry_ms=inp.meta.as_of_ms,
                due_ms=lot.due_at_ms,
                value=lot.value,
                qtime=qt_core,
            )
        )
        if lot.lifecycle == Lifecycle.WAITING:
            fam_queues[lot.family_id].append(lot.lot_id)

        facts.append(
            FactEntry("m01_allow_tools", f"{lot.lot_id}:{lot.step_id}", lot.candidate_tool_ids)
        )
        facts.append(
            FactEntry(
                "m03_precedence",
                lot.lot_id,
                PrecedenceRecord(prev_end_ms=inp.meta.as_of_ms, transfer_ms=0),
            )
        )
        qt_records = tuple(
            TimeLagWindowRecord(
                instance_id=w.instance_id,
                target_step_id=w.target_step_id,
                opened_at_ms=w.opened_at_ms,
                limit_ms=w.limit_ms,
                anchor_mode=w.anchor_mode,
            )
            for w in lot.open_qtime_windows
        )
        facts.append(FactEntry("m09_windows", lot.lot_id, qt_records))

    families_core = tuple(
        FamilyQueueState(
            family_id=fid,
            queue=tuple(fam_queues[fid]),
            depth=len(fam_queues[fid]),
            idle_tools=tuple(sorted(fam_idle[fid])),
        )
        for fid in sorted(fam_queues)
    )

    state = SchedulingState(
        clock_ms=inp.meta.as_of_ms,
        seq=seq,
        lots=tuple(lots_core),
        tools=tuple(tools_core),
        families=families_core,
        heap=tuple(sorted(heap_events)),
        facts=tuple(facts),
    )
    state.check_invariants()
    return state
