"""Typed, columnar data contract for fab scheduling inputs and outputs.

The catalog is deliberately source-system neutral. Site-specific table and
column names belong in an import adapter; the engine consumes these datasets.
CSV is an interchange/import format only. Parquet + Arrow is the runtime
format because it preserves types, projects columns, pushes predicates into
row-group statistics, dictionary-encodes repeated ids, and streams batches
without materialising a whole table as Python strings.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class DataType(StrEnum):
    ID = "id"  # dictionary-encoded UTF-8 identifier
    STRING = "string"
    BOOL = "bool"
    INT32 = "int32"
    INT64 = "int64"
    FLOAT64 = "float64"
    DATE = "date32"
    TIMESTAMP = "timestamp_us"  # timezone-aware instant, stored as UTC
    DURATION_S = "duration_s"  # signed int64 seconds; never a display string


@dataclass(frozen=True)
class Field:
    name: str
    type: DataType
    nullable: bool = False
    description: str = ""


@dataclass(frozen=True)
class Dataset:
    name: str
    fields: tuple[Field, ...]
    primary_key: tuple[str, ...] = ()
    sort_by: tuple[str, ...] = ()
    partition_by: tuple[str, ...] = ()
    optional: bool = False
    description: str = ""

    @property
    def field_names(self) -> tuple[str, ...]:
        return tuple(f.name for f in self.fields)


def f(name: str, type_: DataType, nullable: bool = False, description: str = "") -> Field:
    return Field(name, type_, nullable, description)


ID, S, B, I32, I64, F64, DATE, TS, DUR = (
    DataType.ID,
    DataType.STRING,
    DataType.BOOL,
    DataType.INT32,
    DataType.INT64,
    DataType.FLOAT64,
    DataType.DATE,
    DataType.TIMESTAMP,
    DataType.DURATION_S,
)

# Common provenance columns. Every imported row can be traced to a snapshot
# without leaking source-system names into the engine.
PROVENANCE = (
    f("snapshot_id", ID, description="Immutable input snapshot id"),
    f("source_row_hash", S, True, "Hash of the source row for audit/replay"),
)

DATASETS: tuple[Dataset, ...] = (
    Dataset(
        "lots",
        (
            f("lot_id", ID),
            f("product_id", ID),
            f("route_id", ID),
            f("current_step_id", ID, True),
            f("sub_lot_type", ID, True),
            f("control_job_id", ID, True),
            f("location_id", ID, True),
            f("process_state", ID, True),
            f("finished_state", ID, True),
            f("hold_status", ID, True),
            f("hold_release_at", TS, True),
            f("operation_started_at", TS, True),
            f("process_started_at", TS, True),
            f("due_at", TS, True),
            f("pass_count", I32, True),
            f("pilot_flag", B, True),
            f("pilot_segment_id", ID, True),
            f("pilot_start_tool_id", ID, True),
            *PROVENANCE,
        ),
        ("snapshot_id", "lot_id"),
        ("lot_id",),
        description="Lot snapshot at planning time",
    ),
    Dataset(
        "lot_releases",
        (
            f("lot_id", ID),
            f("release_at", TS),
            f("wafer_count", I32),
            *PROVENANCE,
        ),
        ("snapshot_id", "lot_id"),
        ("release_at", "lot_id"),
        description="Planned lot release",
    ),
    Dataset(
        "route_steps",
        (
            f("product_id", ID),
            f("route_id", ID),
            f("step_id", ID),
            f("process_definition_id", ID),
            f("sequence", I32),
            f("machine_recipe_id", ID, True),
            f("average_tact_s", F64, True),
            f("aux_resource_group_id", ID, True),
            *PROVENANCE,
        ),
        ("snapshot_id", "product_id", "route_id", "step_id"),
        ("product_id", "route_id", "sequence"),
        description="Ordered route definition",
    ),
    Dataset(
        "tools",
        (
            f("tool_id", ID),
            f("floor_id", ID, True),
            f("max_parallel_count", I32, True),
            f("max_batch_lots", I32, True),
            f("max_batch_wafers", I32, True),
            f("processing_unit", ID, True),
            f("aux_inventory_capacity", I32, True),
            *PROVENANCE,
        ),
        ("snapshot_id", "tool_id"),
        ("tool_id",),
        description="Tool master data",
    ),
    Dataset(
        "tool_groups",
        (
            f("tool_id", ID),
            f("tool_group_id", ID, True),
            f("process_area_id", ID, True),
            f("location_id", ID, True),
            f("area_id", ID, True),
            *PROVENANCE,
        ),
        ("snapshot_id", "tool_id"),
        ("tool_group_id", "tool_id"),
        description="Tool grouping and physical area",
    ),
    Dataset(
        "tool_recipe_capability",
        (
            f("tool_id", ID),
            f("logical_recipe_id", ID),
            *PROVENANCE,
        ),
        ("snapshot_id", "tool_id", "logical_recipe_id"),
        ("logical_recipe_id", "tool_id"),
        description="Eligible tool/recipe pairs",
    ),
    Dataset(
        "schedule_parameters",
        (
            f("parameter_name", ID),
            f("value_string", S, True),
            f("value_int", I64, True),
            f("value_float", F64, True),
            f("value_bool", B, True),
            f("value_timestamp", TS, True),
            *PROVENANCE,
        ),
        ("snapshot_id", "parameter_name"),
        ("parameter_name",),
        description="Typed global parameters; exactly one value column is non-null",
    ),
    Dataset(
        "factory_calendar",
        (
            f("calendar_date", DATE),
            f("is_working_day", B),
            *PROVENANCE,
        ),
        ("snapshot_id", "calendar_date"),
        ("calendar_date",),
        optional=True,
        description="Working/non-working calendar",
    ),
    Dataset(
        "tool_ports",
        (
            f("tool_id", ID),
            f("port_mode_id", ID),
            f("mode_priority", I32, True),
            f("is_enabled", B, True),
            *PROVENANCE,
        ),
        ("snapshot_id", "tool_id", "port_mode_id"),
        ("tool_id", "mode_priority"),
        description="Tool port modes used for exclusion decisions",
    ),
    Dataset(
        "bonding_tools",
        (f("tool_id", ID), *PROVENANCE),
        ("snapshot_id", "tool_id"),
        ("tool_id",),
        description="Bonding-capable tools",
    ),
    Dataset(
        "bonding_rules",
        (
            f("bonding_rule_id", ID),
            f("bonding_name", S, True),
            f("device_product_id", ID),
            f("base_product_id", ID),
            f("route_id", ID),
            f("bonding_step_id", ID),
            *PROVENANCE,
        ),
        ("snapshot_id", "bonding_rule_id"),
        ("device_product_id", "bonding_step_id"),
        description="Device/base product pairing rule",
    ),
    Dataset(
        "branch_rules",
        (
            f("product_route_id", ID),
            f("branch_route_id", ID),
            f("branch_entry_step_id", ID),
            f("return_step_id", ID),
            *PROVENANCE,
        ),
        ("snapshot_id", "product_route_id", "branch_route_id", "branch_entry_step_id"),
        description="Branch entry and return",
    ),
    Dataset(
        "rework_rules",
        (
            f("product_route_id", ID),
            f("rework_route_id", ID),
            f("rework_entry_step_id", ID),
            f("return_step_id", ID),
            *PROVENANCE,
        ),
        ("snapshot_id", "product_route_id", "rework_route_id", "rework_entry_step_id"),
        description="Rework entry and return",
    ),
    Dataset(
        "step_skip_rules",
        (
            f("product_id", ID),
            f("route_id", ID),
            f("step_id", ID),
            f("skip_code", ID),
            *PROVENANCE,
        ),
        ("snapshot_id", "product_id", "route_id", "step_id"),
        description="Declared step skips",
    ),
    Dataset(
        "manual_instructions",
        (
            f("instruction_id", ID),
            f("lot_id", ID),
            f("product_id", ID, True),
            f("step_id", ID),
            f("designated_tool_id", ID, True),
            f("designated_recipe_id", ID, True),
            f("consistency_code", ID, True),
            f("valid_from", TS, True),
            f("valid_to", TS, True),
            *PROVENANCE,
        ),
        ("snapshot_id", "instruction_id"),
        ("lot_id", "step_id"),
        description="Manual tool/recipe designation with validity window",
    ),
    Dataset(
        "dispatch_reservations",
        (
            f("lot_id", ID),
            f("step_id", ID),
            f("tool_id", ID),
            *PROVENANCE,
        ),
        ("snapshot_id", "lot_id", "step_id"),
        ("tool_id", "lot_id"),
        description="Reserved dispatch target",
    ),
    Dataset(
        "tool_designations",
        (
            f("lot_id", ID),
            f("product_id", ID),
            f("route_id", ID),
            f("step_id", ID),
            f("designated_tool_id", ID),
            *PROVENANCE,
        ),
        ("snapshot_id", "lot_id", "step_id"),
        ("lot_id", "step_id"),
        description="Hard tool designation",
    ),
    Dataset(
        "eligible_tool_instructions",
        (
            f("lot_id", ID),
            f("product_id", ID),
            f("route_id", ID),
            f("step_id", ID),
            f("tool_id", ID),
            *PROVENANCE,
        ),
        ("snapshot_id", "lot_id", "step_id", "tool_id"),
        ("lot_id", "step_id"),
        description="Upstream eligible-tool set",
    ),
    Dataset(
        "alarm_blocks",
        (
            f("lot_id", ID),
            f("tool_id", ID),
            f("recipe_id", ID),
            *PROVENANCE,
        ),
        ("snapshot_id", "lot_id", "tool_id", "recipe_id"),
        description="Online alarm lot/tool/recipe block",
    ),
    Dataset(
        "process_gas_capability",
        (
            f("tool_id", ID),
            f("gas_type_id", ID),
            *PROVENANCE,
        ),
        ("snapshot_id", "tool_id", "gas_type_id"),
        description="Implant gas capability",
    ),
    Dataset(
        "inhibit_rules",
        (
            f("rule_id", ID),
            f("rule_type", ID),
            f("product_id", ID, True),
            f("route_id", ID, True),
            f("step_id", ID, True),
            f("tool_id", ID, True),
            f("machine_recipe_id", ID, True),
            f("process_definition_id", ID, True),
            f("sub_lot_type", ID, True),
            *PROVENANCE,
        ),
        ("snapshot_id", "rule_id"),
        ("rule_type", "tool_id", "product_id"),
        description="Normalised multi-dimensional inhibit rule; null means wildcard only when rule_type says so",
    ),
    Dataset(
        "inhibit_exceptions",
        (
            f("rule_id", ID),
            f("except_lot_id", ID),
            *PROVENANCE,
        ),
        ("snapshot_id", "rule_id", "except_lot_id"),
        description="Lot-level inhibit exception",
    ),
    Dataset(
        "setup_times",
        (
            f("tool_id", ID),
            f("from_logical_recipe_id", ID),
            f("to_logical_recipe_id", ID),
            f("setup_duration_s", DUR),
            f("scope", ID, description="standard|litho|site-defined"),
            *PROVENANCE,
        ),
        ("snapshot_id", "tool_id", "from_logical_recipe_id", "to_logical_recipe_id", "scope"),
        ("tool_id", "from_logical_recipe_id", "to_logical_recipe_id"),
        description="Sequence-dependent setup time",
    ),
    Dataset(
        "process_time_matrix",
        (
            f("tool_id", ID),
            f("product_id", ID),
            f("route_id", ID),
            f("step_id", ID),
            f("logical_recipe_id", ID),
            f("wafer_count", I32),
            f("cycle_duration_s", DUR, True),
            f("interval_duration_s", DUR, True),
            f("matrix_scope", ID, description="standard|dummy|site-defined"),
            *PROVENANCE,
        ),
        (
            "snapshot_id",
            "tool_id",
            "product_id",
            "route_id",
            "step_id",
            "wafer_count",
            "matrix_scope",
        ),
        ("tool_id", "logical_recipe_id", "wafer_count"),
        description="Long-form replacement for wide cycle/interval columns 1..25",
    ),
    Dataset(
        "upstream_priority_instructions",
        (
            f("lot_id", ID),
            f("route_id", ID),
            f("step_id", ID),
            f("preferred_tool_id", ID, True),
            f("priority_rank", I32),
            *PROVENANCE,
        ),
        ("snapshot_id", "lot_id", "step_id"),
        ("priority_rank", "lot_id"),
        description="Soft upstream priority/tool preference",
    ),
    Dataset(
        "upstream_location_instructions",
        (
            f("lot_id", ID),
            f("product_id", ID),
            f("route_id", ID),
            f("step_id", ID),
            f("facility_id", ID, True),
            f("schedule_flag", ID, True),
            *PROVENANCE,
        ),
        ("snapshot_id", "lot_id", "step_id"),
        ("lot_id", "step_id"),
        description="Upstream facility/location instruction",
    ),
    Dataset(
        "qtime_zones",
        (
            f("product_id", ID),
            f("process_id", ID),
            f("start_sequence", I32),
            f("end_sequence", I32),
            f("queue_limit_s", DUR),
            *PROVENANCE,
        ),
        ("snapshot_id", "product_id", "process_id", "start_sequence", "end_sequence"),
        ("product_id", "start_sequence"),
        description="Q-time zone between route sequences",
    ),
    Dataset(
        "maintenance_windows",
        (
            f("tool_id", ID),
            f("starts_at", TS),
            f("ends_at", TS),
            f("is_active", B),
            *PROVENANCE,
        ),
        ("snapshot_id", "tool_id", "starts_at", "ends_at"),
        ("tool_id", "starts_at"),
        description="Planned maintenance interval [start,end)",
    ),
    Dataset(
        "cumulative_counters",
        (
            f("tool_id", ID),
            f("site_position_id", ID, True),
            f("counter_name", ID),
            f("counter_value", F64),
            *PROVENANCE,
        ),
        ("snapshot_id", "tool_id", "site_position_id", "counter_name"),
        ("tool_id", "counter_name"),
        description="Cumulative maintenance counter state",
    ),
    Dataset(
        "film_counters",
        (
            f("tool_id", ID),
            f("physical_recipe_id", ID),
            f("film_count", F64),
            *PROVENANCE,
        ),
        ("snapshot_id", "tool_id", "physical_recipe_id"),
        ("tool_id", "physical_recipe_id"),
        description="Film-thickness cumulative counter",
    ),
    Dataset(
        "dummy_policies",
        (
            f("tool_id", ID),
            f("dummy_name", ID),
            f("manage_item", ID),
            f("current_value", F64),
            f("alert_value", F64),
            *PROVENANCE,
        ),
        ("snapshot_id", "tool_id", "dummy_name", "manage_item"),
        optional=True,
        description="Dummy exchange threshold policy",
    ),
    Dataset(
        "conditioning_dummy_policies",
        (
            f("tool_id", ID),
            f("max_idle_s", DUR),
            *PROVENANCE,
        ),
        ("snapshot_id", "tool_id"),
        ("tool_id",),
        description="Conditioning dummy idle threshold",
    ),
    Dataset(
        "tool_parameters",
        (
            f("tool_id", ID),
            f("parameter_name", ID),
            f("value_string", S, True),
            f("value_int", I64, True),
            f("value_float", F64, True),
            f("value_bool", B, True),
            *PROVENANCE,
        ),
        ("snapshot_id", "tool_id", "parameter_name"),
        ("tool_id", "parameter_name"),
        description="Typed per-tool parameters",
    ),
    Dataset(
        "aux_resources",
        (
            f("aux_resource_id", ID),
            f("resource_type", ID),
            f("is_active", B),
            f("aux_resource_group_id", ID, True),
            *PROVENANCE,
        ),
        ("snapshot_id", "aux_resource_id"),
        ("resource_type", "aux_resource_id"),
        description="Reticle or other auxiliary resource master",
    ),
    Dataset(
        "remeasurement_instructions",
        (
            f("lot_id", ID),
            f("product_id", ID),
            f("route_id", ID),
            f("step_id", ID),
            f("tool_id", ID),
            *PROVENANCE,
        ),
        ("snapshot_id", "lot_id", "step_id"),
        description="Remeasurement designation",
    ),
    Dataset(
        "transfer_routes",
        (
            f("source_location_id", ID),
            f("destination_location_id", ID),
            f("transfer_duration_s", DUR),
            f("capacity_limit", I32, True),
            f("is_prohibited", B),
            *PROVENANCE,
        ),
        ("snapshot_id", "source_location_id", "destination_location_id"),
        ("source_location_id", "destination_location_id"),
        description="Transfer route and capacity",
    ),
    Dataset(
        "lot_location_rules",
        (
            f("lot_id", ID),
            f("product_id", ID),
            f("route_id", ID),
            f("step_id", ID),
            f("location_id", ID),
            f("is_prohibited", B),
            *PROVENANCE,
        ),
        ("snapshot_id", "lot_id", "step_id", "location_id"),
        description="Lot-specific allowed/prohibited location",
    ),
    Dataset(
        "macro_transfer_rules",
        (
            f("product_id", ID),
            f("route_id", ID),
            f("step_id", ID),
            f("destination_location_id", ID),
            f("status", ID),
            f("is_cancelled", B),
            *PROVENANCE,
        ),
        ("snapshot_id", "product_id", "route_id", "step_id", "destination_location_id"),
        description="Macro transfer instruction",
    ),
    Dataset(
        "step_location_rules",
        (
            f("product_id", ID),
            f("route_id", ID),
            f("step_id", ID),
            f("location_id", ID),
            f("is_permitted", B),
            f("is_prohibited", B),
            *PROVENANCE,
        ),
        ("snapshot_id", "product_id", "route_id", "step_id", "location_id"),
        description="Step location permit/prohibit rule",
    ),
    Dataset(
        "schedule_events",
        (
            f("event_id", ID),
            f("lot_id", ID),
            f("product_id", ID),
            f("route_id", ID),
            f("step_id", ID),
            f("sub_step_id", ID, True),
            f("tool_id", ID),
            f("logical_recipe_id", ID, True),
            f("machine_recipe_id", ID, True),
            f("batch_id", ID, True),
            f("cast_id", ID, True),
            f("wafer_count", I32),
            f("starts_at", TS),
            f("ends_at", TS),
            f("processing_duration_s", DUR, True),
            f("schedule_flag", ID),
            f("sequence_index", I32, True),
            f("lot_location_id", ID, True),
            f("lot_location_group_id", ID, True),
            f("tool_location_id", ID, True),
            f("tool_location_group_id", ID, True),
            f("aux_resource_ids", S, True, "JSON array in interchange; list<id> in Arrow"),
            f("sub_lot_type", ID, True),
            *PROVENANCE,
        ),
        ("snapshot_id", "event_id"),
        ("tool_id", "starts_at", "lot_id"),
        partition_by=("schedule_flag",),
        description="Schedule output event; interval [starts_at,ends_at)",
    ),
    Dataset(
        "aux_resource_events",
        (
            f("aux_resource_id", ID),
            f("tool_id", ID),
            f("event_code", ID),
            f("starts_at", TS),
            f("ends_at", TS),
            *PROVENANCE,
        ),
        ("snapshot_id", "aux_resource_id", "tool_id", "starts_at", "event_code"),
        ("aux_resource_id", "starts_at"),
        optional=True,
        description="Auxiliary resource reservation/event output",
    ),
)

DATASET_BY_NAME = {d.name: d for d in DATASETS}
INPUT_DATASETS = tuple(
    d for d in DATASETS if d.name not in {"schedule_events", "aux_resource_events"}
)
OUTPUT_DATASETS = tuple(d for d in DATASETS if d.name in {"schedule_events", "aux_resource_events"})


def get_dataset(name: str) -> Dataset:
    try:
        return DATASET_BY_NAME[name]
    except KeyError as exc:
        raise KeyError(f"unknown dataset: {name}") from exc
