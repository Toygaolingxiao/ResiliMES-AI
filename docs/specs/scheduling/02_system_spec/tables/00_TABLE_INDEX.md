# 排程全量分表项目定义书总索引（8 大业务域 · `v2` 为主并完整吸收 41 张 `catalog.py` 表）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **所属规格**：`SCHED-SS-v2.3`（契约版本 `scheduling.io/v2`）/ 附属分表定义目录
- **日期**：2026-12-14
- **设计原则（全量蓝图、以 `v2` 为主吸收 `v1`、分期实现）**：
  - **全量覆盖与向上吸收**：完整覆盖 `resilimes/schema/catalog.py` 全部 **41 张列式表（39 输入 + 2 输出）**，同时以 `schema/v2` 为主设计并零删减吸收 `v1` 必需列（含全部 `snapshot_id`、`source_row_hash`、`schedule_events` 25 列、`inhibit_rules` M01 `eligibility.inhibit` 4 列等），补齐 6 张 `v2` 扩展持久化表及运行态动态断面/输出/审计/反馈表。
  - **编码分期启用**：标记 **`v1 Must`** 的表在阶段 3–7 底座中优先实现（足够跑通 24h 全厂排程与论文实验）；标记 **`v2 预留`** 的表仅保留 Schema、接口与空表兼容，后续按需开启。

---

## 域 A · 工厂位置与设备主数据（5 张）
| 物理表名（`catalog.py` / `v2` 扩展） | 分表文档 | 实现期 | 刷新频率 |
|---|---|---|---|
| `tools`（`v2` 吸收 `tool_groups`） | [01_tools.md](./01_tools.md) | **`v1 Must`** | 变更时刷新 |
| `tool_ports`（`v2` 物理端口吸收 `v1` 端口模式） | [17_tool_ports.md](./17_tool_ports.md) | **`v1 Must`** | 变更时刷新 |
| `locations`（`v2` 新增扩展主表） | [16_locations.md](./16_locations.md) | **`v1 Must`** | 布局变更刷新 |
| `tool_recipe_capability` | [02_tool_recipe_capability.md](./02_tool_recipe_capability.md) | **`v1 Must`** | 分钟 / 事件 |
| `process_gas_capability` | [03_process_gas_capability.md](./03_process_gas_capability.md) | **`v1 Must`** | 变更时刷新 |

## 域 B · 工艺路线、工时与换型（8 张）
| 物理表名 | 分表文档 | 实现期 | 刷新频率 |
|---|---|---|---|
| `route_steps` | [04_route_steps.md](./04_route_steps.md) | **`v1 Must`** | 按天 / 版本 |
| `process_time_matrix` | [05_process_time_matrix.md](./05_process_time_matrix.md) | **`v1 Must`** | 按天 / 版本 |
| `setup_times` | [06_setup_times.md](./06_setup_times.md) | **`v1 Must`** | 按天 / 版本 |
| `rework_rules` | [18_v2_route_and_bonding.md](./18_v2_route_and_bonding.md) | `v1 基础 / v2 全量` | 按天 / 版本 |
| `step_skip_rules` | [18_v2_route_and_bonding.md](./18_v2_route_and_bonding.md) | `v1 基础 / v2 全量` | 按天 / 版本 |
| `bonding_tools`、`bonding_rules`、`branch_rules` | [18_v2_route_and_bonding.md](./18_v2_route_and_bonding.md) | `v2 预留` | 按天 / 版本 |

## 域 C · 约束规则与 Q-time（3 张）
| 物理表名 | 分表文档 | 实现期 | 刷新频率 |
|---|---|---|---|
| `inhibit_rules`、`inhibit_exceptions` | [07_inhibit_rules.md](./07_inhibit_rules.md) | **`v1 Must`** | 分钟 / 事件 |
| `qtime_zones` | [08_qtime_zones.md](./08_qtime_zones.md) | **`v1 Must`** | 按天 / 版本 |

## 域 D · 保养、累计计数、调机片与日历（9 张）
| 物理表名 | 分表文档 | 实现期 | 刷新频率 |
|---|---|---|---|
| `maintenance_windows` | [09_maintenance_windows.md](./09_maintenance_windows.md) | **`v1 Must`** | 小时 / 事件 |
| `schedule_parameters` | [20_v2_counters_dummy_and_alarms.md](./20_v2_counters_dummy_and_alarms.md) | **`v1 Must`** | 变更时刷新 |
| `cumulative_counters`、`film_counters`、`dummy_policies`、`conditioning_dummy_policies`、`alarm_blocks`、`factory_calendar`、`tool_parameters` | [20_v2_counters_dummy_and_alarms.md](./20_v2_counters_dummy_and_alarms.md) | `v2 预留` | 按各自特性 |

## 域 E · 物流搬送、辅助资源与位置细则（5 张）
| 物理表名 | 分表文档 | 实现期 | 刷新频率 |
|---|---|---|---|
| `transfer_routes`、`aux_resources` | [10_transfer_routes_and_aux.md](./10_transfer_routes_and_aux.md) | **`v1 Must`** | 变更时刷新 |
| `lot_location_rules`、`step_location_rules`、`macro_transfer_rules` | [21_v2_location_rules_and_releases.md](./21_v2_location_rules_and_releases.md) | `v2 预留` | 变更时刷新 |

## 域 F · 外部指令与派工预约（7 张）
| 物理表名 | 分表文档 | 实现期 | 刷新频率 |
|---|---|---|---|
| `manual_instructions`、`dispatch_reservations`、`tool_designations`、`eligible_tool_instructions`、`upstream_priority_instructions`、`upstream_location_instructions`、`remeasurement_instructions` | [19_v2_external_instructions.md](./19_v2_external_instructions.md) | `v2 预留` | 实时 / 事件 |

## 域 G · 放行计划与实时动态断面（`lots` + 4 份动态断面）
| 物理表名 / 内存对象 | 分表文档 | 实现期 | 说明 |
|---|---|---|---|
| `lot_releases` | [21_v2_location_rules_and_releases.md](./21_v2_location_rules_and_releases.md) | **`v1 Must`** | 投片/放行计划（M02 `window.release`） |
| `lots`（`v1` 输入表）→ `fab_cut.lot_states` | [12_lot_state_cut.md](./12_lot_state_cut.md) | **`v1 Must`** | 批次物理四态、正交返工、开工时刻、前道记录、FOUP、三级位置及 `lots(v1)` 映射 |
| `fab_cut.tool_states` | [11_tool_state_cut.md](./11_tool_state_cut.md) | **`v1 Must`** | 设备 E10、多槽位在制、`SBY` 子单元历史、`port_states[]` |
| `fab_cut.active_qtimes` / `aux_states` / `group_wip` | [13_active_qtime_and_aux_cut.md](./13_active_qtime_and_aux_cut.md) | **`v1 Must`** | 已开 Q-time（链式+嵌套）、光罩占用、折算合批与扣 PM 的机群负荷 |
| `carry_over`（上一版 `ScheduleOutput` 输入）& `targets` | [23_carry_over_and_targets_cut.md](./23_carry_over_and_targets_cut.md) | **`v1 Must`** | 上版计划头信息、继承冻结负荷、8 类解冻明细、上版队列/目标快照、P1 缓存引用与 P4 目标 |

## 域 H · 排程输出与双视角（`ScheduleOutput` 完整输出集）
| 物理表名 / 输出对象 | 分表文档 | 实现期 | 说明 |
|---|---|---|---|
| `schedule_events`、`tool_nonprod_events`（`v2` 新增）、`aux_resource_events` | [14_schedule_events.md](./14_schedule_events.md) | **`v1 Must`** | 机台视角（`what-next`）：生产吸收 `v1` 全部 25 列并扩展 `v2` 4 列，非生产拆表，甘特合并渲染 |
| `lot_plans` & `transfer_events`（`v2` 新增） | [15_lot_plans_and_transfers.md](./15_lot_plans_and_transfers.md) | **`v1 Must`** | 批次视角（`where-next`）：加工、`SKIPPED`、`TRANSFER`、物理二次搬送与违规改派 |
| `PlanMeta`、`qtime_audit`、`unscheduled`、`PlanDiff`、`PlanMetrics`、`PlanProvenance`、`ScheduleFeedback` | [22_output_audit_and_summary.md](./22_output_audit_and_summary.md) | **`v1 Must`** | 计划元信息、Q-time 审计（含 `LIVE_AT_HORIZON`）、未排清单、近窗变动率公式、预期 KPI、P5 出处与上行反馈 |

---

## `catalog.py` `schema/v1` → `schema/v2` 演进与吸收对照

现行 `resilimes/schema/catalog.py` 为 `schema/v1`（41 张表，`validate_table()` 严格拒收缺列/多列），`resilimes/schema/arrow.py` 仅支持标量类型与特例 `aux_resource_ids`。本规格以 `v2` 为目标真值，后续在独立 `feat(schema)` PR 中一次性升级 `catalog.py` 与 `arrow.py`：

1. **零改动的 `catalog.py` v1 表（26 张）**：表 18（5 张）、表 19（7 张）、表 20（8 张）、表 21（4 张）、`aux_resource_events`（1 张）与 `lots`（1 张，保持 20 列不变，在 [12_lot_state_cut.md](./12_lot_state_cut.md) 映射到运行态 `lot_states`），与现行 `catalog.py` 完全一致，当前直接通过 `validate_table()`。
2. **向上兼容扩展的 `catalog.py` v1 表（14 张，完整吸收全部 `v1` 列，仅做增补）**：
   - `tools`（吸收 `tool_groups` 的 4 列，并新增 `tool_name / building_id / unit_ids / load_port_count / internal_carrier_buffer_capacity / port_aggregation_rule / is_batch_tool / batch_min_lots / batch_max_wait_ms / hot_batch_wait_ms / is_bottleneck_candidate / mdm_version / updated_at`；保留 `v1` 导入适配器按 `(snapshot_id, tool_id)` 自动拼接 `tools + tool_groups`）；
   - `tool_ports`（保留 `v1` `port_mode_id / mode_priority / is_enabled`，升级主键含 `port_id`，新增 `port_direction / port_mode / allowed_carrier_types / allowed_sub_lot_types / location_id / mdm_version`）；
   - `tool_recipe_capability` / `process_gas_capability`（升级主键纳入非空 `unit_id`，并新增资格/切气扩展列）；
   - `route_steps`（保留 `v1` 全部列含 `process_definition_id / machine_recipe_id / average_tact_s`，新增 `logical_recipe_id / required_gas_ids / batch_min_lots / batch_max_lots` 等）；
   - `process_time_matrix` / `setup_times`（保留 `v1` 全部列与枚举，无空主键，新增 `tool_group_id` 与 `*_ms` 列）；
   - `inhibit_rules` / `inhibit_exceptions`（保留 `v1` 全部 M01 `eligibility.inhibit` 8 键型列，新增 `unit_id / logical_recipe_id / effective_from / effective_until / reason / approved_by`）；
   - `qtime_zones`（保留 `v1` `product_id / process_id`，新增 `rule_id / route_id / origin/target_step_id / limit_ms / anchor_mode / kind / parent_rule_id / chain_id / chain_index / hard`）；
   - `maintenance_windows`（保留 `v1` 全部列，新增 `instance_id / unit_id / kind / semantics_flag / is_movable / pm_description`）；
   - `transfer_routes` / `aux_resources`（保留 `v1` 全部列含 `resource_type / is_active`，新增 `transfer_duration_ms / home_location_id / mount_ms`）；
   - `schedule_events`（保留 `v1` 全部 25 列零删减，`aux_resource_ids` 在 `v2` 升为 `DataType.LIST_ID`，新增 `v2` 4 列 `unit_id / load_id / pass_count / processing_duration_ms`；在 `feat(schema)` 落地前，v1 导出模式按精确 25 列投影并通过 `validate_table(table, "schedule_events")`）。
3. **并入 `tools` 的 `v1` 兼容表（1 张）**：`tool_groups` 的 4 列在 `v2` 中已吸收进 `tools`，在 `catalog.py` `v1` 注册表中原样保留供既有回归测试与 `v1` 导入兼容，在 `v2` 中标记为 `v1-only`（不单独输出）。
4. **新增注册的 `schema/v2` 持久化表（6 张）**：`locations`、`tool_nonprod_events`、`lot_plans`、`transfer_events`、`qtime_audit`、`unscheduled`。综上：`v1` 注册表维持 41 张，`v2` 活跃数据集为 **46 张**（26 不变 + 14 扩展 + 6 新增，加上 `tool_groups` `v1-only` 兼容定义合计 47 项）。
5. **`arrow.py` 类型扩展需求**：新增 `LIST_ID`（`pa.list_(pa.string())`）、`DURATION_MS`（`pa.int64()`），复杂嵌套结构（`running_loads / unit_history / port_states`）在 Parquet 归档时可采用 Arrow `struct/map` 或 JSON 字符串列。
