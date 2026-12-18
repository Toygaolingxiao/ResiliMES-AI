# 分表 20 · 累计计数、调机片、报警与工厂日历表（`v2 预留` · 8 张 `catalog.py` 表）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **实现期标注**：**`v2 预留`**（`schedule_parameters` 在 v1 读取基础窗口参数；其余 7 张表仅保留 Schema、外键与空表兼容，v1 编码期不实现累计膜厚/假片自动插入/在线报警拦截，按需在 v2 启用）
- **基线定义**：严格按 `resilimes/schema/catalog.py` 精确列定义（所有表均含 `snapshot_id` 与 `source_row_hash`）

---

## 1. `cumulative_counters`（机台累计计数器 · 对应 M05 `tool_state.cumulative_pm` · `v2 预留`）
- **PK**：`(snapshot_id, tool_id, site_position_id, counter_name)`
- **列**：`tool_id: id`, `site_position_id: id?`, `counter_name: id`, `counter_value: float64`。
- **说明**：记录扩散炉/CVD 等设备当前累计膜厚、片数或射频时长，用于触发累计型保养。

## 2. `film_counters`（物理 Recipe 膜厚增量表 · 对应 M05 `tool_state.cumulative_pm` · `v2 预留`）
- **PK**：`(snapshot_id, tool_id, physical_recipe_id)`
- **列**：`tool_id: id`, `physical_recipe_id: id`, `film_count: float64`。
- **说明**：每执行一次 `physical_recipe_id` 对机台膜厚累计值的增量。

## 3. `dummy_policies`（假片更换策略表 · 对应 M05 `tool_state.cumulative_pm` · `v2 预留`）
- **PK**：`(snapshot_id, tool_id, dummy_name, manage_item)`
- **列**：`tool_id: id`, `dummy_name: id`, `manage_item: id`, `current_value: float64`, `alert_value: float64`。
- **说明**：炉管假片（Dummy Wafer）累计膜厚当前值与报警更换阈值。

## 4. `conditioning_dummy_policies`（空闲调机片策略 · 对应 M05 `tool_state.conditioning` · `v2 预留`）
- **PK**：`(snapshot_id, tool_id)`
- **列**：`tool_id: id`, `max_idle_s: duration_s`。
- **说明**：机台空闲超过 `max_idle_s`（结合 `ToolStateCut.unit_history.last_finished_at_ms` 判定）时，下次量产开工前须先跑一炉 `sub_lot_type="DM"` 调机片。

## 5. `alarm_blocks`（在线报警阻断表 · 对应 M01+M02 `eligibility.alarm_deny` · `v2 预留`）
- **PK**：`(snapshot_id, lot_id, tool_id, recipe_id)`
- **列**：`lot_id: id`, `tool_id: id`, `recipe_id: id`。
- **说明**：在线 FDC/APC 报警触发的特定 `(lot, tool, recipe)` 禁止开工组合。

## 6. `factory_calendar`（工厂工作日历 · 对应 M02 `window.calendar` · `v2 预留`）
- **PK**：`(snapshot_id, calendar_date)`
- **列**：`calendar_date: date32`, `is_working_day: bool`。
- **说明**：非 24/7 运行厂区或岁修停产日历（SMT2020 为 24/7 连续运行，本表可选）。

## 7. `tool_parameters`（机台级扩展参数 · 对应 `M05 `tool_state.cumulative_pm` / M01 `eligibility.tool_mode`` · `v2 预留`）
- **PK**：`(snapshot_id, tool_id, parameter_name)`
- **列**：`tool_id: id`, `parameter_name: id`, `value_string: string?`, `value_int: int64?`, `value_float: float64?`, `value_bool: bool?`。
- **说明**：强类型多值列（每行仅 1 个 `value_*` 非空），存放单机台保养阈值、维护时长等参数。

## 8. `schedule_parameters`（全局排程参数 · `v1 启用`）
- **PK**：`(snapshot_id, parameter_name)`
- **列**：`parameter_name: id`, `value_string: string?`, `value_int: int64?`, `value_float: float64?`, `value_bool: bool?`, `value_timestamp: timestamp_us?`。
- **说明**：存放全局窗口长度、冻结区参数、排除端口模式等系统级配置。
