"""Constraint table, three-valued judgement protocol, and mechanism registry."""

from __future__ import annotations

from .defaults import default_constraint_table
from .protocol import (
    CandidateAction,
    ConstraintEngine,
    Evidence,
    FeasibilityValue,
    MaskResult,
    Mechanism,
    SoftPenalty,
    SourceLayer,
    StateView,
    Verdict,
)
from .registry import ConstraintRegistry
from .table import (
    ConstraintRow,
    ConstraintTable,
    ConstraintTableError,
    MasterRefSet,
    PackMeta,
    Scope,
    validate_and_build_table,
)

__all__ = [
    "CandidateAction",
    "ConstraintEngine",
    "ConstraintRegistry",
    "ConstraintRow",
    "ConstraintTable",
    "ConstraintTableError",
    "Evidence",
    "FeasibilityValue",
    "MaskResult",
    "MasterRefSet",
    "Mechanism",
    "PackMeta",
    "Scope",
    "SoftPenalty",
    "SourceLayer",
    "StateView",
    "Verdict",
    "default_constraint_table",
    "validate_and_build_table",
]
