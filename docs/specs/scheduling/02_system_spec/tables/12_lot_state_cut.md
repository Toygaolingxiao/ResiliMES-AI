# 分表 12 · 批次实时动态断面（`lot_state_cut` 及 `catalog.py:lots` 映射）

> **状态（2026-12-19）**：模块边界以 `docs/ARCHITECTURE.md` 为准。契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集。约束语义以 12 机制 + 约束表为准。`what-next` / `where-next` 是 `ScheduleOutput` 的两个视图。本文件是分表字段定义，不表示规则 `schedule()` 已写出完整机台时间轴。

- **表名 / 对象**：`ScheduleInput.fab_cut.lot_states`（由持久化交换表 `catalog.py:lots` 结合实时状态裁定生成；归档时可导出为 `lot_state_cut.parquet`）
- **类别**：动态断面（每次排程由 `CutBuilder` 生成；只含当前物理态、正交返工属性、前道执行记录与三级物理位置，后续 24h–72h 工艺步骤由排程器按需查共享 `route_steps.parquet` 缓存）
- **主键（PK）**：`(snapshot_id, lot_id)`
- **排序键（Sort By）**：`lot_id`

---

## 1. 运行态 `LotStateCut` 项目定义

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | 否 | `YYYYMMDDHHMMSS_mmm` | 关联本次排程断面 | `"20261214004000_000"` |
| `lot_id` | 批次编号 | `id` | `str` | PK | 否 | 全厂唯一字符串 | 活跃在制批次 ID（终态批次已在第 3 步按 M01 `eligibility.lot_lifecycle` 剔除） | `"LOT-1001"` |
| `product_id` | 产品编号 | `id` | `str` | FK → `route_steps` | 否 | 非空字符串 | 查路线与工时矩阵主键 | `"PROD-A28"` |
| `route_id` | 工艺路线编号 | `id` | `str` | FK → `route_steps` | 否 | 非空字符串 | 当前所处工艺路线（主路线/返工路线/分支路线） | `"ROUTE-A28-MAIN"` |
| `wafer_count` | 批次片数 | `int32` | `int` | — | 否 | `>= 1`（常见 1–25） | 查 `process_time_matrix` 与合批片数上限 `max_batch_wafers` | `25` |
| `carrier_id` | 载具（FOUP）编号 | `id` | `str \| None` | — | 是 | 物理载具 ID（对应 `schedule_events.cast_id`） | 300mm 物理搬运与装入 Load Port 的最小实体，供 MCS 绑定端口与 Stocker 占库统计 | `"FOUP-A1024"` |
| `carrier_type` | 载具（FOUP）类型 | `id` | `str \| None` | — | 是 | 如 `"FOUP_STD" \| "FOUP_CU" \| "FOUP_FRONT"` | 与 `tool_ports.allowed_carrier_types` 核对端口兼容性（防金属/非金属交叉污染） | `"FOUP_STD"` |
| `sub_lot_type` | 批次子类型 | `id` | `str` | — | 否 | `"PROD" \| "ENG" \| "DM" \| "PILOT"` | 区分量产片、工程片、调机片（`DM`）与先导片（`PILOT`），参与 M01 `eligibility.inhibit` 禁用匹配 | `"PROD"` |
| `order_class` | 订单等级 | `id` | `str` | — | 否 | `"VIP" \| "HOT" \| "NORMAL"` 等 | 业务优先级别 | `"HOT"` |
| `priority_tier` | 优先度层级 | `int32` | `int` | — | 否 | `0=VIP, 1=HOT, 2=NORMAL` | 数值化层级，与 priority `PriorityView` 一致 | `1` |
| `lifecycle` | 批次物理四态（互斥） | `id` | `str` | — | 否 | `"IN_PROCESS" \| "IN_TRANSIT" \| "WAITING" \| "HELD"` | 纯物理执行态（见第 1 册 §1.2）；返工作为正交属性表达，不与物理态互斥 | `"WAITING"` |
| `current_step_id` | 当前工序 ID | `id` | `str` | FK → `route_steps` | 否 | 必须存在于路线中 | 批次正在做或即将做的工序 ID | `"L1-LITHO-010"` |
| `current_sequence` | 当前顺序号 | `int32` | `int` | — | 否 | `>= 0` | 对应 `route_steps.sequence` | `12` |
| `pass_count` | 当前步重入次序号 | `int32` | `int` | — | 否 | `>= 1`（首次为 `1`，返工重入递增） | 与 `(lot_id, step_id)` 共同构成双视图生产事件唯一实例键（遵循 PR #208 规则 5） | `1` |
| `current_tool_id` | 当前占用机台 | `id` | `str \| None` | FK → `tools` | 是 | `IN_PROCESS` 必填，其余可空 | 正在加工该批次的机台 ID | `null` |
| `current_unit_id` | 当前占用腔体/Tube | `id` | `str \| None` | — | 是 | `IN_PROCESS` 可填 | 正在加工的具体腔体/炉管 | `null` |
| `process_started_at_ms` | 当前步开工时刻 | `int64` | `int \| None` | — | 是 | `IN_PROCESS` 必填（`<= as_of_ms`） | 用于精确计算在制剩余工时、预计完工时间及判断是否上报延迟 | `null` |
| `earliest_ready_at_ms` | 本步最早可开工时刻 | `int64` | `int` | — | 否 | `>= as_of_ms` | 综合放行时间、在途预计到达时刻、解挂/返工处置时间后的最早开工点 | `14400000` |
| `due_at_ms` | 批次交期 | `int64` | `int \| None` | — | 是 | 毫秒或 `null` | 订单承诺交期，用于计算 `due_slack` 与临界比 CR | `180000000` |
| `remaining_raw_ms` | 剩余全路线标准工时 | `int64` | `int` | — | 否 | `>= 0`（毫秒） | 从当前步到全路线完工的剩余标准加工总时长 | `92400000` |
| `last_step_id` | 前道已完成工序 ID | `id` | `str \| None` | — | 是 | 首步刚释放时为 `null` | 支撑 `WAITING/IN_TRANSIT` 追溯前道来源与 Q-time 起点 | `"L1-DEP-009"` |
| `last_tool_id` | 前道执行机台 ID | `id` | `str \| None` | FK → `tools` | 是 | 首步为 `null` | 用于号机记忆追踪与质量/异常溯源 | `"DEP-03"` |
| `last_logical_recipe_id` | 前道执行 Recipe | `id` | `str \| None` | — | 是 | 首步为 `null` | 供前后道关联工艺规则查验 | `"LRCP-DEP-A28"` |
| `last_finished_at_ms` | 前道完工时刻 | `int64` | `int \| None` | — | 是 | `<= as_of_ms` 或 `null` | 计算当前等待时长（`as_of_ms - last_finished_at_ms`）与 Q-time 已消耗时间 | `13920000` |
| `building_id` | 当前所在厂房/栋号 | `id` | `str` | — | 否 | 非空字符串 | 跨栋搬送一级位置键（须与 `locations[location_id]` 一致） | `"FAB1"` |
| `area_id` | 当前所在 Bay/区域 | `id` | `str` | — | 否 | 非空字符串 | 跨区/同区默认搬送二级位置键（须与 `locations[location_id]` 一致） | `"BAY-DEP-B"` |
| `location_id` | 当前精确位置编码 | `id` | `str` | FK → `locations` | 否 | 非空字符串 | Stocker/Port 编码，查 `transfer_routes` 的 `source_location_id` | `"LOC-F1-B02"` |
| `hold_status` | 挂起状态码 | `id` | `str \| None` | — | 是 | `lifecycle == "HELD"` 必填 | 如 `"ENG_HOLD" \| "QTIME_HOLD" \| "REWORK_HOLD" \| "MANUAL_HOLD"` | `null` |
| `hold_reason` | 挂起原因说明 | `utf8` | `str \| None` | — | 是 | 可空 | 供 explain 解释展示 | `null` |
| `hold_release_at_ms` | 预计解挂时刻 | `int64` | `int \| None` | — | 是 | `>= as_of_ms` 或 `null` | `v1` 启用 M02 `window.hold` 定时解挂：`lifecycle == "HELD"` 且 `hold_release_at_ms < as_of_ms + horizon_ms` 时保留为可排对象，设 `earliest_ready_at_ms = max(as_of_ms, hold_release_at_ms)`；为 `null` 或 `>= as_of_ms + horizon_ms` 时按 `EXCL_CUT_HELD` 移出可排集合 | `null` |
| `is_in_rework` | 是否处于返工态（正交属性） | `bool` | `bool` | — | 否 | `true / false` | 标记该批次当前处于返工路线或故障中断重做中（可与任意物理 `lifecycle` 组合） | `false` |
| `rework_count` | 已返工次数 | `int32` | `int` | — | 否 | `0 <= rework_count <= rework_limit` | 防止无限返工循环 | `0` |
| `rework_limit` | 允许返工上限 | `int32` | `int` | — | 否 | `>= 0` | 路线/产品允许的最大返工次数 | `2` |
| `flow_stack` | 返工 / 分支栈帧（`M03 `route.branch_return` / M03 `route.rework_return``） | `list<struct>` | `tuple[FlowFrame, ...]` | — | 否 | 主路线为空 `[]` | 记录 `(kind ∈ {"rework","branch"}, entry_route_id, entry_step_id, return_step_id)` | `[]` |
| `pilot_flag` | 是否先导片 | `bool` | `bool` | — | 否 | `true / false` | 标记 Pilot Lot（对应 M04 `capacity.segment_block` 扩展） | `false` |
| `pilot_segment_id` | 先导段 ID | `id` | `str \| None` | — | 是 | `pilot_flag == true` 可填 | 关联 Pilot 阻塞段 | `null` |
| `pilot_start_tool_id` | 先导片起始机台（`v1` 吸收） | `id` | `str \| None` | — | 是 | 可空 | 吸收 `catalog.py:lots` 字段，供 `M01 `eligibility.location.*` / M04 `capacity.segment_block`` 使用 | `null` |
| `remembered_tools` | 专用机台记忆映射 | `map<id, id>` | `dict[str, str]` | — | 否 | 可为空 `{}` | `{dedication_group_id: tool_id}`，对应 M07 `dedication.linked_steps` 号机记忆 | `{"DED-LITHO-L1": "LITHO-02"}` |
| `candidate_tool_ids` | 本步候选机台清单 | `list<id>` | `tuple[str, ...]` | FK → `tools` | 否 | 可为空元组 | REQ-F-27：由 `dataplat` 在第 3 步按路线、资格、禁用、专用、返工绑定整理完成。空集表示无合格机台，记 `EXCL_CUT_NO_ELIGIBLE_TOOL`。`schedule` 与 `validate` 只查这份清单 | `("LITHO-01", "LITHO-02")` |

---

## 2. `catalog.py:lots`（`v1` 20 列输入表）→ `LotStateCut` 精确映射

`catalog.py` 的 `lots` 持久化输入表保持全部 20 列不变，由 `CutBuilder` 第 3 步按以下映射裁定为运行态 `LotStateCut`：

| `catalog.py:lots` 列名 | 裁定去向与转换规则 |
|---|---|
| `snapshot_id`, `lot_id`, `product_id`, `route_id`, `current_step_id`, `sub_lot_type`, `location_id`, `hold_status`, `pass_count`, `pilot_flag`, `pilot_segment_id`, `pilot_start_tool_id` | 直接映射到 `LotStateCut` 同名字段（`pass_count` 为 `null` 时按 `1` 裁定） |
| `finished_state` | 属于终态词表（如 `FINISHED / SHIPPED / BANKED`）时按 M01 `eligibility.lot_lifecycle` 剔除，不进入 `lot_states` |
| `process_state` + `hold_status` | 规范化映射为物理四态 `lifecycle`（`PROCESSING → IN_PROCESS`、`IN_TRANSPORT → IN_TRANSIT`、`WAITING → WAITING`、`ON_HOLD / hold_status 非空 → HELD`） |
| `control_job_id` | 关联机台 `running_loads[].load_id` 并回填 `current_tool_id` |
| `hold_release_at`, `process_started_at`, `due_at` | 由 UTC `timestamp_us` 相对 `epoch_utc` 换算为 `hold_release_at_ms`、`process_started_at_ms`、`due_at_ms` |
| `operation_started_at` | 辅助计算本工序等待时间与 `last_finished_at_ms` |
| `source_row_hash` | 保留用于输入行审计溯源 |

---

## 3. 断面自检规则

1. 同一 `lot_id` 不得在 `tool_state_cut.running_loads` 中重复出现（否则报 `ERR_CUT_DUPLICATE_IN_PROCESS_LOT`）。
2. `(product_id, route_id, current_step_id)` 必须存在于 `route_steps.parquet` 且 `sequence == current_sequence`（否则报 `ERR_CUT_STEP_OUT_OF_RANGE`）。
3. `lifecycle == "IN_PROCESS"` 时 `current_tool_id` 与 `process_started_at_ms` 均不得为 `null`。
4. `location_id` 必须存在于 `locations.parquet`，且 `building_id / area_id` 必须与 `locations[location_id]` 一致。
5. `candidate_tool_ids` 中每个 `tool_id` 必须存在于本断面 `tool_states`。空集的 lot 不得进入可排集合。
