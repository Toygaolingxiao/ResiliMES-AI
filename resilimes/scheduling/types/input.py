"""Immutable ScheduleInput contract types (L0, scheduling.io/v2, stdlib only)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .common import E10State, Lifecycle

SourceKind = Literal["mes_live", "smt2020_synthetic", "sample_synthetic", "replay"]
DiagnosticLevel = Literal["warning", "exclusion", "fatal"]


@dataclass(frozen=True, slots=True)
class UnavailableWindowCut:
    """Half-open tool unavailability interval [starts_at_ms, ends_at_ms)."""

    instance_id: str
    starts_at_ms: int
    ends_at_ms: int
    kind: Literal["pm", "udt", "eng", "nst"] = "pm"
    semantics_flag: Literal["no_overlap_window", "no_start_in_window"] = "no_overlap_window"


@dataclass(frozen=True, slots=True)
class OpenQTimeCut:
    """Active open Q-time window attached to a lot at snapshot time."""

    instance_id: str
    origin_step_id: str
    target_step_id: str
    opened_at_ms: int
    limit_ms: int
    inherited: bool = False
    anchor_mode: str = "END_TO_START"


@dataclass(frozen=True, slots=True)
class ToolCutEntry:
    """Per-tool dynamic cut state for scheduling."""

    tool_id: str
    family_id: str
    area_id: str
    e10_state: E10State = E10State.SBY
    unavailable_windows: tuple[UnavailableWindowCut, ...] = ()


@dataclass(frozen=True, slots=True)
class LotCutEntry:
    """Per-lot dynamic cut state including L1-resolved candidate tool list (REQ-F-27)."""

    lot_id: str
    product_id: str
    route_id: str
    family_id: str
    step_id: str
    sequence: int
    logical_recipe_id: str
    wafer_count: int
    lifecycle: Lifecycle
    earliest_ready_at_ms: int
    due_at_ms: int | None
    value: float
    order_class: str
    priority_tier: int
    candidate_tool_ids: tuple[str, ...]
    process_time_ms: int
    batch_min_lots: int = 1
    batch_max_lots: int = 1
    open_qtime_windows: tuple[OpenQTimeCut, ...] = ()


@dataclass(frozen=True, slots=True)
class SetupEdgeCut:
    """Family-level sequence-dependent setup edge in int64 milliseconds."""

    family_id: str
    from_recipe_id: str
    to_recipe_id: str
    setup_ms: int


@dataclass(frozen=True, slots=True)
class CutDiagnostic:
    """Three-level cut diagnostic entry (warning / exclusion / fatal)."""

    level: DiagnosticLevel
    code: str
    entity_id: str
    detail: str


@dataclass(frozen=True, slots=True)
class CutMeta:
    """Immutable metadata and reconciliation counters for a ScheduleInput snapshot."""

    schema_version: str
    snapshot_id: str
    source_kind: SourceKind
    as_of_ms: int
    horizon_ms: int
    exact_window_ms: int
    lot_count: int
    tool_count: int
    family_count: int
    total_wafers: int
    input_hash: str


@dataclass(frozen=True, slots=True)
class ScheduleInput:
    """Immutable scheduling input snapshot produced by L1 dataplat / CutBuilder."""

    meta: CutMeta
    tools: tuple[ToolCutEntry, ...]
    lots: tuple[LotCutEntry, ...]
    setup_edges: tuple[SetupEdgeCut, ...] = ()
    diagnostics: tuple[CutDiagnostic, ...] = ()
