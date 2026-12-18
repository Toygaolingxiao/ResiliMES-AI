# 分表 14 · 机台排程事件输出表（`schedule_events` + `tool_nonprod_events` + `aux_resource_events`）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **架构原则（底层分表存储、甘特视图合并渲染；`v2` 为主并完整吸收 `catalog.py` v1 全部 25 列）**：
  - **`schedule_events.parquet`**：**仅存储生产事件**（`IN_PROCESS / FROZEN / PLANNED`），完整保留 `catalog.py` v1 全部 **25 列**（含全部 11 个 non-nullable 列及 `sub_step_id / cast_id / sequence_index / lot_location_group_id / tool_location_group_id`），在 `schema/v2` 下再增 4 个扩展列（`unit_id / load_id / pass_count / processing_duration_ms`）。在 `feat(schema)` PR 合并前，按 `v1` 精确 25 列投影导出时 100% 通过现有 `validate_table(table, "schedule_events")`。
  - **`tool_nonprod_events.parquet`（`schema/v2` 新增子表）**：独立存储非生产机台占用事件（`SETUP / PM / DOWN / BLOCKED`），避免给生产字段填 `null`，并携带专属强类型字段。
  - **`aux_resource_events.parquet`**：与 `catalog.py` v1 完全一致，存储光罩等辅助资源占用区间，100% 通过 `validate_table(table, "aux_resource_events")`。
  - 甘特前端与分析层读取 `schedule_events` + `tool_nonprod_events` 按 `(tool_id, starts_at)` 合并渲染，展示完整全事件时间轴。

---

## 1. `schedule_events.parquet`（纯生产事件，完整吸收 `v1` 25 列 + `v2` 4 列）

- **主键（PK）**：`(snapshot_id, event_id)`
- **排序键（Sort By）**：`tool_id, starts_at, lot_id`
- **分区键（Partition By）**：`schedule_flag`

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 版本归属 | 单位 / 值域 | 业务定义与用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | **否** | `v1` | `YYYYMMDDHHMMSS_mmm` | 产生该计划的输入断面版本 | `"20261214004000_000"` |
| `event_id` | 事件唯一 ID | `id` | `str` | PK | **否** | `v1` | 计划内全局唯一 | 合批展开为多行时按 `f"{load_id}:{lot_id}"` 唯一标识 | `"LD-0042:LOT-1001"` |
| `lot_id` | 批次编号 | `id` | `str` | FK → `lot_state_cut` | **否** | `v1` | 非空字符串 | 正在加工或排程的批次 ID | `"LOT-1001"` |
| `product_id` | 产品编号 | `id` | `str` | — | **否** | `v1` | 非空字符串 | 关联产品 | `"PROD-A28"` |
| `route_id` | 工艺路线编号 | `id` | `str` | — | **否** | `v1` | 非空字符串 | 关联路线 | `"ROUTE-A28-MAIN"` |
| `step_id` | 工序 ID | `id` | `str` | FK → `route_steps` | **否** | `v1` | 非空字符串 | 对应 `route_steps.step_id` | `"L1-LITHO-010"` |
| `sub_step_id` | 子工序 ID | `id` | `str \| None` | — | 是 | `v1` | 可空 | 吸收 `v1` 列，存在子步时填写，否则为 `null` | `null` |
| `tool_id` | 机台编号 | `id` | `str` | FK → `tools` | **否** | `v1` | 非空字符串 | 占用机台 ID | `"LITHO-02"` |
| `logical_recipe_id` | 逻辑 Recipe | `id` | `str \| None` | — | 是 | `v1` | 可空 | 换型校验依据 | `"LRCP-A28-L1"` |
| `machine_recipe_id` | 物理 Recipe | `id` | `str \| None` | — | 是 | `v1` | 可空 | EAP 下发依据 | `"MRCP-ASML-A28L1"` |
| `batch_id` | 合批编号 | `id` | `str \| None` | — | 是 | `v1` | 合批填 `load_id`；单片填 `null` | 统计合批率与满批率（对应 M04 `batch.lot_limit` / `batch.wafer_limit`） | `null` |
| `cast_id` | 载具（FOUP）编号 | `id` | `str \| None` | — | 是 | `v1` | 可空 | 吸收 `v1` 列，对应 `LotStateCut.carrier_id` | `"FOUP-A1024"` |
| `wafer_count` | 晶圆片数 | `int32` | `int` | — | **否** | `v1` | `>= 1` | 统计片数吞吐与合批总片数 | `25` |
| `starts_at` | 开始时间 | `timestamp[us, UTC]` | `int` (`starts_at_ms`) | — | **否** | `v1` | 半开区间左端点 | `epoch_utc + starts_at_ms * 1000` | `2026-12-14T00:45:00Z` |
| `ends_at` | 结束时间 | `timestamp[us, UTC]` | `int` (`ends_at_ms`) | — | **否** | `v1` | 严格 `> starts_at` | 半开区间右端点 | `2026-12-14T01:30:00Z` |
| `processing_duration_s` | 加工时长（秒） | `duration_s` (`int64`) | `int` | — | 是 | `v1` | `>= 1`（整秒） | 按 `max(1, round((ends_at_ms - starts_at_ms) / 1000))` 计算，避免短事件舍入为 0 | `2700` |
| `schedule_flag` | 生产事件标志 | `id` | `str` | Partition | **否** | `v1` | `"IN_PROCESS" \| "FROZEN" \| "PLANNED"` | P3 消费 `what-next` 队首取 `FROZEN` 与 `PLANNED` | `"FROZEN"` |
| `sequence_index` | 工序顺序号 | `int32` | `int \| None` | — | 是 | `v1` | `>= 0` | 吸收 `v1` 列，对应 `route_steps.sequence` | `12` |
| `lot_location_id` | 批次位置 ID | `id` | `str \| None` | — | 是 | `v1` | 可空 | 对应 `LotStateCut.location_id` | `"LOC-F1-B02"` |
| `lot_location_group_id` | 批次位置区域组 | `id` | `str \| None` | — | 是 | `v1` | 可空 | 吸收 `v1` 列，对应 `LotStateCut.area_id` | `"BAY-DEP-B"` |
| `tool_location_id` | 机台位置 ID | `id` | `str \| None` | — | 是 | `v1` | 可空 | 对应 `ToolMaster.location_id` | `"LOC-F1-B03"` |
| `tool_location_group_id` | 机台位置区域组 | `id` | `str \| None` | — | 是 | `v1` | 可空 | 吸收 `v1` 列，对应 `ToolMaster.area_id` | `"BAY-LITHO-A"` |
| `aux_resource_ids` | 占用辅助资源 | `list<string>`（Arrow）/ JSON（CSV） | `tuple[str, ...]` | — | 是 | `v1` | 列表或 `null` | 光罩副本 ID 列表 | `["RET-A28-L1-1"]` |
| `sub_lot_type` | 批次子类型 | `id` | `str \| None` | — | 是 | `v1` | `"PROD" \| "ENG" \| "DM" \| "PILOT"` | 识别调机片（`DM`）等 | `"PROD"` |
| `source_row_hash` | 审计哈希 | `utf8` | `str \| None` | — | 是 | `v1` | 可空 | PROVENANCE 审计列 | `"sha256:..."` |
| `unit_id` | 占用腔体 / Tube ID | `id` | `str \| None` | — | 是 | **`v2 扩展`** | 属于 `tools.unit_ids`（单腔填 `"MAIN"`） | 保留多腔排程归属，使持久化文件也能独立验证单腔不重叠 | `"CH-A"` |
| `load_id` | 作业 Load ID | `id` | `str` | — | 否 | **`v2 扩展`** | 非空 | 单片与合批均填 `load_id`，供 `tool_nonprod_events.linked_load_id` 与双视图精确关联 | `"LD-0042"` |
| `pass_count` | 工序重入次序号 | `int32` | `int` | — | 否 | **`v2 扩展`** | `>= 1` | 与 `(lot_id, step_id)` 构成双视图唯一键（支持返工重入） | `1` |
| `processing_duration_ms` | 精确加工时长（毫秒） | `int64` | `int` | — | 否 | **`v2 扩展`** | `> 0`（毫秒） | 保留毫秒精度，与 `ends_at_ms - starts_at_ms` 严格一致 | `2700000` |

---

## 2. `tool_nonprod_events.parquet`（`schema/v2` 非生产机台占用子表）

- **主键（PK）**：`(snapshot_id, event_id)`
- **排序键（Sort By）**：`tool_id, starts_at`
- **分区键（Partition By）**：`event_kind`

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 可空 | 说明 | 示例值 |
|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | 否 | 关联输入断面 | `"20261214004000_000"` |
| `event_id` | 事件唯一 ID | `id` | 否 | 计划内全局唯一 | `"NP-0018"` |
| `event_kind` | 非生产事件类型 | `id` | 否 | `"SETUP" \| "PM" \| "DOWN" \| "BLOCKED"` | `"SETUP"` |
| `tool_id` / `unit_id` | 机台 / 腔体 ID | `id` | 否/是 | 占用机台与可选子单元（整机停机填 `null`） | `"LITHO-02"` / `"MAIN"` |
| `starts_at` / `ends_at` | 起止时间 | `timestamp[us, UTC]` | 否 | 半开区间 `[starts_at, ends_at)`，`starts_at < ends_at` | `00:35Z` / `00:45Z` |
| `duration_ms` | 占用时长（毫秒） | `int64` | 否 | `> 0`，等于 `ends_at_ms - starts_at_ms` | `600000` |
| `linked_load_id` | 关联作业 ID | `id` | 是 | `SETUP` 必填（指向紧随其后的生产 `load_id`）；`reason_code == "process_interval"` 的 `BLOCKED` 必填（指向紧接其前的前序生产 `load_id`） | `"LD-0042"` |
| `from_logical_recipe_id` / `to_logical_recipe_id` | 前后 Recipe | `id` | 是 | `SETUP` 专用，供换型审计 | `"LRCP-B14"` / `"LRCP-A28"` |
| `source_instance_id` | 来源实例 ID | `id` | 是 | `PM` 填保养 `instance_id`；`DOWN/BLOCKED` 填故障/报警 ID（`process_interval` 填 `null`） | `"PM-LITHO02-20261214-01"` |
| `reason_code` | 原因码 | `id` | 否 | 如 `"recipe_setup" / "process_interval" / "pm_calendar" / "udt_repair" / "eng_block"` | `"recipe_setup"` |
| `source_row_hash` | 审计哈希 | `utf8` | 是 | PROVENANCE 列 | `"sha256:..."` |

---

## 3. `aux_resource_events.parquet`（光罩等辅助资源占用表，与 `catalog.py` v1 一致）

- **主键（PK）**：`(snapshot_id, aux_resource_id, tool_id, starts_at, event_code)`
- **字段**：`snapshot_id`、`aux_resource_id`、`tool_id`、`event_code`（值域 `"MOUNT" | "IN_USE"`）、`starts_at`、`ends_at`、`source_row_hash`。
- **`MOUNT` 语义**：跨机台换装时生成 `event_code = "MOUNT"`，区间为 `[next.starts_at - mount_ms, next.starts_at)`；该区间同时占用目标机台 1 个 `tools.aux_inventory_capacity` 槽位，可与机台 `SETUP` 并行重叠，不额外生成 `tool_nonprod_events` 阻塞块。

---

## 4. 表级校验规则

1. **单腔与整机两级并发校验**：合并 `schedule_events`（按 `load_id` 去重为 Load 级）与 `tool_nonprod_events` 后：
   - 同一具体 `(tool_id, unit_id)` 任意时刻同时重叠的占用数 **`<= 1`**；
   - 同一整机 `tool_id` 任意时刻同时重叠的生产/换型 Load 数 **`<= tools.max_parallel_count`**；
   - 生产与换型事件不得与覆盖该机台/腔体的 `PM / DOWN / BLOCKED`（按 `semantics_flag`）冲突。
2. **工艺间隔与换型紧邻（对应 M05 `tool_state.setup`）**：同一 `(tool_id, unit_id)` 上前序 `interval_time_ms > 0` 时，`BLOCKED(reason_code="process_interval")` 紧接其 `linked_load_id` 完工之后（`interval.starts_at_ms == prev.ends_at_ms`）；任意 `SETUP` 紧接其 `linked_load_id` 对应生产事件之前（`setup.ends_at_ms == next.starts_at_ms`），且 `interval.ends_at_ms <= setup.starts_at_ms`（无换型时 `<= next.starts_at_ms`）。
3. **双视图一致**：`schedule_events` 全部行按 `(lot_id, step_id, pass_count)` 必须与分表 15 `lot_plans` 的生产段逐项一一匹配（支持跨工序合批与返工重入）。
4. **辅助资源互斥与挂载容量**：合并 `aux_resource_events` 的 `MOUNT` 与 `IN_USE` 区间，同一 `aux_resource_id` 全厂无重叠，且任意时刻单台 `tool_id` 同时重叠记录数 `<= tools.aux_inventory_capacity`。
