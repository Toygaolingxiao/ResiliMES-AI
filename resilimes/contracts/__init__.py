"""Runtime and persist contracts: types, hashes, and unique time conversion.

Stdlib only. No judge, schedule, dataplat, or simulator imports.
"""

from __future__ import annotations

from .common import (
    E10State,
    KVPair,
    Lifecycle,
    LoadLotMember,
    LockedLotTarget,
    canonical_json,
    canonical_sha256,
)
from .input import (
    CutDiagnostic,
    CutMeta,
    LotCutEntry,
    OpenQTimeCut,
    ScheduleInput,
    SetupEdgeCut,
    SourceKind,
    ToolCutEntry,
    UnavailableWindowCut,
)
from .output import (
    AuxReservation,
    LotPlan,
    LotTimelineEvent,
    PlanDiff,
    PlanMeta,
    PlanMetrics,
    PlanProvenance,
    QTimeAudit,
    ScheduleOutput,
    ToolSchedule,
    ToolScheduleEvent,
    UnscheduledLot,
)
from .timebase import (
    duration_s_to_ms,
    ms_to_duration_s,
    ms_to_sec,
    ms_to_us,
    sec_to_ms,
    us_to_ms,
)

__all__ = [
    "AuxReservation",
    "CutDiagnostic",
    "CutMeta",
    "E10State",
    "KVPair",
    "Lifecycle",
    "LoadLotMember",
    "LockedLotTarget",
    "LotCutEntry",
    "LotPlan",
    "LotTimelineEvent",
    "OpenQTimeCut",
    "PlanDiff",
    "PlanMeta",
    "PlanMetrics",
    "PlanProvenance",
    "QTimeAudit",
    "ScheduleInput",
    "ScheduleOutput",
    "SetupEdgeCut",
    "SourceKind",
    "ToolCutEntry",
    "ToolSchedule",
    "ToolScheduleEvent",
    "UnavailableWindowCut",
    "UnscheduledLot",
    "canonical_json",
    "canonical_sha256",
    "duration_s_to_ms",
    "ms_to_duration_s",
    "ms_to_sec",
    "ms_to_us",
    "sec_to_ms",
    "us_to_ms",
]
