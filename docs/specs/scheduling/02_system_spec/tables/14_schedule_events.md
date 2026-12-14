# 分表 14 · 机台排程事件输出表（`schedule_events` + `tool_nonprod_events` + `aux_resource_events`）

- **架构原则（底层分表存储、甘特视图合并渲染）**：
  - **`schedule_events.parquet`**：严格对齐 `resilimes/schema/catalog.py`，**仅存储生产事件**（`IN_PROCESS / FROZEN / PLANNED`），全部 11 个 non-nullable 列严格非空，100% 通过 `validate_table`。
  - **`tool_nonprod_events.parquet`**：独立存储非生产机台占用事件（`SETUP / PM / DOWN / BLOCKED`），避免给生产字段填 `null`，并携带专属强类型字段。
  - **`aux_resource_events.parquet`**：严格对齐 `catalog.py`，存储光罩等辅助资源占用区间。
  - 甘特前端与分析层读取 `schedule_events` + `tool_nonprod_events` 按 `(tool_id, starts_at)` 合并渲染，展示完整全事件时间轴。

---

## 1. `schedule_events.parquet`（纯生产事件，严格对齐 `catalog.py`）

- **主键（PK）**：`(snapshot_id, event_id)`
- **排序键（Sort By）**：`tool_id, starts_at, lot_id`
- **分区键（Partition By）**：`schedule_flag`

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 单位 / 值域 | 业务定义与用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | **否** | `YYYYMMDDHHMMSS_mmm` | 产生该计划的输入断面版本 | `"20261214004000_000"` |
| `event_id` | 事件唯一 ID | `id` | `str` | PK | **否** | 计划内全局唯一 | 合批展开为多行时按 `f"{load_id}:{lot_id}"` 唯一标识 | `"LD-0042:LOT-1001"` |
| `schedule_flag` | 生产事件标志 | `id` | `str` | Partition | **否** | `"IN_PROCESS" \| "FROZEN" \| "PLANNED"` | P3 消费 `what-next` 队首取 `FROZEN` 与 `PLANNED` | `"FROZEN"` |
| `lot_id` | 批次编号 | `id` | `str` | FK → `lot_state_cut` | **否** | 非空字符串 | 正在加工或排程的批次 ID | `"LOT-1001"` |
| `product_id` | 产品编号 | `id` | `str` | — | **否** | 非空字符串 | 关联产品 | `"PROD-A28"` |
| `route_id` | 工艺路线编号 | `id` | `str` | — | **否** | 非空字符串 | 关联路线 | `"ROUTE-A28-MAIN"` |
| `step_id` | 工序 ID | `id` | `str` | FK → `route_steps` | **否** | 非空字符串 | 对应 `route_steps.step_id` | `"L1-LITHO-010"` |
| `tool_id` | 机台编号 | `id` | `str` | FK → `tools` | **否** | 非空字符串 | 占用机台 ID | `"LITHO-02"` |
| `wafer_count` | 晶圆片数 | `int32` | `int` | — | **否** | `>= 1` | 统计片数吞吐与合批总片数 | `25` |
| `starts_at` | 开始时间 | `timestamp[us, UTC]` | `int` (`starts_at_ms`) | — | **否** | 半开区间左端点 | `epoch_utc + starts_at_ms * 1000` | `2026-12-14T00:45:00Z` |
| `ends_at` | 结束时间 | `timestamp[us, UTC]` | `int` (`ends_at_ms`) | — | **否** | 严格 `> starts_at` | 半开区间右端点 | `2026-12-14T01:30:00Z` |
| `processing_duration_s` | 加工时长（秒） | `duration_s` (`int64`) | `int` | — | 是 | `> 0`（整秒） | 对齐 `catalog.py` 整秒时长列 | `2700` |
| `logical_recipe_id` / `machine_recipe_id` | 逻辑 / 物理 Recipe | `id` | `str \| None` | — | 是 | 可空 | 换型校验与 EAP 下发依据 | `"LRCP-A28-L1"` / `"MRCP-ASML-A28L1"` |
| `batch_id` | 合批编号 | `id` | `str \| None` | — | 是 | 合批填 `load_id`；单片填 `null` | 统计合批率与满批率（对应 `C01`） | `null` |
| `sub_lot_type` | 批次子类型 | `id` | `str \| None` | — | 是 | `"PROD" \| "ENG" \| "DM" \| "PILOT"` | 识别调机片（`DM`）等 | `"PROD"` |
| `lot_location_id` / `tool_location_id` | 批次/机台位置 | `id` | `str \| None` | — | 是 | 可空 | 搬送核算与区域负荷 | `"LOC-F1-B02"` / `"LOC-F1-B03"` |
| `aux_resource_ids` | 占用辅助资源 | `string` / `list<id>` | `tuple[str, ...]` | — | 是 | JSON 数组或 Arrow list | 光罩副本 ID 列表 | `["RET-A28-L1-1"]` |
| `source_row_hash` | 审计哈希 | `utf8` | `str \| None` | — | 是 | 可空 | 对齐 `catalog.py` PROVENANCE 列 | `"sha256:..."` |

---

## 2. `tool_nonprod_events.parquet`（非生产机台占用子表）

- **主键（PK）**：`(snapshot_id, event_id)`
- **排序键（Sort By）**：`tool_id, starts_at`
- **分区键（Partition By）**：`event_kind`

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 可空 | 说明 | 示例值 |
|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | 否 | 关联输入断面 | `"20261214004000_000"` |
| `event_id` | 事件唯一 ID | `id` | 否 | 计划内全局唯一 | `"NP-0018"` |
| `event_kind` | 非生产事件类型 | `id` | 否 | `"SETUP" \| "PM" \| "DOWN" \| "BLOCKED"` | `"SETUP"` |
| `tool_id` / `unit_id` | 机台 / 腔体 ID | `id` | 否/是 | 占用机台与可选子单元 | `"LITHO-02"` / `"MAIN"` |
| `starts_at` / `ends_at` | 起止时间 | `timestamp[us, UTC]` | 否 | 半开区间 `[starts_at, ends_at)` | `00:35Z` / `00:45Z` |
| `duration_s` | 占用时长（秒） | `duration_s` (`int64`) | 否 | `> 0` | `600` |
| `linked_load_id` | 关联作业 ID | `id` | 是 | `SETUP` 必填，指向紧随其后的生产 `load_id` | `"LD-0042"` |
| `from_logical_recipe_id` / `to_logical_recipe_id` | 前后 Recipe | `id` | 是 | `SETUP` 专用，供换型审计 | `"LRCP-B14"` / `"LRCP-A28"` |
| `source_instance_id` | 来源实例 ID | `id` | 是 | `PM` 填保养 `instance_id`；`DOWN/BLOCKED` 填故障/报警 ID | `"PM-LITHO02-20261214-01"` |
| `reason_code` | 原因码 | `id` | 否 | 如 `"recipe_setup" / "pm_calendar" / "udt_repair" / "eng_block"` | `"recipe_setup"` |

---

## 3. `aux_resource_events.parquet`（光罩等辅助资源占用表，对齐 `catalog.py`）

- **主键（PK）**：`(snapshot_id, aux_resource_id, tool_id, starts_at, event_code)`
- **字段**：`snapshot_id`、`aux_resource_id`、`tool_id`、`event_code ("MOUNT" | "IN_USE")`、`starts_at`、`ends_at`、`source_row_hash`。

---

## 4. 表级校验规则

1. **机台槽位不重叠**：合并 `schedule_events` 与 `tool_nonprod_events` 后，同一 `(tool_id, unit_id)` 同时重叠的占用事件数 `<= tools.max_parallel_count`，且生产/换型事件不得与 `PM / DOWN / BLOCKED` 重叠。
2. **换型紧邻**：任意 `SETUP` 必须紧接其 `linked_load_id` 对应的生产事件之前（`setup.ends_at == prod.starts_at`）。
3. **双视图一致**：`schedule_events` 全部行必须与分表 15 `lot_plans` 的生产段逐项匹配。
