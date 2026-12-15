# ResiliMES data schema and columnar IO

Status (2026-12-15): typed schema catalog + IO library in
`resilimes/schema/` (PR #209: 41 datasets — 39 + 2 — 308 fields), **not yet
wired into the engine**. It has zero production consumers: nothing in
dispatch, KPI, RL, or the simulator imports it yet, and existing CSV readers
remain the production input path. Statements below in the present tense
("uses Parquet at runtime", "the engine never…") describe the target
contract once ingest is migrated, not current runtime behaviour.
`validate_table` is a structural check only (columns, types, non-nullable
nulls, duplicate primary keys, start/end intervals); it does not check
foreign keys, enum/value ranges, or single-snapshot purity, there is no
`unknown` verdict path yet, and an empty table passes validation. The write
path (`write_parquet`/`write_dataset`) validates before writing — including
validate-before-cast (PR #210, with regression tests) — and refuses invalid
tables. CI runs a dedicated data-schema job with pyarrow installed and fails
if those tests skip (PR #212); torch/GDPO training tests still skip in CI.
The v2 system spec in [`docs/specs/scheduling/`](../specs/scheduling/)
(PR #215) maps these 41 datasets onto 23 table sheets under the single
`scheduling.io/v2` contract.

## Why CSV is not the runtime format

A folder of CSV files is a convenient export shape, but it is a poor engine
format:

- every value starts as text, so dates, flags, counts, and durations are parsed
  repeatedly and inconsistently;
- reading five columns still scans every byte of every row;
- there are no row-group statistics, so a tool/lot/time filter cannot skip data;
- repeated ids are stored and compared as full strings;
- schema drift is discovered late, often as a silently skipped check;
- wide matrices (one column per wafer count) make joins and vectorised scans
  awkward.

ResiliMES therefore uses **Parquet files + Arrow record batches** at runtime.
CSV remains only as a strict import adapter with declared column types. The
engine never infers types and never loads a schedule as all-string rows.

## Throughput rules

1. **Project columns.** Dispatch, validation, KPI, and RL feature code request
   only the columns they consume.
2. **Push predicates down.** Tool, lot, flag, and time filters are Arrow dataset
   expressions evaluated against row-group statistics before page decode.
3. **Stream batches.** Default batch size is 65,536 rows; callers consume
   `RecordBatch` objects instead of materialising whole tables.
4. **Dictionary-encode ids.** Lot/tool/product/recipe/step ids are Arrow
   dictionary arrays (`int32` codes + UTF-8 dictionary).
5. **Store instants and durations as numbers.** Timestamps are
   `timestamp[us, UTC]`; durations are signed int64 seconds.
6. **Sort for locality.** Schedule events sort by `(tool_id, starts_at, lot_id)`;
   master/rule tables sort by their join keys.
7. **Row groups sized for skipping.** Default 131,072 rows, Zstandard level 3,
   1 MiB data pages, dictionary encoding, statistics enabled.
8. **Partition only low-cardinality output.** Schedule events may partition by
   `schedule_flag`; high-cardinality ids are never partition columns.
9. **Normalise wide matrices.** Cycle/interval values for wafer counts 1..25
   become long rows keyed by `wafer_count`, not 50 wide columns.
10. **Validate at ingest.** Missing/extra columns, type mismatch, illegal null,
    duplicate primary key, and invalid intervals are explicit issues. Missing
    master data is `unknown`, never silently allowed. (Target contract: the
    current `validate_table` covers only the structural part of this rule —
    see the status header.)

## Snapshot and provenance

Every dataset carries `snapshot_id` and optional `source_row_hash`. A planning
run reads exactly one snapshot. Replays and validator reports can therefore
name the input version that produced a decision. Site-specific source table
and column names stay in the import adapter; they do not enter the engine,
public docs, or RL state.

## Coverage

The catalog covers the full observed fab input shape: lot snapshot/release,
route steps, tools/groups/ports/capability, parameters/calendar, bonding,
branch/rework/skip, manual/upstream instructions, reservations/designations,
alarm/gas blocks, inhibit rules/exceptions, setup/process-time matrices,
priority/location instructions, Q-time, maintenance/counters/dummy policies,
auxiliary resources, remeasurement, transfer/location rules, schedule events,
and auxiliary-resource events. Duplicate source tables that differ only by
scope are merged with an explicit `scope`/`matrix_scope` column. The seven
inhibit lookup tables are normalised into `inhibit_rules` plus
`inhibit_exceptions`.

## Local benchmark

Synthetic `schedule_events`, 500,000 rows, projected read of
`lot_id/tool_id/starts_at/ends_at/schedule_flag` on the development VM:

| format | bytes | read seconds | rows/s |
|---|---:|---:|---:|
| CSV | 75,316,948 | 1.127 | 443,772 |
| Parquet | 4,668,773 | 0.488 | 1,024,578 |

That is 16.1x smaller and 2.31x faster for this projected read. It is a local
synthetic benchmark, not a production claim. Reproduce with
`resilimes.schema.benchmark.run_benchmark`.

## API

```python
from resilimes.schema.io import scan_parquet, write_parquet
from resilimes.schema.validate import validate_table
import pyarrow.dataset as pads

issues = validate_table(table, "schedule_events")
write_parquet(table, "data/schedule_events.parquet", "schedule_events")
for batch in scan_parquet(
    "data/schedule_events.parquet",
    "schedule_events",
    columns=["lot_id", "tool_id", "starts_at", "ends_at"],
    filter_expression=pads.field("tool_id") == "T0001",
):
    ...
```

Install the optional dependency with `pip install "resilimes[data]"`.

## Dataset catalog


### `lots`

Lot snapshot at planning time

- Optional: `false`
- Primary key: `snapshot_id, lot_id`
- Sort by: `lot_id`

| column | type | nullable | description |
|---|---|---|---|
| `lot_id` | `id` | false |  |
| `product_id` | `id` | false |  |
| `route_id` | `id` | false |  |
| `current_step_id` | `id` | true |  |
| `sub_lot_type` | `id` | true |  |
| `control_job_id` | `id` | true |  |
| `location_id` | `id` | true |  |
| `process_state` | `id` | true |  |
| `finished_state` | `id` | true |  |
| `hold_status` | `id` | true |  |
| `hold_release_at` | `timestamp_us` | true |  |
| `operation_started_at` | `timestamp_us` | true |  |
| `process_started_at` | `timestamp_us` | true |  |
| `due_at` | `timestamp_us` | true |  |
| `pass_count` | `int32` | true |  |
| `pilot_flag` | `bool` | true |  |
| `pilot_segment_id` | `id` | true |  |
| `pilot_start_tool_id` | `id` | true |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `lot_releases`

Planned lot release

- Optional: `false`
- Primary key: `snapshot_id, lot_id`
- Sort by: `release_at, lot_id`

| column | type | nullable | description |
|---|---|---|---|
| `lot_id` | `id` | false |  |
| `release_at` | `timestamp_us` | false |  |
| `wafer_count` | `int32` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `route_steps`

Ordered route definition

- Optional: `false`
- Primary key: `snapshot_id, product_id, route_id, step_id`
- Sort by: `product_id, route_id, sequence`

| column | type | nullable | description |
|---|---|---|---|
| `product_id` | `id` | false |  |
| `route_id` | `id` | false |  |
| `step_id` | `id` | false |  |
| `process_definition_id` | `id` | false |  |
| `sequence` | `int32` | false |  |
| `machine_recipe_id` | `id` | true |  |
| `average_tact_s` | `float64` | true |  |
| `aux_resource_group_id` | `id` | true |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `tools`

Tool master data

- Optional: `false`
- Primary key: `snapshot_id, tool_id`
- Sort by: `tool_id`

| column | type | nullable | description |
|---|---|---|---|
| `tool_id` | `id` | false |  |
| `floor_id` | `id` | true |  |
| `max_parallel_count` | `int32` | true |  |
| `max_batch_lots` | `int32` | true |  |
| `max_batch_wafers` | `int32` | true |  |
| `processing_unit` | `id` | true |  |
| `aux_inventory_capacity` | `int32` | true |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `tool_groups`

Tool grouping and physical area

- Optional: `false`
- Primary key: `snapshot_id, tool_id`
- Sort by: `tool_group_id, tool_id`

| column | type | nullable | description |
|---|---|---|---|
| `tool_id` | `id` | false |  |
| `tool_group_id` | `id` | true |  |
| `process_area_id` | `id` | true |  |
| `location_id` | `id` | true |  |
| `area_id` | `id` | true |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `tool_recipe_capability`

Eligible tool/recipe pairs

- Optional: `false`
- Primary key: `snapshot_id, tool_id, logical_recipe_id`
- Sort by: `logical_recipe_id, tool_id`

| column | type | nullable | description |
|---|---|---|---|
| `tool_id` | `id` | false |  |
| `logical_recipe_id` | `id` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `schedule_parameters`

Typed global parameters; exactly one value column is non-null

- Optional: `false`
- Primary key: `snapshot_id, parameter_name`
- Sort by: `parameter_name`

| column | type | nullable | description |
|---|---|---|---|
| `parameter_name` | `id` | false |  |
| `value_string` | `string` | true |  |
| `value_int` | `int64` | true |  |
| `value_float` | `float64` | true |  |
| `value_bool` | `bool` | true |  |
| `value_timestamp` | `timestamp_us` | true |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `factory_calendar`

Working/non-working calendar

- Optional: `true`
- Primary key: `snapshot_id, calendar_date`
- Sort by: `calendar_date`

| column | type | nullable | description |
|---|---|---|---|
| `calendar_date` | `date32` | false |  |
| `is_working_day` | `bool` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `tool_ports`

Tool port modes used for exclusion decisions

- Optional: `false`
- Primary key: `snapshot_id, tool_id, port_mode_id`
- Sort by: `tool_id, mode_priority`

| column | type | nullable | description |
|---|---|---|---|
| `tool_id` | `id` | false |  |
| `port_mode_id` | `id` | false |  |
| `mode_priority` | `int32` | true |  |
| `is_enabled` | `bool` | true |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `bonding_tools`

Bonding-capable tools

- Optional: `false`
- Primary key: `snapshot_id, tool_id`
- Sort by: `tool_id`

| column | type | nullable | description |
|---|---|---|---|
| `tool_id` | `id` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `bonding_rules`

Device/base product pairing rule

- Optional: `false`
- Primary key: `snapshot_id, bonding_rule_id`
- Sort by: `device_product_id, bonding_step_id`

| column | type | nullable | description |
|---|---|---|---|
| `bonding_rule_id` | `id` | false |  |
| `bonding_name` | `string` | true |  |
| `device_product_id` | `id` | false |  |
| `base_product_id` | `id` | false |  |
| `route_id` | `id` | false |  |
| `bonding_step_id` | `id` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `branch_rules`

Branch entry and return

- Optional: `false`
- Primary key: `snapshot_id, product_route_id, branch_route_id, branch_entry_step_id`
- Sort by: `—`

| column | type | nullable | description |
|---|---|---|---|
| `product_route_id` | `id` | false |  |
| `branch_route_id` | `id` | false |  |
| `branch_entry_step_id` | `id` | false |  |
| `return_step_id` | `id` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `rework_rules`

Rework entry and return

- Optional: `false`
- Primary key: `snapshot_id, product_route_id, rework_route_id, rework_entry_step_id`
- Sort by: `—`

| column | type | nullable | description |
|---|---|---|---|
| `product_route_id` | `id` | false |  |
| `rework_route_id` | `id` | false |  |
| `rework_entry_step_id` | `id` | false |  |
| `return_step_id` | `id` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `step_skip_rules`

Declared step skips

- Optional: `false`
- Primary key: `snapshot_id, product_id, route_id, step_id`
- Sort by: `—`

| column | type | nullable | description |
|---|---|---|---|
| `product_id` | `id` | false |  |
| `route_id` | `id` | false |  |
| `step_id` | `id` | false |  |
| `skip_code` | `id` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `manual_instructions`

Manual tool/recipe designation with validity window

- Optional: `false`
- Primary key: `snapshot_id, instruction_id`
- Sort by: `lot_id, step_id`

| column | type | nullable | description |
|---|---|---|---|
| `instruction_id` | `id` | false |  |
| `lot_id` | `id` | false |  |
| `product_id` | `id` | true |  |
| `step_id` | `id` | false |  |
| `designated_tool_id` | `id` | true |  |
| `designated_recipe_id` | `id` | true |  |
| `consistency_code` | `id` | true |  |
| `valid_from` | `timestamp_us` | true |  |
| `valid_to` | `timestamp_us` | true |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `dispatch_reservations`

Reserved dispatch target

- Optional: `false`
- Primary key: `snapshot_id, lot_id, step_id`
- Sort by: `tool_id, lot_id`

| column | type | nullable | description |
|---|---|---|---|
| `lot_id` | `id` | false |  |
| `step_id` | `id` | false |  |
| `tool_id` | `id` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `tool_designations`

Hard tool designation

- Optional: `false`
- Primary key: `snapshot_id, lot_id, step_id`
- Sort by: `lot_id, step_id`

| column | type | nullable | description |
|---|---|---|---|
| `lot_id` | `id` | false |  |
| `product_id` | `id` | false |  |
| `route_id` | `id` | false |  |
| `step_id` | `id` | false |  |
| `designated_tool_id` | `id` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `eligible_tool_instructions`

Upstream eligible-tool set

- Optional: `false`
- Primary key: `snapshot_id, lot_id, step_id, tool_id`
- Sort by: `lot_id, step_id`

| column | type | nullable | description |
|---|---|---|---|
| `lot_id` | `id` | false |  |
| `product_id` | `id` | false |  |
| `route_id` | `id` | false |  |
| `step_id` | `id` | false |  |
| `tool_id` | `id` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `alarm_blocks`

Online alarm lot/tool/recipe block

- Optional: `false`
- Primary key: `snapshot_id, lot_id, tool_id, recipe_id`
- Sort by: `—`

| column | type | nullable | description |
|---|---|---|---|
| `lot_id` | `id` | false |  |
| `tool_id` | `id` | false |  |
| `recipe_id` | `id` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `process_gas_capability`

Implant gas capability

- Optional: `false`
- Primary key: `snapshot_id, tool_id, gas_type_id`
- Sort by: `—`

| column | type | nullable | description |
|---|---|---|---|
| `tool_id` | `id` | false |  |
| `gas_type_id` | `id` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `inhibit_rules`

Normalised multi-dimensional inhibit rule; null means wildcard only when rule_type says so

- Optional: `false`
- Primary key: `snapshot_id, rule_id`
- Sort by: `rule_type, tool_id, product_id`

| column | type | nullable | description |
|---|---|---|---|
| `rule_id` | `id` | false |  |
| `rule_type` | `id` | false |  |
| `product_id` | `id` | true |  |
| `route_id` | `id` | true |  |
| `step_id` | `id` | true |  |
| `tool_id` | `id` | true |  |
| `machine_recipe_id` | `id` | true |  |
| `process_definition_id` | `id` | true |  |
| `sub_lot_type` | `id` | true |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `inhibit_exceptions`

Lot-level inhibit exception

- Optional: `false`
- Primary key: `snapshot_id, rule_id, except_lot_id`
- Sort by: `—`

| column | type | nullable | description |
|---|---|---|---|
| `rule_id` | `id` | false |  |
| `except_lot_id` | `id` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `setup_times`

Sequence-dependent setup time

- Optional: `false`
- Primary key: `snapshot_id, tool_id, from_logical_recipe_id, to_logical_recipe_id, scope`
- Sort by: `tool_id, from_logical_recipe_id, to_logical_recipe_id`

| column | type | nullable | description |
|---|---|---|---|
| `tool_id` | `id` | false |  |
| `from_logical_recipe_id` | `id` | false |  |
| `to_logical_recipe_id` | `id` | false |  |
| `setup_duration_s` | `duration_s` | false |  |
| `scope` | `id` | false | standard|litho|site-defined |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `process_time_matrix`

Long-form replacement for wide cycle/interval columns 1..25

- Optional: `false`
- Primary key: `snapshot_id, tool_id, product_id, route_id, step_id, wafer_count, matrix_scope`
- Sort by: `tool_id, logical_recipe_id, wafer_count`

| column | type | nullable | description |
|---|---|---|---|
| `tool_id` | `id` | false |  |
| `product_id` | `id` | false |  |
| `route_id` | `id` | false |  |
| `step_id` | `id` | false |  |
| `logical_recipe_id` | `id` | false |  |
| `wafer_count` | `int32` | false |  |
| `cycle_duration_s` | `duration_s` | true |  |
| `interval_duration_s` | `duration_s` | true |  |
| `matrix_scope` | `id` | false | standard|dummy|site-defined |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `upstream_priority_instructions`

Soft upstream priority/tool preference

- Optional: `false`
- Primary key: `snapshot_id, lot_id, step_id`
- Sort by: `priority_rank, lot_id`

| column | type | nullable | description |
|---|---|---|---|
| `lot_id` | `id` | false |  |
| `route_id` | `id` | false |  |
| `step_id` | `id` | false |  |
| `preferred_tool_id` | `id` | true |  |
| `priority_rank` | `int32` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `upstream_location_instructions`

Upstream facility/location instruction

- Optional: `false`
- Primary key: `snapshot_id, lot_id, step_id`
- Sort by: `lot_id, step_id`

| column | type | nullable | description |
|---|---|---|---|
| `lot_id` | `id` | false |  |
| `product_id` | `id` | false |  |
| `route_id` | `id` | false |  |
| `step_id` | `id` | false |  |
| `facility_id` | `id` | true |  |
| `schedule_flag` | `id` | true |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `qtime_zones`

Q-time zone between route sequences

- Optional: `false`
- Primary key: `snapshot_id, product_id, process_id, start_sequence, end_sequence`
- Sort by: `product_id, start_sequence`

| column | type | nullable | description |
|---|---|---|---|
| `product_id` | `id` | false |  |
| `process_id` | `id` | false |  |
| `start_sequence` | `int32` | false |  |
| `end_sequence` | `int32` | false |  |
| `queue_limit_s` | `duration_s` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `maintenance_windows`

Planned maintenance interval [start,end)

- Optional: `false`
- Primary key: `snapshot_id, tool_id, starts_at, ends_at`
- Sort by: `tool_id, starts_at`

| column | type | nullable | description |
|---|---|---|---|
| `tool_id` | `id` | false |  |
| `starts_at` | `timestamp_us` | false |  |
| `ends_at` | `timestamp_us` | false |  |
| `is_active` | `bool` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `cumulative_counters`

Cumulative maintenance counter state

- Optional: `false`
- Primary key: `snapshot_id, tool_id, site_position_id, counter_name`
- Sort by: `tool_id, counter_name`

| column | type | nullable | description |
|---|---|---|---|
| `tool_id` | `id` | false |  |
| `site_position_id` | `id` | true |  |
| `counter_name` | `id` | false |  |
| `counter_value` | `float64` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `film_counters`

Film-thickness cumulative counter

- Optional: `false`
- Primary key: `snapshot_id, tool_id, physical_recipe_id`
- Sort by: `tool_id, physical_recipe_id`

| column | type | nullable | description |
|---|---|---|---|
| `tool_id` | `id` | false |  |
| `physical_recipe_id` | `id` | false |  |
| `film_count` | `float64` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `dummy_policies`

Dummy exchange threshold policy

- Optional: `true`
- Primary key: `snapshot_id, tool_id, dummy_name, manage_item`
- Sort by: `—`

| column | type | nullable | description |
|---|---|---|---|
| `tool_id` | `id` | false |  |
| `dummy_name` | `id` | false |  |
| `manage_item` | `id` | false |  |
| `current_value` | `float64` | false |  |
| `alert_value` | `float64` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `conditioning_dummy_policies`

Conditioning dummy idle threshold

- Optional: `false`
- Primary key: `snapshot_id, tool_id`
- Sort by: `tool_id`

| column | type | nullable | description |
|---|---|---|---|
| `tool_id` | `id` | false |  |
| `max_idle_s` | `duration_s` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `tool_parameters`

Typed per-tool parameters

- Optional: `false`
- Primary key: `snapshot_id, tool_id, parameter_name`
- Sort by: `tool_id, parameter_name`

| column | type | nullable | description |
|---|---|---|---|
| `tool_id` | `id` | false |  |
| `parameter_name` | `id` | false |  |
| `value_string` | `string` | true |  |
| `value_int` | `int64` | true |  |
| `value_float` | `float64` | true |  |
| `value_bool` | `bool` | true |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `aux_resources`

Reticle or other auxiliary resource master

- Optional: `false`
- Primary key: `snapshot_id, aux_resource_id`
- Sort by: `resource_type, aux_resource_id`

| column | type | nullable | description |
|---|---|---|---|
| `aux_resource_id` | `id` | false |  |
| `resource_type` | `id` | false |  |
| `is_active` | `bool` | false |  |
| `aux_resource_group_id` | `id` | true |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `remeasurement_instructions`

Remeasurement designation

- Optional: `false`
- Primary key: `snapshot_id, lot_id, step_id`
- Sort by: `—`

| column | type | nullable | description |
|---|---|---|---|
| `lot_id` | `id` | false |  |
| `product_id` | `id` | false |  |
| `route_id` | `id` | false |  |
| `step_id` | `id` | false |  |
| `tool_id` | `id` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `transfer_routes`

Transfer route and capacity

- Optional: `false`
- Primary key: `snapshot_id, source_location_id, destination_location_id`
- Sort by: `source_location_id, destination_location_id`

| column | type | nullable | description |
|---|---|---|---|
| `source_location_id` | `id` | false |  |
| `destination_location_id` | `id` | false |  |
| `transfer_duration_s` | `duration_s` | false |  |
| `capacity_limit` | `int32` | true |  |
| `is_prohibited` | `bool` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `lot_location_rules`

Lot-specific allowed/prohibited location

- Optional: `false`
- Primary key: `snapshot_id, lot_id, step_id, location_id`
- Sort by: `—`

| column | type | nullable | description |
|---|---|---|---|
| `lot_id` | `id` | false |  |
| `product_id` | `id` | false |  |
| `route_id` | `id` | false |  |
| `step_id` | `id` | false |  |
| `location_id` | `id` | false |  |
| `is_prohibited` | `bool` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `macro_transfer_rules`

Macro transfer instruction

- Optional: `false`
- Primary key: `snapshot_id, product_id, route_id, step_id, destination_location_id`
- Sort by: `—`

| column | type | nullable | description |
|---|---|---|---|
| `product_id` | `id` | false |  |
| `route_id` | `id` | false |  |
| `step_id` | `id` | false |  |
| `destination_location_id` | `id` | false |  |
| `status` | `id` | false |  |
| `is_cancelled` | `bool` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `step_location_rules`

Step location permit/prohibit rule

- Optional: `false`
- Primary key: `snapshot_id, product_id, route_id, step_id, location_id`
- Sort by: `—`

| column | type | nullable | description |
|---|---|---|---|
| `product_id` | `id` | false |  |
| `route_id` | `id` | false |  |
| `step_id` | `id` | false |  |
| `location_id` | `id` | false |  |
| `is_permitted` | `bool` | false |  |
| `is_prohibited` | `bool` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `schedule_events`

Schedule output event; interval [starts_at,ends_at)

- Optional: `false`
- Primary key: `snapshot_id, event_id`
- Sort by: `tool_id, starts_at, lot_id`
- Partition by: `schedule_flag`

| column | type | nullable | description |
|---|---|---|---|
| `event_id` | `id` | false |  |
| `lot_id` | `id` | false |  |
| `product_id` | `id` | false |  |
| `route_id` | `id` | false |  |
| `step_id` | `id` | false |  |
| `sub_step_id` | `id` | true |  |
| `tool_id` | `id` | false |  |
| `logical_recipe_id` | `id` | true |  |
| `machine_recipe_id` | `id` | true |  |
| `batch_id` | `id` | true |  |
| `cast_id` | `id` | true |  |
| `wafer_count` | `int32` | false |  |
| `starts_at` | `timestamp_us` | false |  |
| `ends_at` | `timestamp_us` | false |  |
| `processing_duration_s` | `duration_s` | true |  |
| `schedule_flag` | `id` | false |  |
| `sequence_index` | `int32` | true |  |
| `lot_location_id` | `id` | true |  |
| `lot_location_group_id` | `id` | true |  |
| `tool_location_id` | `id` | true |  |
| `tool_location_group_id` | `id` | true |  |
| `aux_resource_ids` | `string` | true | JSON array in interchange; list<id> in Arrow |
| `sub_lot_type` | `id` | true |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |

### `aux_resource_events`

Auxiliary resource reservation/event output

- Optional: `true`
- Primary key: `snapshot_id, aux_resource_id, tool_id, starts_at, event_code`
- Sort by: `aux_resource_id, starts_at`

| column | type | nullable | description |
|---|---|---|---|
| `aux_resource_id` | `id` | false |  |
| `tool_id` | `id` | false |  |
| `event_code` | `id` | false |  |
| `starts_at` | `timestamp_us` | false |  |
| `ends_at` | `timestamp_us` | false |  |
| `snapshot_id` | `id` | false | Immutable input snapshot id |
| `source_row_hash` | `string` | true | Hash of the source row for audit/replay |
