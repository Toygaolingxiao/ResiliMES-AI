"""Deterministic CutBuilder with three-way reconciliation and L2 state/table bridge."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ..constraints.mechanisms.m02_time_window import TimeWindowRecord
from ..constraints.mechanisms.m03_route_stack import PrecedenceRecord
from ..constraints.mechanisms.m09_time_lag import TimeLagWindowRecord
from ..constraints.protocol import Mechanism, SourceLayer
from ..constraints.table import (
    ConstraintRow,
    ConstraintTable,
    PackMeta,
    validate_and_build_table,
)
from ..state.events import EventKind, SimEvent
from ..state.model import (
    FactEntry,
    FamilyQueueState,
    LotCoreState,
    QTimeCoreState,
    SchedulingState,
    ToolCoreState,
)
from ..types.common import E10State, KVPair, Lifecycle, canonical_sha256
from ..types.input import (
    CutDiagnostic,
    CutMeta,
    LotCutEntry,
    ScheduleInput,
    SetupEdgeCut,
    SourceKind,
    ToolCutEntry,
)


class CutValidationError(ValueError):
    """Raised on Fatal cut errors or failed three-way reconciliation (REQ-E-04)."""


@dataclass(frozen=True, slots=True)
class CutConfig:
    """Configuration for CutBuilder validation and reconciliation."""

    horizon_ms: int = 86_400_000  # 24h
    exact_window_ms: int = 14_400_000  # 4h
    max_freshness_skew_ms: int = 60_000  # 60s max skew between upstream sources


def build_schedule_input(
    *,
    snapshot_id: str,
    source_kind: SourceKind,
    as_of_ms: int,
    tools: Sequence[ToolCutEntry],
    lots: Sequence[LotCutEntry],
    setup_edges: Sequence[SetupEdgeCut] = (),
    diagnostics: Sequence[CutDiagnostic] = (),
    config: CutConfig | None = None,
    expected_lot_count: int | None = None,
    expected_total_wafers: int | None = None,
    source_timestamps_ms: Sequence[int] = (),
) -> ScheduleInput:
    """Validate, reconcile (count / wafer-sum / freshness), and hash a ScheduleInput."""
    cfg = config or CutConfig()
    if as_of_ms < 0:
        raise CutValidationError(f"ERR_CUT_INVALID_TIMESTAMP: as_of_ms={as_of_ms} < 0")
    if cfg.horizon_ms <= 0:
        raise CutValidationError(f"ERR_CUT_INVALID_TIMESTAMP: horizon_ms={cfg.horizon_ms} <= 0")

    # Freshness reconciliation (SCHED-MA §1.5).
    for ts in source_timestamps_ms:
        if abs(ts - as_of_ms) > cfg.max_freshness_skew_ms:
            raise CutValidationError(
                f"ERR_CUT_FRESHNESS_SKEW: source_ts={ts} deviates from as_of_ms={as_of_ms} "
                f"by more than {cfg.max_freshness_skew_ms} ms"
            )

    # Tool duplicate PK & interval checks.
    seen_tools: set[str] = set()
    families: set[str] = set()
    for tool in tools:
        if tool.tool_id in seen_tools:
            raise CutValidationError(f"ERR_CUT_DUPLICATE_PK: duplicate tool_id {tool.tool_id!r}")
        seen_tools.add(tool.tool_id)
        families.add(tool.family_id)
        for win in tool.unavailable_windows:
            if win.starts_at_ms >= win.ends_at_ms:
                raise CutValidationError(
                    f"ERR_CUT_INVALID_TIMESTAMP: tool {tool.tool_id} window {win.instance_id} "
                    f"has starts_at_ms={win.starts_at_ms} >= ends_at_ms={win.ends_at_ms}"
                )

    # Lot duplicate PK, FK, and wafer checks.
    seen_lots: set[str] = set()
    total_wafers = 0
    for lot in lots:
        if lot.lot_id in seen_lots:
            raise CutValidationError(f"ERR_CUT_DUPLICATE_PK: duplicate lot_id {lot.lot_id!r}")
        seen_lots.add(lot.lot_id)
        if lot.wafer_count < 1:
            raise CutValidationError(f"ERR_CUT_INVALID_WAFER: lot {lot.lot_id} wafer_count < 1")
        total_wafers += lot.wafer_count
        if lot.family_id not in families:
            raise CutValidationError(
                f"ERR_CUT_UNKNOWN_GROUP_REF: lot {lot.lot_id} references unknown family "
                f"{lot.family_id!r}"
            )
        for tid in lot.candidate_tool_ids:
            if tid not in seen_tools:
                raise CutValidationError(
                    f"ERR_CUT_UNKNOWN_TOOL_REF: lot {lot.lot_id} candidate tool {tid!r} missing"
                )

    # Count and wafer-sum reconciliation (SCHED-MA §1.5).
    if expected_lot_count is not None and len(lots) != expected_lot_count:
        raise CutValidationError(
            f"ERR_CUT_RECONCILE_COUNT: expected {expected_lot_count} lots, got {len(lots)}"
        )
    if expected_total_wafers is not None and total_wafers != expected_total_wafers:
        raise CutValidationError(
            f"ERR_CUT_RECONCILE_WAFERS: expected {expected_total_wafers} wafers, got {total_wafers}"
        )

    sorted_tools = tuple(sorted(tools, key=lambda t: t.tool_id))
    sorted_lots = tuple(sorted(lots, key=lambda item: item.lot_id))
    sorted_setups = tuple(
        sorted(setup_edges, key=lambda e: (e.family_id, e.from_recipe_id, e.to_recipe_id))
    )
    sorted_diags = tuple(diagnostics)

    hash_payload = {
        "schema_version": "scheduling.io/v2",
        "snapshot_id": snapshot_id,
        "source_kind": source_kind,
        "as_of_ms": as_of_ms,
        "horizon_ms": cfg.horizon_ms,
        "tools": sorted_tools,
        "lots": sorted_lots,
        "setup_edges": sorted_setups,
    }
    input_hash = canonical_sha256(hash_payload)

    meta = CutMeta(
        schema_version="scheduling.io/v2",
        snapshot_id=snapshot_id,
        source_kind=source_kind,
        as_of_ms=as_of_ms,
        horizon_ms=cfg.horizon_ms,
        exact_window_ms=cfg.exact_window_ms,
        lot_count=len(sorted_lots),
        tool_count=len(sorted_tools),
        family_count=len(families),
        total_wafers=total_wafers,
        input_hash=input_hash,
    )
    return ScheduleInput(
        meta=meta,
        tools=sorted_tools,
        lots=sorted_lots,
        setup_edges=sorted_setups,
        diagnostics=sorted_diags,
    )


def build_initial_state_and_table(
    inp: ScheduleInput,
    *,
    pack_id: str = "default-wave1-v1",
) -> tuple[SchedulingState, ConstraintTable]:
    """Build a wired L2 SchedulingState (with full FactEntry surface) and ConstraintTable."""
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

        # L1-resolved candidate list (REQ-F-27) + precedence + explicit M09 windows (empty () if none).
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

    rows = (
        ConstraintRow(
            id="m02.lot_ready",
            mechanism=Mechanism.M02_TIME_WINDOW,
            name="Lot earliest ready bound",
            source_layer=SourceLayer.STANDARD,
            hardness="hard",
            enabled=True,
            params=(
                KVPair("semantics", "earliest_start"),
                KVPair("earliest_key", "earliest_start"),
            ),
        ),
        ConstraintRow(
            id="m02.pm_no_overlap",
            mechanism=Mechanism.M02_TIME_WINDOW,
            name="Planned maintenance no-overlap",
            source_layer=SourceLayer.STANDARD,
            hardness="hard",
            enabled=True,
            params=(
                KVPair("semantics", "no_overlap_window"),
                KVPair("window_source_key", "pm"),
            ),
        ),
        ConstraintRow(
            id="m03.route_precedence",
            mechanism=Mechanism.M03_ROUTE_STACK,
            name="Route precedence and flow stack",
            source_layer=SourceLayer.STANDARD,
            hardness="hard",
            enabled=True,
        ),
        ConstraintRow(
            id="m09.qtime_max",
            mechanism=Mechanism.M09_TIME_LAG,
            name="Maximum time-lag window",
            source_layer=SourceLayer.SEMI_GENERIC,
            hardness="hard",
            enabled=True,
            params=(KVPair("direction", "max"), KVPair("window_source_key", "m09_windows")),
        ),
        ConstraintRow(
            id="m12.due_tardiness",
            mechanism=Mechanism.M12_SOFT_PRIORITY,
            name="Order due tardiness penalty",
            source_layer=SourceLayer.STANDARD,
            hardness="soft",
            enabled=True,
            params=(KVPair("weight", 1.0), KVPair("penalty_kind", "tardiness")),
        ),
    )
    table = validate_and_build_table(rows, PackMeta(pack_id=pack_id, source=inp.meta.source_kind))
    return state, table
