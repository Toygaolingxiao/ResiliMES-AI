# 第 1 册 · 初始断面裁定与输入式样（Cut & ScheduleInput）

> **状态（2026-12-19）**：模块边界以 `docs/ARCHITECTURE.md` 为准。契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集。约束语义以 12 机制 + 约束表为准，旧 33 类编号只作 legacy 追溯。本文件是系统式样，不表示规则 `schedule()` 已写出完整机台时间轴。

- **所属规格**：`SCHED-SS-v2.4` / 第 1 册（契约版本 `scheduling.io/v2`）
- **覆盖要件**：`REQ-F-01~07`、`REQ-F-27`、`REQ-E-01~04`、`REQ-NF-02~03`
- **协同基线**：`resilimes/schema/catalog.py`（39 张输入表 `v1`，本规格以 `v2` 为主并完整吸收 `v1` 必需列）、`resilimes/planning/baseline.py`、`resilimes/priority/view.py`、`resilimes/smt/fsm.py`。`CutBuilder` 在 `resilimes/dataplat/cut/`，只出 `ScheduleInput`。水合不在本册，归 `state`。表级 `mdm_version` / `table_versions` 由 `MasterDataRegistry` 实现。

---

## 1. 初始断面裁定流水线（7 步确定性裁定）

每次触发排程前，`dataplat` 的 `CutBuilder` 按固定顺序执行以下 7 步裁定，将异步、可能存在局部异常的快照数据整理为不可变的 `ScheduleInput`。候选机台清单在第 3 步整理完成并写入每个 lot（REQ-F-27）。**`schedule` 只读 `ScheduleInput` 与共享只读缓存，不关心求解期间的工厂实时流，不得自行补数或访问原始数据源。** 水合 `SchedulingState` 是 `state.hydrate` 的职责，不在 `CutBuilder` 内。

| 步号 | 裁定步骤 | 读取来源 | 裁定规则与边界处理 | 写入区块 | 可能触发的诊断码 |
|---:|---|---|---|---|---|
| 1 | **时间锚与配置锁定** | 触发器参数、`schedule_parameters` | 固定 `epoch_utc`、`as_of_ms`、`horizon_ms`（默认 `24h = 86_400_000`）、`exact_window_ms`（默认 `4h = 14_400_000`）、`nervousness_window_ms`（默认 `4h = 14_400_000`）、`freeze_policy`、`breached_qtime_mode`。`as_of_ms < 0` 或配置非法直接终止。 | `meta` | `ERR_CUT_INVALID_TIMESTAMP` |
| 2 | **位置、设备 SEMI E10、子单元历史、端口与日历** | `locations`、`tools`、`tool_ports`、`maintenance_windows`、设备快照 | 校验位置树无环且机台/端口位置外键完整；将机台映射到 SEMI E10 六态（§1.1）；细到子单元 `unit_id` 记录在制 `running_loads[]`（超期按 `as_of_ms + overrun_grace_ms` 裁定，超 `max_overdue_ms` 额外告警）与 `SBY` 历史态；记录 `port_states[]`；合并窗口内 PM/停机半开区间；`UDT` 缺 ETR 保守覆盖整窗。 | `fab_cut.tool_states` | `WARN_CUT_UDT_UNKNOWN_ETR`、`WARN_CUT_IN_PROCESS_OVERDUE`、`WARN_CUT_IN_PROCESS_STALLED`、`ERR_CUT_LOCATION_CYCLE`、`ERR_CUT_UNKNOWN_GROUP_REF`、`ERR_CUT_DUPLICATE_PK` |
| 3 | **批次物理四态、正交返工属性、前道与载具** | `lots`、`lot_releases`、`route_steps`、`rework_rules` | 按 M01 `eligibility.lot_lifecycle` 剔除已完工/终态批次；活跃批次归入唯一物理态（§1.2：`IN_PROCESS / IN_TRANSIT / WAITING / HELD`），正交记录 `is_in_rework / pass_count / rework_count / rework_limit / flow_stack`；记录 `carrier_id / carrier_type`、前道执行记录与三级位置；`IN_TRANSIT` 到达前不可开工；`HELD` 中带视界内定时解挂时刻（`hold_release_at_ms < as_of_ms + horizon_ms`）者按 M02 `window.hold` 保留为可排对象（`earliest_ready_at_ms = max(as_of_ms, hold_release_at_ms)`），仅无限期或视界外解挂者移出可排；静态核验存在无任何合格机台的批次记 Exclusion。 | `fab_cut.lot_states`、`diagnostics` | `EXCL_CUT_HELD`、`EXCL_CUT_NO_ELIGIBLE_TOOL`、`ERR_CUT_DUPLICATE_IN_PROCESS_LOT`、`ERR_CUT_STEP_OUT_OF_RANGE` |
| 4 | **人工指令裁决与冻结区继承** | 上版 `ScheduleOutput`、`manual_instructions`、`tool_designations` | 读取上版 `PlanMeta`、`schedule_events` 与 `lot_plans`；已开工/完工的旧冻结项视为履约并移出。有效人工指令优先于上版自动冻结（通过硬资格校验则解冻旧项并记 `UnfreezeEvent(reason="manual_override")` 与 `rule_conflicts` 胜出证据；违反硬资格则拒绝该指令并记 Warning）。其余旧冻结项核验 8 类解冻条件，合法项保留锁定。 | `carry_over`、`targets.active_instructions`、`targets.rule_conflicts` | `WARN_CUT_MANUAL_INSTR_INELIGIBLE` |
| 5 | **已开 Q-time 计时器裁定与告警** | `qtime_zones`、运行态开窗记录 | 裁定已打开的 Q-time 计时器（支持四锚点及链式+嵌套并存；`START_TO_*` 在 `origin_step` 加工中即已开窗），按精确剩余必要工时归类为 `OPEN_FEASIBLE` 或 `OPEN_BREACHED`。**任意硬窗进入 `OPEN_BREACHED` 立即触发告警 `WARN_CUT_QTIME_BREACHED`**：默认 `soft_penalty` 模式下，只要批次未被 Hold 仍保留为合法排程对象（未违约子窗保持硬约束）；`auto_hold` 模式下任意硬窗违约转 `HELD`。同步汇总 `chain_in_wip`。 | `fab_cut.active_qtimes`、`fab_cut.chain_in_wip` | `WARN_CUT_QTIME_BREACHED`、`EXCL_CUT_QTIME_BREACHED_HOLD` |
| 6 | **辅助资源与机群在制汇总** | `aux_resources`、实时状态 | 汇总光罩等物理辅助资源的当前挂载机台/位置、`active` 与 `free_at_ms`；汇总各 `tool_group_id` 的在线机台数、在制/在途/排队数、按 `batch_min` 折算后的排队工时、扣除 PM 的瓶颈负荷比（全宕机群 `up_tool_count == 0` 特殊标记不入 Top-K）。 | `fab_cut.aux_states`、`fab_cut.group_wip` | `EXCL_CUT_UNKNOWN_CONSTRAINT` |
| 7 | **上游目标引用与双哈希计算** | plan `PlanningBaseline` 缓存、priority `PriorityView`、主数据缓存 | 通过 `planning_baseline_hash` 引用按天刷新的只读 plan 基线缓存（不在 5 分钟断面重复展开全路线 300–580 步 `step_dues`），每批次仅写入 `current_step_due_ms`（及可选近窗 3 步），`latest_start_ms` 由 `step_due_ms - standard_tact_ms` 派生；接入 priority `band`、`urgency_key` 与人工覆盖（缺基线/缺优先度/缺个别新释放批次按自带交期与等级补算并记 Warning，过期覆盖失效）。执行 Fatal 全局自检后计算 `input_hash` 与 `group_state_hash`。 | `targets`、`meta.input_hash`、`meta.group_state_hash` | `WARN_CUT_BASELINE_ABSENT`、`WARN_CUT_BASELINE_MISSING_LOT`、`WARN_CUT_PRIORITY_ABSENT`、`WARN_CUT_PRIORITY_MISSING_LOT`、`WARN_CUT_OVERRIDE_EXPIRED`、`ERR_CUT_TOOL_LOAD_MISMATCH` |

### 1.1 设备状态枚举（SEMI E10 六态说明）
| 代码 | 英文全称 | 中文含义 | 排程可用性与裁定处理 |
|---|---|---|---|
| **`PRD`** | Productive | 生产中（正在加工批次） | 不可抢占当前在制；从各槽位 `running_loads[].free_at_ms` 起可接新单（多腔机台未占用腔体可在 `as_of_ms` 起接单）。 |
| **`SBY`** | Standby | 待机（空闲等待来料） | 立即可用（`as_of_ms`）；必须保留子单元 `last_logical_recipe_id / last_gas_id / last_finished_at_ms` 供换型与调机片判断。 |
| **`SDT`** | Scheduled Downtime | 计划停机（定期保养 PM、校准） | 停机半开区间 `[starts_at_ms, ends_at_ms)` 写入 `unavailable_windows`，按 `semantics_flag` 校验。 |
| **`UDT`** | Unscheduled Downtime | 非计划停机（突发故障维修） | 按预计修复时间（ETR）写入 `unavailable_windows`；ETR 未知时保守覆盖整段视界并记 `WARN_CUT_UDT_UNKNOWN_ETR`。 |
| **`ENG`** | Engineering | 工程状态（工艺调试、实验片） | 视界内默认不可用于量产排程（有明确结束时刻则按区间锁定，否则覆盖整窗）。 |
| **`NST`** | Non-Scheduled Time | 非排定时间（未排班、停线） | 视界内不可排程。 |

### 1.2 批次物理四态（互斥）与正交返工属性
| `lifecycle` 代码 | 中文含义 | 对应 `resilimes/smt/fsm.py` | 裁定与排程行为 |
|---|---|---|---|
| **`IN_PROCESS`** | 在制（机台正在加工） | `LotState.PROCESSING` | 锁定当前机台与腔体槽位至 `free_at_ms`，本步不入队列，后续步骤从 `free_at_ms + transfer_ms` 起排。 |
| **`IN_TRANSIT`** | 在途（AMHS/OHT 搬运中） | `LotState.IN_TRANSPORT` | `earliest_ready_at_ms` 前不可开工（防幽灵队列），可参与前瞻排序与合批等待决策。 |
| **`WAITING`** | 待加工（已就位排队） | `LotState.WAITING` | 正常参与排程，最早开工受 `max(as_of_ms, release_at_ms)` 限制；通过 `last_finished_at_ms` 计算当前已等待时间。 |
| **`HELD`** | 挂起（工程/Q-time/故障返工待判暂停） | `LotState.ON_HOLD`（含 `HoldReason.REWORK / QTIME / ENGINEERING`） | 按 M02 `window.hold` 区分两类：若 `hold_release_at_ms` 非空且 `< as_of_ms + horizon_ms`（如 30 分钟故障返工或 Q-time 定时解挂），保留为可排对象，设 `earliest_ready_at_ms = max(as_of_ms, hold_release_at_ms)` 且不得早于该时刻开工；若 `hold_release_at_ms` 为 `null`（无限期挂起）或 `>= as_of_ms + horizon_ms`，则通过 `EXCL_CUT_HELD` 移出可排集合，仍保留在断面中供容量预估与审计展示。 |

- **终态过滤**：`LotState.FINISHED` / `lots.finished_state` 终态批次在裁定第 3 步按 M01 `eligibility.lot_lifecycle` 剔除，不进入 `fab_cut.lot_states`。
- **正交返工属性**：返工不作为互斥 `lifecycle` 值，而是由 `is_in_rework: bool`、`pass_count: int`、`rework_count: int`、`rework_limit: int` 与 `flow_stack` 正交表示。正在返工路线上加工的批次为 `lifecycle="IN_PROCESS", is_in_rework=true`；故障中断待返工处置暂停时为 `lifecycle="HELD", hold_status="REWORK_HOLD", is_in_rework=true`。

---

## 2. 动静分离：独立主数据与计划输入表（`master_ref`）

静态与准静态表按基数与刷新频率分文件以 Parquet 存储并常驻只读缓存，`ScheduleInput` 仅通过 `master_ref` 记录版本，不在 5 分钟断面中重复拷贝全量数据（`v1 Must` 清单，完整 41 张表 + 6 张扩展表索引见 [tables/00_TABLE_INDEX.md](./tables/00_TABLE_INDEX.md)）：

| 分表文件（Parquet） | 对应分表文档 | 刷新频率 | 核心内容 |
|---|---|---|---|
| `locations.parquet`（`v2` 扩展） | [16_locations.md](./tables/16_locations.md) | 布局变更刷新 | 厂房/楼层/区域/Stocker/OHB/端口位置树与库容上限 |
| `tools.parquet`（`v2` 吸收 `tool_groups`） | [01_tools.md](./tables/01_tools.md) | 变更时刷新 | 机台、机群、区域位置、腔体 `unit_ids[]`、`load_port_count`、`internal_carrier_buffer_capacity`、并行数、合批上下限、`processing_unit`、`aux_inventory_capacity` |
| `tool_ports.parquet` | [17_tool_ports.md](./tables/17_tool_ports.md) | 变更时刷新 | SEMI E87 物理装卸口 `port_id`、方向、模式、兼容 FOUP/批次子类型、OHT 位置与 `v1` 端口模式优先级 |
| `tool_recipe_capability.parquet` | [02_tool_recipe_capability.md](./tables/02_tool_recipe_capability.md) | 分钟/事件 | 机台/腔体 `unit_id` × 逻辑/物理 recipe 合格关系与到期时间 |
| `process_gas_capability.parquet` | [03_process_gas_capability.md](./tables/03_process_gas_capability.md) | 变更时刷新 | 用气机台/腔体 `unit_id` 支持的气体种别与切气时长 |
| `route_steps.parquet` | [04_route_steps.md](./tables/04_route_steps.md) | 按天/版本 | 路线步骤顺序、`process_definition_id`、目标机群、逻辑/物理 recipe、所需气体、辅助资源组、可选工序级合批上下限、抽检/跳步规则 |
| `process_time_matrix.parquet` & `setup_times.parquet` | [05](./tables/05_process_time_matrix.md) / [06](./tables/06_setup_times.md) | 按天/版本 | 按 `wafer_count` 展开的加工/间隔长表（含 `logical_recipe_id`）；顺序相关换型矩阵 |
| `inhibit_rules.parquet` & `inhibit_exceptions.parquet` | [07_inhibit_rules.md](./tables/07_inhibit_rules.md) | 分钟/事件 | 完整支持 M01 `eligibility.inhibit` 8 种键型及 `sub_lot_type` 的禁用规则与单批次例外放行 |
| `qtime_zones.parquet` | [08_qtime_zones.md](./tables/08_qtime_zones.md) | 按天/版本 | 四锚点、链式/嵌套/重叠 Q-time 规则定义 |
| `maintenance_windows.parquet` | [09_maintenance_windows.md](./tables/09_maintenance_windows.md) | 小时/事件 | 固定 PM 与计划停机日历（含 `instance_id` 与 `semantics_flag`） |
| `transfer_routes.parquet` & `aux_resources.parquet` | [10_transfer_routes_and_aux.md](./tables/10_transfer_routes_and_aux.md) | 变更时刷新 | 路径级搬送时长/禁行/并行上限；光罩等辅助资源资产与换装时长 |
| `lot_releases.parquet` & `schedule_parameters.parquet` | [21](./tables/21_v2_location_rules_and_releases.md) / [20](./tables/20_v2_counters_dummy_and_alarms.md) | 按天/变更 | 投片放行计划（M02 `window.release`）；全局排程配置参数 |

---

## 3. `ScheduleInput` 动态断面 Schema（`scheduling.io/v2`）

### 3.1 `meta`（`CutMeta`）与 `master_ref`
- **`meta`**：`schema_version ("scheduling.io/v2")`、`snapshot_id ("YYYYMMDDHHMMSS_mmm")`、`scenario_id`、`source_kind ("mes_live" | "smt2020_synthetic" | "sample_synthetic" | "replay")`、`epoch_utc (timestamp_us)`、`as_of_ms (int64)`、`horizon_ms (int64, 默认 86_400_000)`、`exact_window_ms (int64, 默认 14_400_000)`、`nervousness_window_ms (int64, 默认 14_400_000)`、`trigger_reason`、`freeze_policy {enabled, max_loads, max_ms}`、`breached_qtime_mode ("soft_penalty" | "auto_hold")`、`input_hash ("sha256:...")`、`group_state_hash: dict[tool_group_id, str]`。
- **`master_ref`**：`mdm_version`、`table_versions: dict[table_name, {version_id, updated_at_ms, row_count}]`（离线重放包导出时可附带最小 Parquet 切片）。

### 3.2 `fab_cut`（纯动态运行态）
- **`tool_states[]` (`ToolStateCut`，详见 [11_tool_state_cut.md](./tables/11_tool_state_cut.md))**：
  - `tool_id`、`e10_state`、`e10_since_ms`
  - `running_loads[]`：`(load_id, unit_id|null, lot_members[{lot_id, step_id, sequence, pass_count}], lot_ids[], logical_recipe_id, started_at_ms, free_at_ms)`
  - `unit_history[]`：`(unit_id, last_logical_recipe_id|null, last_machine_recipe_id|null, last_gas_id|null, last_finished_at_ms|null)`
  - `mounted_aux_resource_ids[]`
  - `port_states[]`：`(port_id, port_state, occupied_by_carrier_id|null, reserved_for_lot_id|null)`
  - `unavailable_windows[]`：`(instance_id, unit_id|null, starts_at_ms, ends_at_ms, kind ∈ {"pm","udt","eng","nst"}, semantics_flag)`
  - `cumulative_counters[]`（`v2` 预留）
- **`lot_states[]` (`LotStateCut`，详见 [12_lot_state_cut.md](./tables/12_lot_state_cut.md))**：
  - 标识与载具：`lot_id`、`product_id`、`route_id`、`wafer_count`、`carrier_id|null`、`carrier_type|null`、`sub_lot_type`、`order_class`、`priority_tier (0|1|2)`、`pilot_flag`、`pilot_segment_id|null`
  - 物理态与在制：`lifecycle ("IN_PROCESS"|"IN_TRANSIT"|"WAITING"|"HELD")`、`current_step_id`、`current_sequence`、`pass_count`、`current_tool_id|null`、`current_unit_id|null`、`process_started_at_ms|null`、`earliest_ready_at_ms`、`due_at_ms|null`、`remaining_raw_ms`
  - 候选机台：`candidate_tool_ids[]`（REQ-F-27）。`dataplat` 已按路线、资格、禁用、专用、返工绑定整理完成。空集表示该步无合格机台，记 `EXCL_CUT_NO_ELIGIBLE_TOOL`。`schedule` 与 `validate` 只查这份清单，不再做来源裁决。
  - 正交返工与记忆：`is_in_rework`、`rework_count`、`rework_limit`、`flow_stack[]`、`remembered_tools: dict[dedication_group, tool_id]`
  - 前道记录与位置：`last_step_id|null`、`last_tool_id|null`、`last_logical_recipe_id|null`、`last_finished_at_ms|null`、`building_id`、`area_id`、`location_id`
  - 挂起：`hold_status|null`、`hold_reason|null`、`hold_release_at_ms|null`
- **`active_qtimes[]` (`ActiveQTimeCut`)、`aux_states[]` (`AuxResourceStateCut`)、`group_wip[]` (`ToolGroupWipCut`) & `chain_in_wip: dict[chain_id, int]`**（详见 [13_active_qtime_and_aux_cut.md](./tables/13_active_qtime_and_aux_cut.md)）。

### 3.3 `targets`、`carry_over`、`diagnostics`（详见 [23_carry_over_and_targets_cut.md](./tables/23_carry_over_and_targets_cut.md)）
- **`targets`**：`planning_baseline_hash|null`（指向只读 plan 基线缓存）、`priority_view_hash|null`、`lot_priorities[]`（每批仅带 `current_step_due_ms`、`current_latest_start_ms` 与可选近窗 3 步，不重复拷贝全路线）、`active_instructions[]`、`rule_conflicts[]`、`release_caps`、`weight_profile_id`、`weight_profile_hash`。
- **`carry_over`**：`previous_plan_id|null`、`previous_issued_at_ms|null`、`previous_valid_until_ms|null`、`previous_renew_count`、`previous_plan_objective|null`、`frozen_loads[]`、`unfrozen_events[]`（8 类原因码）、`previous_tool_queues`、`previous_locked_lot_targets`（键为 `(lot_id, step_id, pass_count)`）。
- **`diagnostics`**：`warnings[]`、`exclusions[]`、`unknown_feasibility_count`。

---

## 4. 三级断面诊断码字典（全称一一列出）

| 级别 | 诊断码 | 触发步骤 | 触发条件与处置 |
|---|---|---|---|
| **Warning** | `WARN_CUT_IN_PROCESS_OVERDUE` | 第 2 步 | `IN_PROCESS` 预计完工 `< as_of_ms`，按 `as_of_ms + overrun_grace_ms`（默认 `60_000 ms`）裁定释放时刻 |
| **Warning** | `WARN_CUT_IN_PROCESS_STALLED` | 第 2 步 | `IN_PROCESS` 预计完工早于 `as_of_ms - max_overdue_ms`（默认 `1_800_000 ms`），提示机台出站上报滞留需人工核查 |
| **Warning** | `WARN_CUT_UDT_UNKNOWN_ETR` | 第 2 步 | `UDT` 缺少修复时间，保守覆盖整段视界 `[as_of_ms, as_of_ms + horizon_ms)` 不可用 |
| **Warning** | `WARN_CUT_MANUAL_INSTR_INELIGIBLE` | 第 4 步 | 外部人工指定违反硬资格，拒绝该指令并保留原状态 |
| **Warning** | `WARN_CUT_QTIME_BREACHED` | 第 5 步 | 任意已开硬 Q-time 窗口进入 `OPEN_BREACHED`（`slack_ms < 0`），立即触发告警；未被 Hold 时仍保留为排程对象 |
| **Warning** | `WARN_CUT_BASELINE_ABSENT` | 第 7 步 | 整份 plan `PlanningBaseline` 缺失，按批次自带交期与等级补算 |
| **Warning** | `WARN_CUT_BASELINE_MISSING_LOT` | 第 7 步 | plan 基线缺个别新释放批次，按批次自带交期与等级补算 |
| **Warning** | `WARN_CUT_PRIORITY_ABSENT` | 第 7 步 | 整份 priority `PriorityView` 缺失，按批次自带 `order_class` 与 `due_at_ms` 补算 |
| **Warning** | `WARN_CUT_PRIORITY_MISSING_LOT` | 第 7 步 | priority 缺个别新释放批次，按批次自带属性补算 |
| **Warning** | `WARN_CUT_OVERRIDE_EXPIRED` | 第 7 步 | priority 人工优先度覆盖已过 `override_expires_at_ms`，自动失效回退 |
| **Exclusion** | `EXCL_CUT_HELD` | 第 3 步 | 批次处于 `HELD` 态且 `hold_release_at_ms` 为空（无限期挂起）或 `>= as_of_ms + horizon_ms`（视界外解挂），移出可排集合 |
| **Exclusion** | `EXCL_CUT_NO_ELIGIBLE_TOOL` | 第 3 步 | 扣除禁用/专用/端口兼容限制后无合格机台，移出可排集合 |
| **Exclusion** | `EXCL_CUT_QTIME_BREACHED_HOLD` | 第 5 步 | `breached_qtime_mode == "auto_hold"` 下已违约批次自动转 `HELD` |
| **Exclusion** | `EXCL_CUT_UNKNOWN_CONSTRAINT` | 第 6 步 | 关键主数据缺失导致三值可行性为 `unknown`，移出可排并单独计数 |
| **Fatal** | `ERR_CUT_INVALID_TIMESTAMP` | 第 1 步 | `as_of_ms < 0`、出现 NaN 或任意时间区间 `starts_at_ms >= ends_at_ms` |
| **Fatal** | `ERR_CUT_LOCATION_CYCLE` | 第 2 步 | `locations.parent_location_id` 存在自指或环路，或冗余位置列与 `locations` 矛盾 |
| **Fatal** | `ERR_CUT_UNKNOWN_GROUP_REF` | 第 2 步 | 机台引用不存在的机群或位置编码 |
| **Fatal** | `ERR_CUT_DUPLICATE_PK` | 第 2 步 | 输入主数据或断面存在主键重复 |
| **Fatal** | `ERR_CUT_DUPLICATE_IN_PROCESS_LOT` | 第 3 步 | 同一批次同时处于两台机台或两个槽位 `IN_PROCESS` |
| **Fatal** | `ERR_CUT_STEP_OUT_OF_RANGE` | 第 3 步 | 批次当前步号不在路线定义内 |
| **Fatal** | `ERR_CUT_TOOL_LOAD_MISMATCH` | 第 7 步 | `PRD` 机台的 `running_loads` 与 `IN_PROCESS` 批次互相不匹配 |

---

## 5. 基准数据集合成适配规范（SMT2020 Synthetic Adapter Contract）

排程核心对缺失主数据实行严格 fail-closed（返回 `unknown`，生产按 `denied` 处理）。SMT2020 原始公开数据集不含位置树、物理装卸口、FOUP 载具类型、气体、换型全对表与显式搬送路径表，因此 `resilimes/dataplat/adapters/` 在加载期必须按以下确定性规则显式合成完整主数据，并在 `CutMeta.source_kind` 标注 `"smt2020_synthetic"`。合成字段必须标明出处，不得冒充实绩。秒到毫秒只走 `contracts.timebase`。

现行 SMT2020 适配器已切出 Wave-1 子集：机台、lot（含 `candidate_tool_ids`）、PM 窗口、开窗 Q-time、换型边。位置树、端口、载具、气体与完整搬送表按本表继续补齐。

| 缺失域 | SMT2020 确定性合成规则 | 依据 |
|---|---|---|
| `locations` | 生成 3 层树：`FAB1`（`BUILDING`）→ 每个 `STNGRP` 生成 `AREA` 节点 → 每个 `STNGRP` / 机台生成 `LOC-<STNGRP>` 位置节点；无环、全部 `is_active=true` | SMT2020 `tool.txt` `STNGRP` |
| `tools` | `unit_ids = ["MAIN"]`，`max_parallel_count = 1`，`load_port_count = 3`；批处理炉管（`is_batch_tool = true`）填 `internal_carrier_buffer_capacity = 24`（非批机台填 `0`）；`aux_inventory_capacity = 0`（SMT2020 无光罩表） | `01_tools.md` + `A2` 裁定 |
| `tool_ports` | 每台机台合成 `LP1..LP3` 三个端口：`port_direction = "BOTH"`、`port_mode = "NORMAL"`、`port_mode_id = "NORMAL"`、`mode_priority = 1`、`is_enabled = true`、`allowed_carrier_types = ["FOUP_STD"]`、`allowed_sub_lot_types = null`、`location_id = tools.location_id` | `17_tool_ports.md` |
| 批次载具与气体 | 每个批次合成 `carrier_id = f"FOUP-{lot_id}"`、`carrier_type = "FOUP_STD"`；每条 `route_steps` 显式写入 `required_gas_ids = []`（明确无需气体，而非 `null`）；`process_definition_id = step_id` | 避免误触发 M05 `tool_state.consumable` / M01 `eligibility.inhibit` `unknown` |
| `setup_times` | 按 SMT2020 `setup.txt` 展开所有 `(tool_group_id, from, to)` 边；同 recipe 显式填 `0 ms`；对路线含 `STIME` 但无 `setup.txt` 行的 recipe，写入 `from_logical_recipe_id = "*"` 的 `STIME * 1000 ms`；对其余所有合格 recipe 对（含带换型机群中未在 `setup.txt` 出现且无 `STIME` 的边以及 `from_logical_recipe_id = "*"` 默认边）及无换型机群全部合格 recipe 对，显式写入 `0 ms`（与 `resilimes/smt/simulate.py` 缺省零换型语义一致） | 保证 M05 `tool_state.setup` 无缺边，引擎零例外 |
| `transfer_routes` | 对全部位置对 `(src, dst)` 显式展开完整表：同 `STNGRP` 填 `transfer_duration_ms = 60_000`，跨 `STNGRP` 填 `180_000`，`capacity_limit = null`，`is_prohibited = false` | 与 `docs/ARCHITECTURE.md` 1 min / 3 min 规则一致 |
| `qtime_zones` | 从 SMT2020 `CQT` 字段展开，固定 `anchor_mode = "END_TO_START"`、`hard = true`，`limit_ms = cqt_limit_s * 1000` | 与 `resilimes/smt/hard_qtime.py` 一致 |
| `route_steps` 合批覆盖 | 按路线每步的 `BATCHMN / BATCHMX` 除以 25 片换算并写入 `route_steps.batch_min_lots / batch_max_lots`（覆盖 `tools` 级默认值） | 与 `resilimes/smt/freeze.py` 一致 |
