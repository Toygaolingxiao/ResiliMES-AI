# 第 2 册 · 输出契约与双视角式样（ScheduleOutput & Dual Views）

- **所属规格**：`SCHED-SS-v2.2` / 第 2 册（契约版本 `scheduling.io/v2`）
- **覆盖要件**：`REQ-F-08~12`、`REQ-NF-02`
- **协同基线**：`resilimes/schema/catalog.py` 输出表（`schedule_events`、`aux_resource_events`）

---

## 1. ResiliMES 标准排程事件枚举（自有中性命名）

为清晰区分机台甘特上的所有活动并保持完全中性的标准命名，系统定义统一的 `event_kind`（导出列式表时写入 `schedule_flag`）：

| `event_kind` | 中文含义 | 适用视图 | 计入机台占用 | 说明 |
|---|---|---|---|---|
| **`IN_PROCESS`** | 在制加工（着工中） | 机台 / 批次 | 是 | 断面时刻已在机台运行的作业（不可抢占），带实际开始与预计完工时间 |
| **`FROZEN`** | 冻结区确定排程 | 机台 / 批次 | 是 | 冻结区内锁定机台与端口的排程（`commitment = LOCKED`） |
| **`PLANNED`** | 预测区排程 | 机台 / 批次 | 是 | 冻结区外至 24h–72h 视界末端的预测排程（`commitment = ADVISORY`） |
| **`SETUP`** | 换型 / 换线 | 机台 | 是 | 独立起止时间块 `[starts_at_ms, ends_at_ms)`，直接供甘特展示与换型占比统计 |
| **`PM`** | 计划保养 | 机台 | 是（非生产） | 将 PM 作为排程事件块写入甘特（有明确 `starts_at_ms` 与 `ends_at_ms`） |
| **`DOWN`** | 故障停机（UDT） | 机台 | 是（非生产） | 非计划停机/维修区间块 |
| **`BLOCKED`** | 工程 / 报警 / 非排定阻塞 | 机台 | 是（非生产） | `ENG`、`NST` 或在线报警阻断区间块 |
| **`SKIPPED`** | 抽检跳过工序 | 批次（可选甘特） | 否 | 零时长事件，用于完整呈现路线轨迹 |
| **`TRANSFER`** | 在途 / 计划搬送 | **仅批次流向视图** | 否 | 记录 `from_location_id → to_location_id` 与 `[starts_at_ms, ends_at_ms)`，供批次甘特显示“搬送中”与路径搬送容量校验 |

---

## 2. `ScheduleOutput` 顶层结构（`scheduling.io/v2`）

`ScheduleOutput` 包含 **8 个不可变区块**：
1. `meta`（计划元信息：`plan_id = YYYYMMDDHHMMSS_mmm`、`parent_plan_id`、`snapshot_id`、`input_hash`、`issued_at_ms`、`valid_until_ms`、`renew_count`、`status`、`engine_mode`、`reject_reason`）
2. `tool_schedules`（**`what-next` 机台时间轴与作业队列视图**）
3. `lot_plans`（**`where-next` 批次流向与搬送计划视图**）
4. `aux_reservations`（辅助资源/光罩占用明细，用于导出 `aux_resource_events`）
5. `qtime_audit`（Q-time 窗口预测松弛与状态审计）
6. `unscheduled`（未排入批次清单与原因码）
7. `diff` & `metrics`（相对上版变更、变动率、二次搬送与窗口预期指标）
8. `provenance`（求解来源、耗时、退回原因与 P5 三档证据标注）

---

## 3. `what-next` 视图：`tool_schedules[]`（机台时间轴）

每台机台一条 `ToolSchedule(tool_id, tool_group_id, events[])`，其中 `events` 覆盖机台在 `[as_of_ms, as_of_ms + horizon_ms)` 内的所有占用事件（含 `IN_PROCESS / FROZEN / PLANNED / SETUP / PM / DOWN / BLOCKED`），按 `starts_at_ms` 升序排列。P3 派工消费 `what-next` 时，过滤 `event_kind ∈ {"FROZEN", "PLANNED"}` 取队首作业即可。

### `ToolScheduleEvent` 字段定义
| 字段 | 类型 | 必填 | 值域与说明 |
|---|---|---|---|
| `event_id` | `str` | 是 | 本计划内唯一事件 ID |
| `event_kind` | `enum` | 是 | `"IN_PROCESS" \| "FROZEN" \| "PLANNED" \| "SETUP" \| "PM" \| "DOWN" \| "BLOCKED"` |
| `tool_id` / `tool_group_id` / `unit_id` | `str` / `str` / `str\|null` | 是/是/否 | 机台、机群及可选腔体/tube ID |
| `load_id` | `str \| null` | 否 | 生产与换型事件必填（合批时同时作为 `batch_id`）；`PM/DOWN/BLOCKED` 为 `null` |
| `lot_ids` | `list[str]` | 是 | 生产事件非空（单片长度 1，合批 `>= 2`）；`SETUP/PM/DOWN/BLOCKED` 为空列表 |
| `sub_lot_type` | `str \| null` | 否 | 区分量产片与调机片（`"DM"`）等 |
| `step_id` / `sequence` | `str\|null` / `int\|null` | 否 | 生产事件必填 |
| `logical_recipe_id` / `machine_recipe_id` | `str\|null` | 否 | 生产事件必填；`SETUP` 记录目标 recipe |
| `starts_at_ms` / `ends_at_ms` | `int64` | 是 | 半开区间 `[starts_at_ms, ends_at_ms)`，`starts_at_ms < ends_at_ms` |
| `aux_resource_ids` | `list[str]` | 是 | 占用的物理辅助资源 ID（光罩等） |
| `batch_note` | `enum \| null` | 否 | `null \| "full_batch" \| "max_wait_ship" \| "min_not_met"` |
| `insert_kind` | `enum \| null` | 否 | `null \| "hot_insert" \| "qtime_insert"` |
| `reason_code` | `str` | 是 | 如 `"in_process_lock"` / `"frozen_carry"` / `"pm_calendar"` / `"udt_repair"` / `"qtime_urgent"` / `"heuristic_rank"` / `"solver_opt"` / `"drl_policy"` |

---

## 4. `where-next` 视图：`lot_plans[]`（批次流向与搬送计划）

每个活跃批次在视界内的轨迹由一组有序 `LotTimelineEvent` 构成（包含生产段 `IN_PROCESS / FROZEN / PLANNED`、跳过段 `SKIPPED` 与搬送段 `TRANSFER`）：

| 字段 | 类型 | 必填 | 值域与说明 |
|---|---|---|---|
| `lot_id` / `step_id` / `sequence` | `str` / `str` / `int` | 是 | 批次与工序标识 |
| `event_kind` | `enum` | 是 | `"IN_PROCESS" \| "FROZEN" \| "PLANNED" \| "TRANSFER" \| "SKIPPED"` |
| `load_id` | `str \| null` | 否 | 生产段必填，对应 `ToolScheduleEvent.load_id` |
| `from_location_id` / `to_location_id` | `str \| null` | 否 | `TRANSFER` 段必填（供路径搬送容量校验与批次甘特展示） |
| `target_tool_group_id` / `target_tool_id` | `str \| null` | 否 | 生产段与目标明确的 `TRANSFER` 段必填 |
| `commitment` | `enum` | 是 | `FROZEN` ⇔ `"LOCKED"`；`PLANNED` ⇔ `"ADVISORY"`；`IN_PROCESS` ⇔ `"EXECUTING"` |
| `transport_priority` | `enum \| null` | 否 | `"QTIME_DIRECT" \| "HOT_DIRECT" \| "NORMAL" \| "BUFFER_HOLD"` |
| `starts_at_ms` / `ends_at_ms` | `int64` | 是 | 生产段与 `ToolScheduleEvent` 逐位相等；`TRANSFER` 段为搬送起止时间 |
| `retargeted_from_tool_id` | `str \| null` | 否 | 相对上一版是否更换了目标机台 |
| `counts_as_second_transport` | `bool` | 是 | 上版为 `LOCKED`、本轮改派目标机台且不在合法解冻名单中时为 `true` |

### 双视图一致性强制规则（`validate_output` 必检）
1. **生产事件双射**：`tool_schedules` 中所有 `event_kind ∈ {"IN_PROCESS", "FROZEN", "PLANNED"}` 展开的 `(lot_id, step_id)` 集合，与 `lot_plans` 中同类事件的 `(lot_id, step_id)` 集合必须完全相等且无重复。
2. **字段相等**：任意匹配项的 `load_id`、`tool_id == target_tool_id`、`event_kind`、`starts_at_ms`、`ends_at_ms` 必须完全相等。
3. **搬送衔接**：相邻生产段之间若 `from_location_id != to_location_id`，必须存在对应 `TRANSFER` 段且满足 `prev.ends_at_ms <= transfer.starts_at_ms` 与 `transfer.ends_at_ms <= next.starts_at_ms`。
4. **互斥性**：`unscheduled` 或断面 `HELD` 批次不得出现在 `FROZEN / PLANNED` 事件中。

---

## 5. 向列式输出表（`resilimes/schema/`）的标准导出映射

遵循**底层分表强类型存储、甘特展示层合并渲染**原则，`ScheduleOutput` 导出为 3 张职责清晰、完全通过 `validate_table` 校验的 Parquet/Arrow 输出表（甘特图读取前两张按 `(tool_id, starts_at)` 合并即可）：

1. **`schedule_events.parquet`（严格对齐 `catalog.py`，仅包含生产事件 `IN_PROCESS / FROZEN / PLANNED`）**：所有 11 个 non-nullable 列（`event_id, lot_id, product_id, route_id, step_id, tool_id, wafer_count, starts_at, ends_at, schedule_flag, snapshot_id`）全部严格非空，零妥协通过 `validate_table`。
2. **`tool_nonprod_events.parquet`（新增非生产占用子表，包含 `SETUP / PM / DOWN / BLOCKED`）**：独立存储非生产机台时间块，避免给 `lot_id / step_id` 填 `null`，并自带 `from_logical_recipe_id / to_logical_recipe_id`、`pm_instance_id`、`reason_code` 等强类型字段。
3. **`aux_resource_events.parquet`（严格对齐 `catalog.py`）**：导出 `aux_reservations[]` 的光罩/辅助资源占用区间。
4. **`lot_plans` 中的 `TRANSFER` 段**：可另导出为 `transfer_events.parquet`，供批次甘特显示“搬送中”与 `C33` 搬送容量检查。

| `schedule_events` 列名（仅生产事件） | 来源字段（`ScheduleOutput`） | 转换规则 |
|---|---|---|
| `event_id` | `f"{event.event_id}:{lot_id}"` | 全局唯一，non-nullable |
| `lot_id` / `product_id` / `route_id` / `wafer_count` | 生产事件按 `lot_ids` 展开关联 `LotStateCut` | 严格 non-nullable，`wafer_count >= 1` |
| `step_id` / `tool_id` / `logical_recipe_id` / `machine_recipe_id` | `ToolScheduleEvent` | `step_id`、`tool_id` 严格 non-nullable |
| `batch_id` | 合批生产事件填 `load_id`，单片填 `null` | — |
| `starts_at` / `ends_at` | `epoch_utc + starts_at_ms * 1000` | 转为 `timestamp[us, UTC]` |
| `processing_duration_s` | `round((ends_at_ms - starts_at_ms) / 1000)` | `int64` 秒 |
| `schedule_flag` | `ToolScheduleEvent.event_kind`（`"IN_PROCESS" \| "FROZEN" \| "PLANNED"`） | Parquet 低基数分区列 |
| `lot_location_id` / `tool_location_id` | `LotStateCut.location_id` / `ToolMaster.location_id` | 直接映射 |
| `aux_resource_ids` / `sub_lot_type` / `snapshot_id` | `ToolScheduleEvent` / `PlanMeta` | 直接映射 |
