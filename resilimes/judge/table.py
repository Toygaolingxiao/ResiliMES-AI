"""Constraint table schema, load-time validation, and K-order sorting (BD-05, REQ-E-06)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Literal

from resilimes.contracts.common import KVPair, canonical_sha256

from .protocol import CandidateAction, Mechanism, SourceLayer

Hardness = Literal["hard", "soft"]
EligibilityMode = Literal["intersect", "override"]
DataSource = Literal["mes", "master", "upstream", "config"]


class ConstraintTableError(ValueError):
    """Raised when constraint table validation fails at load time (REQ-E-06)."""


# Default K-segment evaluation order (cheapest/earliest masks first).
_MECHANISM_K_RANK: dict[Mechanism, int] = {
    Mechanism.M01_ELIGIBILITY: 10,
    Mechanism.M07_DEDICATION: 20,
    Mechanism.M02_TIME_WINDOW: 30,
    Mechanism.M03_ROUTE_STACK: 40,
    Mechanism.M04_CUMULATIVE: 50,
    Mechanism.M05_TOOL_STATE: 60,
    Mechanism.M10_AUX_RESOURCE: 70,
    Mechanism.M11_TRANSFER: 80,
    Mechanism.M08_SYNC: 90,
    Mechanism.M09_TIME_LAG: 100,
    Mechanism.M06_INSTRUCTION: 110,
    Mechanism.M12_SOFT_PRIORITY: 120,
}

# Allowed parameter keys per mechanism (unknown params rejected at load time per UT-02).
_ALLOWED_PARAMS: dict[Mechanism, frozenset[str]] = {
    Mechanism.M01_ELIGIBILITY: frozenset(
        {"source_key", "kind", "tool_ids", "recipe_ids", "location_id", "inhibit_table_key"}
    ),
    Mechanism.M02_TIME_WINDOW: frozenset({"window_source_key", "semantics", "earliest_key"}),
    Mechanism.M03_ROUTE_STACK: frozenset({"require_return_step", "allow_skip_without_recipe"}),
    Mechanism.M04_CUMULATIVE: frozenset(
        {"resource_key", "capacity", "holder_role", "blocked_role"}
    ),
    Mechanism.M05_TOOL_STATE: frozenset({"setup_key", "interval_key", "max_idle_ms"}),
    Mechanism.M06_INSTRUCTION: frozenset({"instruction_key", "target_mechanism"}),
    Mechanism.M07_DEDICATION: frozenset({"dedication_group", "repin_down_threshold_ms"}),
    Mechanism.M08_SYNC: frozenset({"partner_rule", "sync_end"}),
    Mechanism.M09_TIME_LAG: frozenset({"direction", "window_source_key", "use_shield", "limit_ms"}),
    Mechanism.M10_AUX_RESOURCE: frozenset({"aux_group_key", "mount_ms"}),
    Mechanism.M11_TRANSFER: frozenset({"route_mode", "route_table_key"}),
    Mechanism.M12_SOFT_PRIORITY: frozenset(
        {"weight", "penalty_kind", "rank_weight", "tool_weight", "tardiness_weight"}
    ),
}

_REQUIRED_PARAMS: dict[Mechanism, frozenset[str]] = {
    Mechanism.M01_ELIGIBILITY: frozenset({"kind"}),
    Mechanism.M02_TIME_WINDOW: frozenset({"semantics"}),
    Mechanism.M03_ROUTE_STACK: frozenset(),
    Mechanism.M04_CUMULATIVE: frozenset({"resource_key"}),
    Mechanism.M05_TOOL_STATE: frozenset(),
    Mechanism.M06_INSTRUCTION: frozenset({"instruction_key"}),
    Mechanism.M07_DEDICATION: frozenset({"dedication_group"}),
    Mechanism.M08_SYNC: frozenset({"partner_rule"}),
    Mechanism.M09_TIME_LAG: frozenset({"direction"}),
    Mechanism.M10_AUX_RESOURCE: frozenset({"aux_group_key"}),
    Mechanism.M11_TRANSFER: frozenset({"route_mode"}),
    Mechanism.M12_SOFT_PRIORITY: frozenset({"weight", "penalty_kind"}),
}


@dataclass(frozen=True, slots=True)
class Scope:
    """Action matching scope; empty tuple on a dimension means wildcard (match all)."""

    fabs: tuple[str, ...] = ()
    areas: tuple[str, ...] = ()
    families: tuple[str, ...] = ()
    flows: tuple[str, ...] = ()
    steps: tuple[str, ...] = ()

    def matches(self, action: CandidateAction) -> bool:
        if self.fabs and action.fab_id not in self.fabs:
            return False
        if self.areas and action.area_id not in self.areas:
            return False
        if self.families and action.family_id not in self.families:
            return False
        if self.flows and not any(r in self.flows for r in action.route_ids):
            return False
        return not (self.steps and not any(m.step_id in self.steps for m in action.members))


@dataclass(frozen=True, slots=True)
class MasterRefSet:
    """Optional master-data ID universe for load-time dangling reference checks (REQ-E-06)."""

    tool_ids: frozenset[str] = frozenset()
    family_ids: frozenset[str] = frozenset()
    flow_ids: frozenset[str] = frozenset()
    step_ids: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class ConstraintRow:
    """Single configurable constraint instance row in the unified constraint table."""

    id: str
    mechanism: Mechanism
    name: str
    source_layer: SourceLayer
    hardness: Hardness
    enabled: bool
    params: tuple[KVPair, ...] = ()
    scope: Scope = field(default_factory=Scope)
    data_source: DataSource = "master"
    legacy_ids: tuple[str, ...] = ()
    version: int = 1
    k_order: int | None = None
    priority: int = 0
    mode: EligibilityMode = "intersect"

    def param_dict(self) -> dict[str, Any]:
        return {kv.key: kv.value for kv in self.params}

    def effective_k_order(self) -> tuple[int, str]:
        rank = self.k_order if self.k_order is not None else _MECHANISM_K_RANK[self.mechanism]
        return (rank, self.id)


@dataclass(frozen=True, slots=True)
class PackMeta:
    """Provenance metadata for a constraint table pack."""

    pack_id: str
    description: str = ""
    seed: int | None = None
    source: str = "config"


@dataclass(frozen=True, slots=True)
class ConstraintTable:
    """Validated immutable constraint table with tamper-evident content hash."""

    rows: tuple[ConstraintRow, ...]
    pack: PackMeta
    table_version: str

    def __post_init__(self) -> None:
        expected = canonical_sha256({"pack": self.pack, "rows": self.rows})
        if self.table_version != expected:
            raise ConstraintTableError(
                f"ConstraintTable.table_version mismatch: got {self.table_version!r}, "
                f"expected {expected!r}"
            )

    def enabled_rows_sorted_by_k(self) -> tuple[ConstraintRow, ...]:
        enabled = [r for r in self.rows if r.enabled]
        enabled.sort(key=lambda r: r.effective_k_order())
        return tuple(enabled)

    def disabled_row_ids(self) -> tuple[str, ...]:
        return tuple(sorted(r.id for r in self.rows if not r.enabled))


def _assert_immutable_value(row_id: str, key: str, value: Any) -> None:
    if isinstance(value, (list, dict, set)):
        raise ConstraintTableError(
            f"Row {row_id!r} param {key!r}: mutable container {type(value).__name__} forbidden; "
            "use tuple or frozenset"
        )
    if isinstance(value, tuple):
        for item in value:
            _assert_immutable_value(row_id, key, item)


def validate_and_build_table(
    rows: tuple[ConstraintRow, ...] | list[ConstraintRow],
    pack: PackMeta,
    *,
    master_refs: MasterRefSet | None = None,
    allow_disabled_hard_rows: bool = False,
) -> ConstraintTable:
    """Validate every row at load time and compute deterministic table_version hash."""
    row_tuple = tuple(rows)
    seen_ids: set[str] = set()

    for row in row_tuple:
        if not row.id or not row.id.strip():
            raise ConstraintTableError("ConstraintRow.id must be non-empty")
        if row.id in seen_ids:
            raise ConstraintTableError(f"Duplicate constraint row id: {row.id!r}")
        seen_ids.add(row.id)

        if row.version < 1:
            raise ConstraintTableError(f"Row {row.id!r}: version must be >= 1")
        if row.hardness not in ("hard", "soft"):
            raise ConstraintTableError(f"Row {row.id!r}: invalid hardness {row.hardness!r}")
        if row.mode not in ("intersect", "override"):
            raise ConstraintTableError(f"Row {row.id!r}: invalid mode {row.mode!r}")
        if row.mechanism == Mechanism.M12_SOFT_PRIORITY and row.hardness != "soft":
            raise ConstraintTableError(
                f"Row {row.id!r}: M12_SOFT_PRIORITY must have hardness='soft'"
            )
        if row.mechanism != Mechanism.M12_SOFT_PRIORITY and row.hardness == "soft":
            raise ConstraintTableError(
                f"Row {row.id!r}: only M12_SOFT_PRIORITY may use hardness='soft'"
            )
        if row.hardness == "hard" and not row.enabled and not allow_disabled_hard_rows:
            raise ConstraintTableError(
                f"Row {row.id!r}: disabling a hard constraint row is forbidden by SPEC-JDG-09 "
                "(pass allow_disabled_hard_rows=True only for explicit ablation experiments)"
            )

        for kv in row.params:
            _assert_immutable_value(row.id, kv.key, kv.value)

        pdict = row.param_dict()
        if len(pdict) != len(row.params):
            raise ConstraintTableError(f"Row {row.id!r}: duplicate parameter keys")

        allowed = _ALLOWED_PARAMS[row.mechanism]
        unknown_keys = sorted(set(pdict) - allowed)
        if unknown_keys:
            raise ConstraintTableError(
                f"Row {row.id!r}: unknown parameter(s) for {row.mechanism.value}: {unknown_keys}"
            )
        missing_keys = sorted(_REQUIRED_PARAMS[row.mechanism] - set(pdict))
        if missing_keys:
            raise ConstraintTableError(
                f"Row {row.id!r}: missing required parameter(s) for "
                f"{row.mechanism.value}: {missing_keys}"
            )

        _validate_mechanism_param_values(row, pdict)

        if master_refs is not None:
            _validate_master_refs(row, pdict, master_refs)

    canonical_rows = tuple(sorted(row_tuple, key=lambda r: r.id))
    table_version = canonical_sha256({"pack": pack, "rows": canonical_rows})
    return ConstraintTable(rows=canonical_rows, pack=pack, table_version=table_version)


def _validate_mechanism_param_values(row: ConstraintRow, pdict: dict[str, Any]) -> None:
    if row.mechanism == Mechanism.M01_ELIGIBILITY:
        kind = pdict["kind"]
        if kind not in ("allow_tools", "deny_tools", "allow_recipes", "location", "inhibit_table"):
            raise ConstraintTableError(f"Row {row.id!r}: invalid M01 kind {kind!r}")
    elif row.mechanism == Mechanism.M02_TIME_WINDOW:
        sem = pdict["semantics"]
        if sem not in ("no_start_in_window", "no_overlap_window", "earliest_start"):
            raise ConstraintTableError(f"Row {row.id!r}: invalid M02 semantics {sem!r}")
    elif row.mechanism == Mechanism.M09_TIME_LAG:
        direction = pdict["direction"]
        if direction not in ("max", "min"):
            raise ConstraintTableError(f"Row {row.id!r}: invalid M09 direction {direction!r}")
    elif row.mechanism == Mechanism.M12_SOFT_PRIORITY:
        weight = pdict["weight"]
        if (
            isinstance(weight, bool)
            or not isinstance(weight, (int, float))
            or not math.isfinite(weight)
            or weight < 0
        ):
            raise ConstraintTableError(f"Row {row.id!r}: M12 weight must be finite and >= 0")
        if pdict["penalty_kind"] not in ("rank_displacement", "tool_mismatch", "tardiness"):
            raise ConstraintTableError(
                f"Row {row.id!r}: invalid M12 penalty_kind {pdict['penalty_kind']!r}"
            )


def _validate_master_refs(
    row: ConstraintRow,
    pdict: dict[str, Any],
    refs: MasterRefSet,
) -> None:
    if refs.family_ids:
        bad_fams = [f for f in row.scope.families if f not in refs.family_ids]
        if bad_fams:
            raise ConstraintTableError(f"Row {row.id!r}: dangling family ref(s): {bad_fams}")
    if refs.flow_ids:
        bad_flows = [f for f in row.scope.flows if f not in refs.flow_ids]
        if bad_flows:
            raise ConstraintTableError(f"Row {row.id!r}: dangling flow ref(s): {bad_flows}")
    if refs.step_ids:
        bad_steps = [s for s in row.scope.steps if s not in refs.step_ids]
        if bad_steps:
            raise ConstraintTableError(f"Row {row.id!r}: dangling step ref(s): {bad_steps}")
    if refs.tool_ids and "tool_ids" in pdict:
        bad_tools = [t for t in pdict["tool_ids"] if t not in refs.tool_ids]
        if bad_tools:
            raise ConstraintTableError(f"Row {row.id!r}: dangling tool_id ref(s): {bad_tools}")
