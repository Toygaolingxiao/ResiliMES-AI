# 第 1 册 · 初始断面裁定与输入式样（Cut & ScheduleInput）

- **所属规格**：`SCHED-SS-v2.2` / 第 1 册（契约版本 `scheduling.io/v2`）
- **覆盖要件**：`REQ-F-01~07`、`REQ-E-01~04`、`REQ-NF-02~03`
- **协同基线**：`resilimes/schema/catalog.py`（39 张输入表）、`resilimes/planning/baseline.py`、`resilimes/priority/view.py`、`resilimes/mdm/history.py`

---

## 1. 初始断面裁定流水线（7 步确定性裁定）

每次触发排程前，`CutBuilder` 按固定顺序执行以下 7 步裁定，将异步、可能存在局部异常的实时数据整理为不可变的 `ScheduleInput`。**排程算法只读裁定结果与共享主数据缓存，不得自行补数或访问原始数据源。**

| 步号 | 裁定步骤 | 读取来源 | 裁定规则与边界处理 | 写入区块 | 可能触发的诊断码 |
|---:|---|---|---|---|---|
| 1 | **时间锚与配置锁定** | 触发器参数、`schedule_parameters` | 固定 `epoch_utc`、`as_of_ms`、`horizon_ms`（默认 `24h = 86_400_000`，可配 `24h–72h`）、`exact_window_ms`（默认 `4h–8h`）、`freeze_policy`、`breached_qtime_mode`。`as_of_ms < 0` 或非法值直接终止。 | `meta` | `ERR_CUT_INVALID_TIMESTAMP` |
| 2 | **设备 SEMI E10、子单元历史与日历** | `tools`、`maintenance_windows`、实时设备态 | 将机台映射到 SEMI E10 六态（§1.1）；细到子单元 `unit_id`（tube/chamber）记录在制 `running_loads[]` 及 `SBY` 历史状态（`last_logical_recipe_id`、`last_gas_id`、`last_finished_at_ms`）；合并窗口内 PM/停机半开区间；`UDT` 缺 ETR 保守覆盖整窗。 | `fab_cut.tool_states` | `WARN_CUT_UDT_UNKNOWN_ETR`、`ERR_CUT_UNKNOWN_GROUP_REF` |
| 3 | **批次五态、前道记录与三维位置** | `lots`、`lot_releases`、`route_steps`、`rework_rules` | 归入唯一状态（§1.2）。记录 `process_started_at_ms`（算在制剩余工时，若 `est_ends_at_ms < as_of_ms` 按 `as_of_ms + 60_000` 裁定）、前道执行记录（`last_step_id/tool_id/recipe_id/finished_at_ms`）与三级位置（`building_id/area_id/location_id`）；`IN_TRANSIT` 到达前不可开工；`HELD` 移出可排。 | `fab_cut.lot_states`、`diagnostics` | `WARN_CUT_IN_PROCESS_OVERDUE`、`EXCL_CUT_HELD`、`ERR_CUT_DUPLICATE_IN_PROCESS_LOT`、`ERR_CUT_STEP_OUT_OF_RANGE` |
| 4 | **人工指令裁决与冻结区继承** | 上版 `ScheduleOutput`、`manual_instructions`、`tool_designations` | 已开工/完工的旧冻结项视为履约并移出。有效人工指令优先于上版自动冻结（通过硬资格校验则解冻旧项并记 `UnfreezeEvent(reason="manual_override")` 与规则冲突胜出证据；违反硬资格则拒绝该指令并记 Warning）。其余旧冻结项核验 8 类解冻条件，合法项保留锁定。 | `carry_over`、`targets.active_instructions` | `WARN_CUT_MANUAL_INSTR_INELIGIBLE` |
| 5 | **已开 Q-time 计时器裁定** | `qtime_zones`、运行态开窗记录 | 仅裁定已打开的 Q-time 计时器（支持链式与嵌套并存，如 `ope1→2`、`ope2→3` 与父窗 `ope1→3` 同时独立计时），归类为 `OPEN_FEASIBLE`（硬约束）或 `OPEN_BREACHED`（模式 A 保留+软罚，模式 B 转 `HELD`），并汇总 `chain_in_wip`。未来未开窗口由排程器查静态 `qtime_zones` 缓存。 | `fab_cut.active_qtimes`、`fab_cut.chain_in_wip` | `EXCL_CUT_QTIME_BREACHED_HOLD` |
| 6 | **辅助资源与机群在制汇总** | `aux_resources`、实时状态 | 汇总光罩等物理辅助资源的当前挂载机台/位置、`active` 与 `free_at_ms`；汇总各 `tool_group_id` 的在线机台数、在制/在途/排队数、排队工时与瓶颈负荷比。 | `fab_cut.aux_states`、`fab_cut.group_wip` | `EXCL_CUT_UNKNOWN_CONSTRAINT` |
| 7 | **上游目标融合与双哈希计算** | P1 `PlanningBaseline`、P4 `PriorityView`、主数据缓存 | 接入 `step_due`、`band`、`urgency_key` 与人工优先度覆盖（缺个别新释放批次按自带交期与等级补算并记 Warning，过期覆盖自动失效）。执行 Fatal 全局自检，通过后计算全厂 `input_hash` 与按机群的 `group_state_hash`。 | `targets`、`meta.input_hash`、`meta.group_state_hash` | `WARN_CUT_BASELINE_MISSING_LOT`、`WARN_CUT_PRIORITY_MISSING_LOT`、`WARN_CUT_OVERRIDE_EXPIRED`、`ERR_CUT_TOOL_LOAD_MISMATCH` |

### 1.1 设备状态枚举（SEMI E10 六态说明）
| 代码 | 英文全称 | 中文含义 | 排程可用性与裁定处理 |
|---|---|---|---|
| **`PRD`** | Productive | 生产中（正在加工批次） | 不可抢占当前在制；从各槽位 `free_at_ms` 起可接新单。 |
| **`SBY`** | Standby | 待机（空闲等待来料） | 立即可用（`free_at_ms = as_of_ms`）；必须保留 `last_logical_recipe_id / last_gas_id / last_finished_at_ms` 供换型与调机片判断。 |
| **`SDT`** | Scheduled Downtime | 计划停机（定期保养 PM、校准） | 停机半开区间 `[starts_at_ms, ends_at_ms)` 写入 `unavailable_windows`，任何 Load 不得跨越。 |
| **`UDT`** | Unscheduled Downtime | 非计划停机（突发故障维修） | 按预计修复时间（ETR）写入 `unavailable_windows`；ETR 未知时保守覆盖整段视界并记 `WARN_CUT_UDT_UNKNOWN_ETR`。 |
| **`ENG`** | Engineering | 工程状态（工艺调试、实验片） | 视界内默认不可用于量产排程（有明确结束时刻则按区间锁定，否则覆盖整窗）。 |
| **`NST`** | Non-Scheduled Time | 非排定时间（未排班、停线） | 视界内不可排程。 |

### 1.2 批次生命周期五态说明
| 代码 | 中文含义 | 裁定与排程行为 |
|---|---|---|
| **`IN_PROCESS`** | 在制（机台正在加工） | 锁定当前机台与槽位至 `free_at_ms`（由 `process_started_at_ms` + 步加工时间算出），本步不入队列，后续步骤查 `route_steps` 从 `free_at_ms + transfer_ms` 起排。 |
| **`IN_TRANSIT`** | 在途（AMHS/OHT 搬运中） | `earliest_ready_at_ms` 前不可开工（防幽灵队列），可参与前瞻排序与合批等待决策。 |
| **`WAITING`** | 待加工（已就位排队） | 正常参与排程，最早开工受 `max(as_of_ms, release_at_ms)` 限制；通过 `last_finished_at_ms` 计算当前已等待时间。 |
| **`HELD`** | 挂起（人工/工程/Q-time 暂停） | 移出可排集合，保留在断面中供容量预估与审计展示。 |
| **`REWORK`** | 返工（故障中断或量测失败） | 返工处置等待期计入 `earliest_ready_at_ms`，核对 `rework_count <= rework_limit`。 |

---

## 2. 动静分离：独立主数据文件（`master_ref`）

主数据按基数与更新频率分文件以 Parquet 格式存储并常驻内存只读缓存，`ScheduleInput` 仅通过 `master_ref` 记录各分表版本号与更新时间，不在每次 5 分钟断面中拷贝全量静态数据：

| 分表文件（Parquet） | 基数与刷新频率 | 核心内容 |
|---|---|---|
| `tools.parquet` | 低（1 行/机台），变更时刷新 | `tool_id`、名称、`process_area_id`、`tool_group_id`、`building_id/floor_id/area_id/location_id`、腔体/tube 列表 `unit_ids[]`、端口模式、`max_parallel_count`、`max_batch_lots`、`max_batch_wafers`、`processing_unit`、`aux_inventory_capacity` |
| `tool_recipe_capability.parquet` | 高（1 对多），分钟/事件增量刷新 | 机台 × 逻辑/物理 recipe 合格关系 |
| `process_gas_capability.parquet` | 中，变更时刷新 | 用气机台支持的 `available_gas_ids[]`（对应 `route_steps.required_gas_ids[]`，禁止正则解析字符串） |
| `route_steps.parquet` | 中，按天/版本刷新 | 路线步骤顺序、工序、目标机群、逻辑/物理 recipe、所需气体、所需辅助资源组、抽检/跳步规则 |
| `process_time_matrix.parquet` & `setup_times.parquet` | 高，按天/版本刷新 | 按 `wafer_count` 展开的加工/间隔长表；顺序相关换型矩阵 |
| `inhibit_rules.parquet` & `inhibit_exceptions.parquet` | 中，分钟/事件增量刷新 | 机台/recipe/产品禁用规则与单批次例外放行 |
| `qtime_zones.parquet` | 低，按天/版本刷新 | `rule_id`、`origin_step`、`target_step`、`limit_ms`、`anchor_mode (END_TO_START\|END_TO_END\|START_TO_START\|START_TO_END)`、`kind (single\|nested\|chained\|overlapping)`、`parent_rule_id`、`chain_id`、`chain_index`、`hard` |
| `maintenance_windows.parquet` | 中，小时/事件刷新 | 固定 PM 与计划停机日历 |
| `transfer_routes.parquet` | 低，变更时刷新 | `(source_location_id, destination_location_id) → (transfer_duration_ms, capacity_limit, is_prohibited)` |
| `aux_resources.parquet` | 低，变更时刷新 | 光罩等辅助资源规格、组归属与换装时间 `mount_ms` |

---

## 3. `ScheduleInput` 动态断面 Schema（`scheduling.io/v2`）

### 3.1 `meta`（`CutMeta`）与 `master_ref`
- **`meta`**：`schema_version ("scheduling.io/v2")`、`snapshot_id ("YYYYMMDDHHMMSS_mmm")`、`scenario_id`、`source_kind`、`epoch_utc (timestamp_us)`、`as_of_ms (int64)`、`horizon_ms (int64, 默认 86_400_000)`、`exact_window_ms (int64, 默认 14_400_000)`、`trigger_reason`、`freeze_policy {enabled, max_lots, max_ms}`、`breached_qtime_mode ("soft_penalty"|"auto_hold")`、`input_hash ("sha256:...")`、`group_state_hash: dict[tool_group_id, str]`（按机群仅覆盖该机群 `tool_states`、`lot_states` 与 `active_qtimes` 的规范 JSON SHA-256）。
- **`master_ref`**：`mdm_version`、`table_versions: dict[table_name, {version_id, updated_at_ms, row_count}]`（离线重放包导出时可按本窗口活跃对象附带最小 Parquet 切片）。

### 3.2 `fab_cut`（纯动态运行态）
- **`tool_states[]` (`ToolStateCut`)**：
  - `tool_id`、`e10_state`、`e10_since_ms`
  - `running_loads[]`：`(load_id, unit_id|null, lot_ids[], logical_recipe_id, started_at_ms, free_at_ms)`
  - `unit_history[]`（细到 tube/chamber，供 `SBY` 换型与调机片判断）：`(unit_id, last_logical_recipe_id|null, last_machine_recipe_id|null, last_gas_id|null, last_finished_at_ms|null)`
  - `mounted_aux_resource_ids[]`
  - `unavailable_windows[]`：`(instance_id, starts_at_ms, ends_at_ms, kind ∈ {"pm","udt","eng","nst"})`
  - `cumulative_counters[]`（可选扩展）：`(unit_id|null, counter_name, current_value, alert_threshold)`
- **`lot_states[]` (`LotStateCut`)**：
  - 标识与分类：`lot_id`、`product_id`、`route_id`、`wafer_count`、`sub_lot_type`（如量产片 / 调机片 `DM`）、`order_class`、`priority_tier (0|1|2)`、`pilot_flag`、`pilot_segment_id|null`
  - 当前状态与在制：`lifecycle`、`current_step_id`、`current_sequence`、`current_tool_id|null`、`current_unit_id|null`、`process_started_at_ms|null`、`earliest_ready_at_ms`、`due_at_ms|null`、`remaining_raw_ms`
  - 前道执行记录：`last_step_id|null`、`last_tool_id|null`、`last_logical_recipe_id|null`、`last_finished_at_ms|null`
  - 三级物理位置：`building_id`、`area_id`、`location_id`
  - 挂起、返工与记忆：`hold_status|null`、`hold_reason|null`、`hold_release_at_ms|null`、`rework_count`、`rework_limit`、`remembered_tools: dict[dedication_group, tool_id]`
  - （不重复展开后续多步路线，排程器按需查共享 `route_steps` 缓存）
- **`active_qtimes[]` (`ActiveQTimeCut`)**：仅含已开窗计时器：`instance_id`、`rule_id`、`lot_id`、`origin_sequence`、`target_sequence`、`anchor_mode`、`limit_ms`、`kind`、`parent_instance_id|null`、`chain_id|null`、`chain_index`、`hard`、`state ("OPEN_FEASIBLE"|"OPEN_BREACHED")`、`opened_at_ms`、`deadline_at_ms`、`min_need_ms`、`slack_ms`。
- **`aux_states[]` (`AuxResourceStateCut`)**：`aux_resource_id`、`mounted_on_tool_id|null`、`location_id|null`、`active`、`free_at_ms`。
- **`group_wip[]` (`ToolGroupWipCut`)** & **`chain_in_wip: dict[chain_id, int]`**。

### 3.3 `targets`、`carry_over`、`diagnostics`
- **`targets`**：`planning_baseline_hash|null`、`priority_view_hash|null`、`lot_priorities[]`、`active_instructions[]`（通过资格校验的人工指定/预约）、`rule_conflicts[]`（记录冲突胜出与被压制规则，满足 PR #208 规则 6）、`release_caps`、`weight_profile_id`、`weight_profile_hash`。
- **`carry_over`**：`previous_plan_id|null`、`previous_plan_objective|null`、`previous_renew_count`、`frozen_loads[]`、`unfrozen_events[]`（8 类解冻原因码，含 `manual_override`）、`previous_tool_queues`。
- **`diagnostics`**：`warnings[]`、`exclusions[]`、`unknown_feasibility_count`。

---

## 4. 三级断面诊断码字典

| 级别 | 诊断码 | 触发条件与处置 |
|---|---|---|
| **Warning** | `WARN_CUT_IN_PROCESS_OVERDUE` | `IN_PROCESS` 预计完工 `< as_of_ms`，按 `as_of_ms + 60_000` 裁定 |
| **Warning** | `WARN_CUT_UDT_UNKNOWN_ETR` | `UDT` 缺少修复时间，保守覆盖整段视界不可用 |
| **Warning** | `WARN_CUT_BASELINE_MISSING_LOT` / `ABSENT` | P1 基线缺新释放批次或整份缺失，按批次自带交期与等级补算 |
| **Warning** | `WARN_CUT_PRIORITY_MISSING_LOT` / `OVERRIDE_EXPIRED` | P4 缺批次或人工覆盖已过期，自动回退 |
| **Warning** | `WARN_CUT_MANUAL_INSTR_INELIGIBLE` | 外部人工指定违反硬资格，拒绝该指令并保留原状态 |
| **Exclusion** | `EXCL_CUT_HELD` | 批次处于 `HELD` 态，移出可排 |
| **Exclusion** | `EXCL_CUT_NO_ELIGIBLE_TOOL` | 扣除禁用/专用限制后无合格机台，移出可排 |
| **Exclusion** | `EXCL_CUT_QTIME_BREACHED_HOLD` | `breached_qtime_mode == "auto_hold"` 下已违约批次自动转 Hold |
| **Exclusion** | `EXCL_CUT_UNKNOWN_CONSTRAINT` | 关键主数据缺失导致三值可行性为 `unknown`，移出可排并单独计数 |
| **Fatal** | `ERR_CUT_DUPLICATE_IN_PROCESS_LOT` | 同一批次同时处于两台机台 `IN_PROCESS` |
| **Fatal** | `ERR_CUT_INVALID_TIMESTAMP` | `as_of_ms` 或区间出现负值、`starts_at_ms >= ends_at_ms` |
| **Fatal** | `ERR_CUT_STEP_OUT_OF_RANGE` | 批次当前步号不在路线定义内 |
| **Fatal** | `ERR_CUT_UNKNOWN_GROUP_REF` / `TOOL_LOAD_MISMATCH` | 机台引用不存在的机群，或 `PRD` 机台与 `IN_PROCESS` 批次互相不匹配 |
