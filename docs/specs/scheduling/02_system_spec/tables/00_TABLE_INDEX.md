# 排程全量分表项目定义书总索引（8 大业务域 · 41 张 `catalog.py` 全覆盖 + 扩展表）

- **所属规格**：`SCHED-SS-v2.2`（契约版本 `scheduling.io/v2`）/ 附属分表定义目录
- **日期**：2026-12-14
- **设计原则（全量蓝图、分期实现）**：
  - **设计全量覆盖**：完整覆盖 `resilimes/schema/catalog.py` 全部 **41 张强类型列式表（39 输入 + 2 输出）**，并补齐 `locations`、`tool_nonprod_events` 以及运行态动态断面/双视角表。
  - **编码分期启用**：标记 **`v1 Must`** 的表在阶段 3–7 底座中优先实现（足够跑通 24h 全厂排程与论文实验）；标记 **`v2 预留`** 的表仅保留 Schema、接口与空表兼容，后续按需开启，不提前背负复杂非标功能包袱。

---

## 域 A · 工厂位置与设备主数据（5 张）
| 物理表名（`catalog.py` / 扩展） | 分表文档 | 实现期 | 刷新频率 |
|---|---|---|---|
| `tools` + `tool_groups` | [01_tools.md](./01_tools.md) | **`v1 Must`** | 变更时刷新 |
| `tool_ports` | [17_tool_ports.md](./17_tool_ports.md) | **`v1 Must`** | 变更时刷新 |
| `locations`（扩展主表） | [16_locations.md](./16_locations.md) | **`v1 Must`** | 布局变更刷新 |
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

## 域 G · 放行计划与实时动态断面（`lots` + 3 份动态断面）
| 物理表名 / 内存对象 | 分表文档 | 实现期 | 说明 |
|---|---|---|---|
| `lot_releases` | [21_v2_location_rules_and_releases.md](./21_v2_location_rules_and_releases.md) | **`v1 Must`** | 投片/放行计划（`C18`） |
| `lots` → `fab_cut.lot_states` | [12_lot_state_cut.md](./12_lot_state_cut.md) | **`v1 Must`** | 批次五态、开工时刻、前道记录、FOUP、三级位置 |
| `fab_cut.tool_states` | [11_tool_state_cut.md](./11_tool_state_cut.md) | **`v1 Must`** | 设备 E10、多槽位在制、`SBY` 子单元历史、`port_states[]` |
| `fab_cut.active_qtimes` / `aux_states` / `group_wip` | [13_active_qtime_and_aux_cut.md](./13_active_qtime_and_aux_cut.md) | **`v1 Must`** | 已开 Q-time（链式+嵌套）、光罩占用、机群 WIP |
| `carry_over`（**上一版 `ScheduleOutput` 输入**）& `targets` | [23_carry_over_and_targets_cut.md](./23_carry_over_and_targets_cut.md) | **`v1 Must`** | 上版计划头信息、继承冻结负荷、8 类解冻明细、上版队列/目标快照（算 `nervousness` 与二次搬送）、P1/P4 目标与规则冲突记录 |

## 域 H · 排程输出与双视角（`ScheduleOutput` 完整输出集）
| 物理表名 / 输出对象 | 分表文档 | 实现期 | 说明 |
|---|---|---|---|
| `schedule_events`、`tool_nonprod_events`（扩展）、`aux_resource_events` | [14_schedule_events.md](./14_schedule_events.md) | **`v1 Must`** | 机台视角（`what-next`）：生产严守 `catalog.py` non-nullable，非生产拆表，甘特合并渲染 |
| `lot_plans` & `transfer_events`（扩展） | [15_lot_plans_and_transfers.md](./15_lot_plans_and_transfers.md) | **`v1 Must`** | 批次视角（`where-next`）：加工、`SKIPPED`、`TRANSFER` 与二次搬送统计 |
| `PlanMeta`、`qtime_audit`、`unscheduled`、`PlanDiff`、`PlanMetrics`、`PlanProvenance` | [22_output_audit_and_summary.md](./22_output_audit_and_summary.md) | **`v1 Must`** | 计划元信息、Q-time 审计、未排清单、变动率公式、预期 KPI 与 P5 三档出处 |
