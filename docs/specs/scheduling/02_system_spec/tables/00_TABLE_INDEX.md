# 排程分表项目定义书总索引（Table Specifications Index）

- **所属规格**：`SCHED-SS-v2.2`（契约版本 `scheduling.io/v2`）/ 附属分表定义目录
- **日期**：2026-12-14
- **与 `resilimes/schema/catalog.py` 的关系**：`catalog.py`（41 张列式表、308 字段）是持久化交换层的唯一真值。本目录定义的 17 份分表覆盖其 **v1 活跃子集**（并补齐 `locations` 与 `tool_nonprod_events` 扩展表），所有持久化表均遵守 `catalog.py` 的 `snapshot_id` 主键前缀与整秒精度（毫秒仅限运行态内存）；输出侧将生产事件（`schedule_events`）与非生产机台占用（`tool_nonprod_events`）拆表存储，甘特展示层合并渲染。

---

## 1. 主数据分表（独立 Parquet 存储 + 内存只读缓存，分级刷新）

| 序号 | 分表文档 | 物理文件 | 刷新频率 | 对齐 `catalog.py` |
|---:|---|---|---|---|
| 01 | [01_tools.md](./01_tools.md) | `tools.parquet` | 变更时刷新 | `tools` + `tool_groups` + `tool_ports`（扩展腔体/三级位置） |
| 02 | [02_tool_recipe_capability.md](./02_tool_recipe_capability.md) | `tool_recipe_capability.parquet` | 分钟 / 事件增量 | `tool_recipe_capability` |
| 03 | [03_process_gas_capability.md](./03_process_gas_capability.md) | `process_gas_capability.parquet` | 变更时刷新 | `process_gas_capability` |
| 04 | [04_route_steps.md](./04_route_steps.md) | `route_steps.parquet` | 按天 / 版本 | `route_steps` + `step_skip_rules`（扩展 `required_gas_ids`） |
| 05 | [05_process_time_matrix.md](./05_process_time_matrix.md) | `process_time_matrix.parquet` | 按天 / 版本 | `process_time_matrix` |
| 06 | [06_setup_times.md](./06_setup_times.md) | `setup_times.parquet` | 按天 / 版本 | `setup_times` |
| 07 | [07_inhibit_rules.md](./07_inhibit_rules.md) | `inhibit_rules.parquet` & `inhibit_exceptions.parquet` | 分钟 / 事件增量 | `inhibit_rules` + `inhibit_exceptions` |
| 08 | [08_qtime_zones.md](./08_qtime_zones.md) | `qtime_zones.parquet` | 按天 / 版本 | `qtime_zones`（扩展 `anchor_mode`、`parent_rule_id`、`chain_id`） |
| 09 | [09_maintenance_windows.md](./09_maintenance_windows.md) | `maintenance_windows.parquet` | 小时 / 事件 | `maintenance_windows` |
| 10 | [10_transfer_routes_and_aux.md](./10_transfer_routes_and_aux.md) | `transfer_routes.parquet` & `aux_resources.parquet` | 变更时刷新 | `transfer_routes` + `aux_resources` |
| 16 | [16_locations.md](./16_locations.md) | `locations.parquet` | 厂区布局变更时刷新 | 新增位置主表（`building → floor → area → stocker/port` 与库容上限） |
| 17 | [17_tool_ports.md](./17_tool_ports.md) | `tool_ports.parquet` | 端口配置变更时刷新 | `tool_ports`（独立 Load Port 规格、载具兼容性与 P2/P3 分工） |

## 2. 动态断面分表（每次 5 分钟或事件触发时由 `CutBuilder` 生成）

| 序号 | 分表文档 | 内存 / 归档对象 | 说明 |
|---:|---|---|---|
| 11 | [11_tool_state_cut.md](./11_tool_state_cut.md) | `fab_cut.tool_states` | 设备 E10 六态、多槽位在制、`SBY` 子单元历史（recipe/gas/完工时刻）、不可用区间 |
| 12 | [12_lot_state_cut.md](./12_lot_state_cut.md) | `fab_cut.lot_states` | 批次五态、开工时刻、前道执行记录、三级物理位置、挂起/返工/号机记忆 |
| 13 | [13_active_qtime_and_aux_cut.md](./13_active_qtime_and_aux_cut.md) | `fab_cut.active_qtimes` / `aux_states` / `group_wip` | 已开 Q-time 计时器（支持链式+嵌套）、光罩等辅助资源占用、机群在制负荷 |

## 3. 排程输出分表（`ScheduleOutput` 双视角与列式导出）

| 序号 | 分表文档 | 导出 Parquet 文件 | 说明 |
|---:|---|---|---|
| 14 | [14_schedule_events.md](./14_schedule_events.md) | `schedule_events.parquet` & `tool_nonprod_events.parquet` & `aux_resource_events.parquet` | 机台视角（`what-next`）：生产事件严守 `catalog.py` non-nullable，非生产块独立存表，甘特合并渲染 |
| 15 | [15_lot_plans_and_transfers.md](./15_lot_plans_and_transfers.md) | `lot_plans.parquet` & `transfer_events.parquet` | 批次视角（`where-next`），包含加工段、`SKIPPED` 与 `TRANSFER` 搬送段及二次搬送标记 |
