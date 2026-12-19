"""Immutable ScheduleOutput contract types (scheduling.io/v2, stdlib only).

``tool_schedules`` is the what-next view. ``lot_plans`` is the where-next view.
Both are plan views for Gantt and validate, not a live dispatch service.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .common import LoadLotMember

PlanStatus = Literal["DRAFT", "ACTIVE", "SUPERSEDED", "REJECTED"]
EngineMode = Literal["rule", "hybrid_cpsat", "drl", "fallback"]
ToolEventKind = Literal["IN_PROCESS", "FROZEN", "PLANNED", "SETUP", "PM", "DOWN", "BLOCKED"]
LotEventKind = Literal["IN_PROCESS", "FROZEN", "PLANNED", "TRANSFER", "SKIPPED"]
Commitment = Literal["LOCKED", "ADVISORY", "EXECUTING"]
PRODUCTION_EVENT_KINDS: frozenset[str] = frozenset({"IN_PROCESS", "FROZEN", "PLANNED"})


@dataclass(frozen=True, slots=True)
class PlanMeta:
    """Plan header. New solver output starts as DRAFT until validate accepts it."""

    schema_version: str
    plan_id: str
    snapshot_id: str
    input_hash: str
    issued_at_ms: int
    valid_until_ms: int
    status: PlanStatus
    engine_mode: EngineMode
    parent_plan_id: str | None = None
    renew_count: int = 0
    reject_reason: str | None = None


@dataclass(frozen=True, slots=True)
class ToolScheduleEvent:
    """One occupancy block on a tool timeline (what-next)."""

    event_id: str
    event_kind: ToolEventKind
    tool_id: str
    tool_group_id: str
    starts_at_ms: int
    ends_at_ms: int
    reason_code: str
    unit_id: str | None = None
    load_id: str | None = None
    lot_members: tuple[LoadLotMember, ...] = ()
    lot_ids: tuple[str, ...] = ()
    logical_recipe_id: str | None = None
    machine_recipe_id: str | None = None
    aux_resource_ids: tuple[str, ...] = ()
    sub_lot_type: str | None = None
    batch_note: str | None = None
    insert_kind: str | None = None


@dataclass(frozen=True, slots=True)
class ToolSchedule:
    """what-next view for one tool."""

    tool_id: str
    tool_group_id: str
    events: tuple[ToolScheduleEvent, ...] = ()


@dataclass(frozen=True, slots=True)
class LotTimelineEvent:
    """One lot-route segment (where-next)."""

    lot_id: str
    step_id: str
    sequence: int
    pass_count: int
    event_kind: LotEventKind
    commitment: Commitment
    starts_at_ms: int
    ends_at_ms: int
    load_id: str | None = None
    from_location_id: str | None = None
    to_location_id: str | None = None
    target_tool_group_id: str | None = None
    target_tool_id: str | None = None
    target_unit_id: str | None = None
    transport_priority: str | None = None
    retargeted_from_tool_id: str | None = None
    is_physical_second_transport: bool = False
    second_transport_cause: str | None = None
    is_unjustified_retarget: bool = False


@dataclass(frozen=True, slots=True)
class LotPlan:
    """where-next view for one lot."""

    lot_id: str
    events: tuple[LotTimelineEvent, ...] = ()


@dataclass(frozen=True, slots=True)
class AuxReservation:
    """Auxiliary resource occupancy, exported as aux_resource_events."""

    resource_id: str
    starts_at_ms: int
    ends_at_ms: int
    load_id: str | None = None
    tool_id: str | None = None


@dataclass(frozen=True, slots=True)
class QTimeAudit:
    """Predicted Q-time slack for one open window."""

    lot_id: str
    instance_id: str
    target_step_id: str
    slack_ms: int
    status: str


@dataclass(frozen=True, slots=True)
class UnscheduledLot:
    """Lot-step instance that the plan did not place."""

    lot_id: str
    step_id: str
    pass_count: int
    reason_code: str


@dataclass(frozen=True, slots=True)
class PlanDiff:
    """Nervousness versus the previous ACTIVE plan."""

    near_window_change_ratio: float = 0.0
    horizon_change_ratio: float = 0.0
    physical_second_transport_count: int = 0
    objective_value: float | None = None


@dataclass(frozen=True, slots=True)
class PlanMetrics:
    """Expected KPI block filled after scoring, not by the solver privately."""

    completed_routes: int = 0
    on_time_pct: float | None = None
    qtime_violations: int = 0


@dataclass(frozen=True, slots=True)
class PlanProvenance:
    """Solver origin for one ScheduleOutput."""

    engine_mode: EngineMode
    seed: int
    elapsed_ms: int = 0
    fallback_reason: str | None = None
    notes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ScheduleOutput:
    """Immutable scheduling plan. Dual views must stay bijective after validate."""

    meta: PlanMeta
    tool_schedules: tuple[ToolSchedule, ...] = ()
    lot_plans: tuple[LotPlan, ...] = ()
    aux_reservations: tuple[AuxReservation, ...] = ()
    qtime_audit: tuple[QTimeAudit, ...] = ()
    unscheduled: tuple[UnscheduledLot, ...] = ()
    diff: PlanDiff = PlanDiff()
    metrics: PlanMetrics = PlanMetrics()
    provenance: PlanProvenance = PlanProvenance(engine_mode="rule", seed=0)
