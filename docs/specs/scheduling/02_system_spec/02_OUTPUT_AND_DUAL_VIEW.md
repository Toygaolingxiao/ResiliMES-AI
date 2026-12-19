# 第 2 册 · 输出契约与双视角式样（ScheduleOutput & Dual Views）

> **状态（2026-12-19）**：模块边界以 `docs/ARCHITECTURE.md` 为准。契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集。约束语义以 12 机制 + 约束表为准，旧 33 类编号只作 legacy 追溯。本文件是系统式样，不表示规则 `schedule()` 已写出完整机台时间轴。

- **所属规格**：`SCHED-SS-v2.4` / 第 2 册（契约版本 `scheduling.io/v2`）
- **覆盖要件**：`REQ-F-08~12`、`REQ-F-24`、`REQ-NF-02`
- **协同基线**：`resilimes/schema/catalog.py` 输出表（`schedule_events`、`aux_resource_events`），本规格以 `v2` 为主并完整吸收 `v1` 全部 25 列

---

## 1. ResiliMES 标准排程事件枚举（自有中性命名）

为清晰区分机台甘特上的所有活动并保持完全中性的标准命名，系统定义统一的 `event_kind`（导出列式表时写入 `schedule_flag` / `event_kind`）：

| `event_kind` | 中文含义 | 适用视图 | 计入机台占用 | 说明 |
|---|---|---|---|---|
| **`IN_PROCESS`** | 在制加工（着工中） | 机台 / 批次 | 是 | 断面时刻已在机台运行的作业（不可抢占），带实际开始与预计完工时间 |
| **`FROZEN`** | 冻结区确定排程 | 机台 / 批次 | 是 | 冻结区内锁定机台归属的排程（`commitment = LOCKED`） |
| **`PLANNED`** | 预测区排程 | 机台 / 批次 | 是 | 冻结区外至 24h–72h 视界末端的预测排程（`commitment = ADVISORY`） |
| **`SETUP`** | 换型 / 换线 | 机台 | 是 | 独立起止时间块 `[starts_at_ms, ends_at_ms)`，直接供甘特展示与换型占比统计 |
| **`PM`** | 计划保养 | 机台 | 是（非生产） | 将 PM 作为排程事件块写入甘特（有明确 `starts_at_ms` 与 `ends_at_ms`） |
| **`DOWN`** | 故障停机（UDT） | 机台 | 是（非生产） | 非计划停机/维修区间块 |
| **`BLOCKED`** | 工程 / 报警 / 非排定 / 工艺间隔阻塞 | 机台 | 是（非生产） | `ENG`、`NST`、在线报警阻断区间块，以及前序加工后非零 `interval_time_ms` 对应的工艺间隔块（`reason_code = "process_interval"`） |
| **`SKIPPED`** | 抽检跳过工序 | 批次（可选甘特） | 否 | 零时长事件，用于完整呈现路线轨迹 |
| **`TRANSFER`** | 在途 / 计划搬送 | **仅批次流向视图** | 否 | 记录 `from_location_id → to_location_id` 与 `[starts_at_ms, ends_at_ms)`，供批次甘特显示“搬送中”与路径搬送容量校验 |

---

## 2. `ScheduleOutput` 顶层结构（`scheduling.io/v2`）

`ScheduleOutput` 包含 **8 个不可变区块**（完整伴随表字段见 [22_output_audit_and_summary.md](./tables/22_output_audit_and_summary.md)）。现行 `resilimes/contracts/output.py` 已按这 8 块落地。规则 `schedule()` 在构造接通前可以只填 `meta`、`unscheduled`、`provenance`，其余块为空，计划保持 `DRAFT`。空双视图不得标为 `ACTIVE`。
1. `meta`（计划元信息：`plan_id = YYYYMMDDHHMMSS_mmm`、`parent_plan_id`、`snapshot_id`、`input_hash`、`issued_at_ms`、`valid_until_ms`、`renew_count`、`status`、`engine_mode`、`reject_reason`）
2. `tool_schedules`（**`what-next` 机台时间轴与作业队列视图**）
3. `lot_plans`（**`where-next` 批次流向与搬送计划视图**）
4. `aux_reservations`（辅助资源/光罩占用明细，用于导出 `aux_resource_events`）
5. `qtime_audit`（Q-time 窗口预测松弛与状态审计，含视界末 `LIVE_AT_HORIZON`）
6. `unscheduled`（未排入批次实例 `(lot_id, step_id, pass_count)` 清单与原因码）
7. `diff` & `metrics`（相对上版近期窗口变动率、全视界变动率、物理二次搬送次数、外置统一评分与预期 KPI）
8. `provenance`（求解来源、耗时、退回原因与 explain 三档证据标注）

---

## 3. `what-next` 视图：`tool_schedules[]`（机台时间轴）

每台机台一条 `ToolSchedule(tool_id, tool_group_id, events[])`，其中 `events` 覆盖机台在 `[as_of_ms, as_of_ms + horizon_ms)` 内的所有占用事件（含 `IN_PROCESS / FROZEN / PLANNED / SETUP / PM / DOWN / BLOCKED`），按 `(starts_at_ms, unit_id, event_id)` 升序排列。读取 `what-next` 计划视图时，过滤 `event_kind ∈ {"FROZEN", "PLANNED"}` 及对应 `unit_id` 取队首作业。该视图供 Gantt 与 `validate` 使用。

### `ToolScheduleEvent` 字段定义
| 字段 | 类型 | 必填 | 值域与说明 |
|---|---|---|---|
| `event_id` | `str` | 是 | 本计划内唯一事件 ID |
| `event_kind` | `enum` | 是 | `"IN_PROCESS" \| "FROZEN" \| "PLANNED" \| "SETUP" \| "PM" \| "DOWN" \| "BLOCKED"` |
| `tool_id` / `tool_group_id` / `unit_id` | `str` / `str` / `str\|null` | 是/是/否 | 机台、机群及独立腔体/tube ID（单腔机可填 `"MAIN"`） |
| `load_id` | `str \| null` | 否 | 生产与换型事件必填（合批时同时作为 `batch_id`）；`PM/DOWN/BLOCKED` 为 `null` |
| `lot_members` | `list[LoadLotMember]` | 是 | 生产事件非空（单片长度 1，合批 `>= 2`），每项含 `{lot_id, step_id, sequence, pass_count}`（`pass_count >= 1`），原生支持同 recipe 跨产品/跨工序炉管合批与返工重入；`SETUP/PM/DOWN/BLOCKED` 为空列表 |
| `lot_ids` | `list[str]` | 是 | 与 `[m.lot_id for m in lot_members]` 严格同序一致的便捷索引列表（生产事件非空，`SETUP/PM/DOWN/BLOCKED` 为空列表） |
| `sub_lot_type` | `str \| null` | 否 | 区分量产片与调机片（`"DM"`）等 |
| `logical_recipe_id` / `machine_recipe_id` | `str\|null` | 否 | 生产事件必填；`SETUP` 记录目标 recipe |
| `starts_at_ms` / `ends_at_ms` | `int64` | 是 | 半开区间 `[starts_at_ms, ends_at_ms)`，`starts_at_ms < ends_at_ms` |
| `aux_resource_ids` | `list[str]` | 是 | 占用的物理辅助资源 ID（光罩等） |
| `batch_note` | `enum \| null` | 否 | `null \| "full_batch" \| "max_wait_ship" \| "min_not_met"` |
| `insert_kind` | `enum \| null` | 否 | `null \| "hot_insert" \| "qtime_insert"` |
| `reason_code` | `str` | 是 | 如 `"in_process_lock"` / `"frozen_carry"` / `"process_interval"` / `"pm_calendar"` / `"udt_repair"` / `"qtime_urgent"` / `"heuristic_rank"` / `"solver_opt"` / `"drl_policy"` / `"c04_repin"` |

---

## 4. `where-next` 视图：`lot_plans[]`（批次流向与搬送计划）

每个活跃批次在视界内的轨迹由一组有序 `LotTimelineEvent` 构成（包含生产段 `IN_PROCESS / FROZEN / PLANNED`、跳过段 `SKIPPED` 与搬送段 `TRANSFER`）：

| 字段 | 类型 | 必填 | 值域与说明 |
|---|---|---|---|
| `lot_id` / `step_id` / `sequence` / `pass_count` | `str` / `str` / `int` / `int` | 是 | 批次、工序与返工重入次序标识（`pass_count >= 1`） |
| `event_kind` | `enum` | 是 | `"IN_PROCESS" \| "FROZEN" \| "PLANNED" \| "TRANSFER" \| "SKIPPED"` |
| `load_id` | `str \| null` | 否 | 生产段必填，对应 `ToolScheduleEvent.load_id` |
| `from_location_id` / `to_location_id` | `str \| null` | 否 | `TRANSFER` 段必填（供路径搬送容量校验与批次甘特展示） |
| `target_tool_group_id` / `target_tool_id` / `target_unit_id` | `str \| null` | 否 | 生产段与目标明确的 `TRANSFER` 段必填 `target_tool_group_id / target_tool_id`；多腔机台填 `target_unit_id` |
| `commitment` | `enum` | 是 | `FROZEN` ⇔ `"LOCKED"`；`PLANNED` ⇔ `"ADVISORY"`；`IN_PROCESS` ⇔ `"EXECUTING"` |
| `transport_priority` | `enum \| null` | 否 | `"QTIME_DIRECT" \| "HOT_DIRECT" \| "NORMAL" \| "BUFFER_HOLD"` |
| `starts_at_ms` / `ends_at_ms` | `int64` | 是 | 生产段与 `ToolScheduleEvent` 逐位相等；`TRANSFER` 段为搬送起止时间；`SKIPPED` 允许 `starts_at_ms == ends_at_ms` |
| `retargeted_from_tool_id` | `str \| null` | 否 | 相对上一版为同一 `(lot_id, step_id, pass_count)` 更换了目标机台时填原机台 ID |
| `is_physical_second_transport` | `bool` | 是 | 上一版为 `LOCKED`（已锁定/叫料到旧机台）且本轮同工序实例改派到不同机台时为 `true`（**无论解冻原因是否合法，反映真实物理二次搬送量**） |
| `second_transport_cause` | `enum \| null` | 否 | `is_physical_second_transport == true` 时必填：`"tool_down" \| "pm" \| "qtime_emergency" \| "hot_lot" \| "hold" \| "eligibility" \| "manual_override" \| "other" \| "replan"` |
| `is_unjustified_retarget` | `bool` | 是 | 上一版为 `LOCKED`、本轮改派目标机台且**不在** `carry_over.unfrozen_events` 合法解冻名单中时为 `true`（合法生效计划必为 `false`） |

### 双视图一致性强制规则（`validate.validate_output` 必检）

现行 `validate` 已核对：输出 `input_hash` / `snapshot_id` 与断面一致；生产事件区间非空；`lot_ids` 与 `lot_members` 同序；双视图生产实例集合与字段相等；`unscheduled` 与已排实例互斥。下列 4 条是目标必检，硬约束全量复算见补遗 SPEC-VAL-02。
1. **生产实例双射**：`tool_schedules` 中所有 `event_kind ∈ {"IN_PROCESS", "FROZEN", "PLANNED"}` 展开 `event.lot_members` 得到的 `(m.lot_id, m.step_id, m.pass_count)` 集合，与 `lot_plans` 中同类事件的 `(lot_id, step_id, pass_count)` 集合必须完全相等且无重复（天然支持跨产品/跨工序合批与 24h–72h 内返工重入同一步）。
2. **字段相等**：任意匹配项的 `load_id`、`tool_id == target_tool_id`、`unit_id == target_unit_id`、`event_kind`、`starts_at_ms`、`ends_at_ms` 必须完全相等。
3. **搬送衔接**：相邻生产段之间若 `from_location_id != to_location_id`，必须存在对应 `TRANSFER` 段且满足 `prev.ends_at_ms <= transfer.starts_at_ms` 与 `transfer.ends_at_ms <= next.starts_at_ms`。
4. **互斥性与定时解挂**：`unscheduled` 中任意 `(lot_id, step_id, pass_count)` 以及无限期或视界外解挂的断面 `HELD` 批次不得出现在 `FROZEN / PLANNED` 事件中；带视界内 `hold_release_at_ms` 的 `HELD` 批次若排入，其首个生产事件必须满足 `starts_at_ms >= hold_release_at_ms`。

---

## 5. 向列式输出表的标准导出映射（`v2` 吸收 `v1`）

遵循**底层分表强类型存储、甘特展示层合并渲染**原则，`ScheduleOutput` 导出为以下列式 Parquet/Arrow 输出表（详见 [14_schedule_events.md](./tables/14_schedule_events.md)、[15_lot_plans_and_transfers.md](./tables/15_lot_plans_and_transfers.md)、[22_output_audit_and_summary.md](./tables/22_output_audit_and_summary.md)）：

1. **`schedule_events.parquet`（仅包含生产事件 `IN_PROCESS / FROZEN / PLANNED`）**：
   - 完整保留 `catalog.py` v1 全部 **25 列**（含 11 个 non-nullable 列及 `sub_step_id / cast_id / sequence_index / lot_location_group_id / tool_location_group_id`），在现行 `catalog.py` v1 投影导出模式下 100% 通过 `validate_table(table, "schedule_events")`。
   - `schema/v2` 扩展增加 4 列：`unit_id`、`load_id`、`pass_count`、`processing_duration_ms`，使磁盘 Parquet 也能独立支撑多腔并发校验与返工重入追踪。
2. **`tool_nonprod_events.parquet`（`schema/v2` 新增非生产占用子表，包含 `SETUP / PM / DOWN / BLOCKED`）**：独立存储非生产机台时间块，避免给 `lot_id / step_id` 填 `null`，并自带 `from_logical_recipe_id / to_logical_recipe_id`、`source_instance_id`、`linked_load_id`、`reason_code` 等强类型字段。
3. **`aux_resource_events.parquet`（与 `catalog.py` v1 完全一致）**：导出 `aux_reservations[]` 的光罩/辅助资源占用区间，100% 通过 `validate_table(table, "aux_resource_events")`。
4. **`lot_plans.parquet`、`transfer_events.parquet`、`qtime_audit.parquet`、`unscheduled.parquet`（`schema/v2` 伴随输出表）**：随 `schema/v2` PR 一并注册进 `catalog.py` 接受 `validate_table()` 校验。

| `schedule_events` 列名（仅生产事件） | 来源字段（`ScheduleOutput`） | 转换规则 | 所属版本 |
|---|---|---|---|
| `event_id` | `f"{event.event_id}:{lot_id}"` | 全局唯一，non-nullable | `v1` |
| `lot_id` / `product_id` / `route_id` / `wafer_count` | 生产事件按 `lot_members` 展开关联 `LotStateCut` | 严格 non-nullable，`wafer_count >= 1` | `v1` |
| `step_id` / `sub_step_id` / `sequence_index` | `member.step_id` / `null` / `member.sequence` | `step_id` non-nullable（跨工序合批每行保留各自工序） | `v1` |
| `tool_id` / `logical_recipe_id` / `machine_recipe_id` | `ToolScheduleEvent` | `tool_id` non-nullable | `v1` |
| `batch_id` / `cast_id` | 合批填 `load_id`（单片填 `null`）；`LotStateCut.carrier_id` | 关联物理 FOUP | `v1` |
| `starts_at` / `ends_at` | `epoch_utc + starts_at_ms * 1000` | 转为 `timestamp[us, UTC]` | `v1` |
| `processing_duration_s` | `max(1, round((ends_at_ms - starts_at_ms) / 1000))` | `duration_s`（`int64` 秒，`>= 1`） | `v1` |
| `schedule_flag` | `ToolScheduleEvent.event_kind`（`"IN_PROCESS" \| "FROZEN" \| "PLANNED"`） | Parquet 低基数分区列 | `v1` |
| `lot_location_id` / `lot_location_group_id` | `LotStateCut.location_id` / `LotStateCut.area_id` | 直接映射 | `v1` |
| `tool_location_id` / `tool_location_group_id` | `ToolMaster.location_id` / `ToolMaster.area_id` | 直接映射 | `v1` |
| `aux_resource_ids` / `sub_lot_type` / `snapshot_id` / `source_row_hash` | `ToolScheduleEvent` / `PlanMeta` | 直接映射 | `v1` |
| `unit_id` / `load_id` / `pass_count` / `processing_duration_ms` | `ToolScheduleEvent` / `member.pass_count` | 支撑多腔并发校验、换型关联、跨步合批与毫秒精度 | `v2 扩展` |
