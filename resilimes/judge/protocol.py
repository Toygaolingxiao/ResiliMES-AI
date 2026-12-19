"""Constraint judgement protocol: three-valued feasibility, evidence, and masks."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Literal, Protocol

from resilimes.contracts.common import LoadLotMember

FeasibilityValue = Literal["allowed", "denied", "unknown"]


class Mechanism(StrEnum):
    """Twelve canonical constraint mechanisms (CONSTRAINT_MECHANISMS.md §2)."""

    M01_ELIGIBILITY = "M01_ELIGIBILITY"
    M02_TIME_WINDOW = "M02_TIME_WINDOW"
    M03_ROUTE_STACK = "M03_ROUTE_STACK"
    M04_CUMULATIVE = "M04_CUMULATIVE"
    M05_TOOL_STATE = "M05_TOOL_STATE"
    M06_INSTRUCTION = "M06_INSTRUCTION"
    M07_DEDICATION = "M07_DEDICATION"
    M08_SYNC = "M08_SYNC"
    M09_TIME_LAG = "M09_TIME_LAG"
    M10_AUX_RESOURCE = "M10_AUX_RESOURCE"
    M11_TRANSFER = "M11_TRANSFER"
    M12_SOFT_PRIORITY = "M12_SOFT_PRIORITY"


class SourceLayer(StrEnum):
    """Origin layer of a constraint row (never exposes site fingerprints)."""

    STANDARD = "STANDARD"
    SEMI_GENERIC = "SEMI_GENERIC"
    SITE_CONFIG = "SITE_CONFIG"


@dataclass(frozen=True, slots=True)
class CandidateAction:
    """Candidate scheduling/dispatch action for single-lot or cross-step batch Load."""

    members: tuple[LoadLotMember, ...]
    tool_id: str
    unit_id: str | None
    logical_recipe_id: str
    starts_at_ms: int
    ends_at_ms: int
    family_id: str = ""
    area_id: str = ""
    fab_id: str = ""
    product_ids: tuple[str, ...] = ()
    route_ids: tuple[str, ...] = ()
    machine_recipe_id: str | None = None
    process_def_id: str | None = None
    sub_lot_type: str = "PROD"

    def __post_init__(self) -> None:
        if not self.members:
            raise ValueError("CandidateAction.members must be non-empty")
        if not self.tool_id:
            raise ValueError("CandidateAction.tool_id must be non-empty")
        if self.starts_at_ms < 0:
            raise ValueError("starts_at_ms must be >= 0")
        if self.ends_at_ms <= self.starts_at_ms:
            raise ValueError("ends_at_ms must be > starts_at_ms")


@dataclass(frozen=True, slots=True)
class Evidence:
    """Structured blocking or unknown evidence for one evaluated constraint row."""

    row_id: str
    mechanism: Mechanism
    verdict: Literal["denied", "unknown"]
    instance_id: str | None
    expected: str
    actual: str
    legacy_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SoftPenalty:
    """Soft objective penalty emitted by M12 rows (never enters hard feasibility mask)."""

    row_id: str
    name: str
    weight: float
    deviation: float

    @property
    def weighted_cost(self) -> float:
        return self.weight * self.deviation


@dataclass(frozen=True, slots=True)
class Verdict:
    """Three-valued feasibility judgement with full evidence and soft penalties."""

    value: FeasibilityValue
    evidence: tuple[Evidence, ...] = ()
    soft_penalties: tuple[SoftPenalty, ...] = ()


@dataclass(frozen=True, slots=True)
class MaskResult:
    """Two-dimensional RL/solver feasibility mask separating denied vs unknown."""

    allowed: tuple[bool, ...]
    denied: tuple[bool, ...]
    unknown: tuple[bool, ...]
    verdicts: tuple[Verdict, ...]


class StateView(Protocol):
    """Read-only state interface consumed by mechanism checkers (BD-06)."""

    @property
    def clock_ms(self) -> int: ...

    def get_fact(self, namespace: str, key: Any, default: Any = None) -> Any: ...


class ConstraintEngine(Protocol):
    """Unified constraint engine interface shared by rule, CP-SAT, RL, and validator."""

    def check(
        self,
        action: CandidateAction,
        state: StateView,
        *,
        short_circuit: bool = False,
    ) -> Verdict: ...

    def mask(
        self,
        actions: Sequence[CandidateAction],
        state: StateView,
    ) -> MaskResult: ...
