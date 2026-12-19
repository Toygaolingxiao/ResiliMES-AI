"""Deterministic snapshot / restore / hash for SchedulingState (REQ-F-23, UT-05)."""

from __future__ import annotations

import json

from resilimes.contracts.common import Lifecycle, canonical_json, canonical_sha256

from .events import EventKind, SimEvent
from .model import (
    FamilyQueueState,
    LotCoreState,
    QTimeCoreState,
    SchedulingState,
    ToolCoreState,
)


def state_hash(state: SchedulingState) -> str:
    """Compute canonical SHA-256 hash of a SchedulingState."""
    return canonical_sha256(state)


def snapshot_state(state: SchedulingState) -> bytes:
    """Serialize SchedulingState to deterministic UTF-8 canonical JSON bytes."""
    return canonical_json(state).encode("utf-8")


def restore_state(blob: bytes) -> SchedulingState:
    """Restore SchedulingState from snapshot bytes and verify invariants."""
    data = json.loads(blob.decode("utf-8"))
    lots = tuple(
        LotCoreState(
            lot_id=item["lot_id"],
            family_id=item["family_id"],
            step_id=item["step_id"],
            sequence=item["sequence"],
            lifecycle=Lifecycle(item["lifecycle"]),
            ready_ms=item["ready_ms"],
            entry_ms=item["entry_ms"],
            tool_id=item["tool_id"],
            dedicate_tool_id=item["dedicate_tool_id"],
            rework_count=item["rework_count"],
            finished_ms=item["finished_ms"],
            due_ms=item["due_ms"],
            value=item["value"],
            start_gen=item["start_gen"],
            qtime=QTimeCoreState(
                target_step_id=item["qtime"]["target_step_id"],
                origin_step_id=item["qtime"]["origin_step_id"],
                deadline_ms=item["qtime"]["deadline_ms"],
                limit_ms=item["qtime"]["limit_ms"],
                inherited=item["qtime"]["inherited"],
                gen=item["qtime"]["gen"],
                pending=item["qtime"]["pending"],
            ),
        )
        for item in data["lots"]
    )
    tools = tuple(
        ToolCoreState(
            tool_id=item["tool_id"],
            family_id=item["family_id"],
            running_head=item["running_head"],
            on_tool=tuple(item["on_tool"]),
            tool_gen=item["tool_gen"],
            tool_recipe=item["tool_recipe"],
            busy_until_ms=item["busy_until_ms"],
            piece_started_ms=item["piece_started_ms"],
            piece_proc_ms=item["piece_proc_ms"],
            wakes=item["wakes"],
            is_down=item["is_down"],
        )
        for item in data["tools"]
    )
    families = tuple(
        FamilyQueueState(
            family_id=item["family_id"],
            queue=tuple(item["queue"]),
            depth=item["depth"],
            idle_tools=tuple(item["idle_tools"]),
        )
        for item in data["families"]
    )
    heap = tuple(
        SimEvent(
            moment_ms=item["moment_ms"],
            seq=item["seq"],
            kind=EventKind(item["kind"]),
            slot=item["slot"],
            gen=item["gen"],
        )
        for item in data["heap"]
    )
    restored = SchedulingState(
        clock_ms=data["clock_ms"],
        seq=data["seq"],
        lots=lots,
        tools=tools,
        families=families,
        heap=heap,
    )
    restored.check_invariants()
    return restored
