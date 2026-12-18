# 分表 19 · 外部指令、指定与派工预约表（`v2 预留` · 7 张 `catalog.py` 表）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **实现期标注**：**`v2 预留`**（v1 仅通过 `ScheduleInput.targets.active_instructions` 预留人工覆盖接口，不要求实现全部 7 张上游指令表的复杂优先级解析；空表兼容）
- **基线定义**：严格按 `resilimes/schema/catalog.py` 精确列定义（所有表均含 `snapshot_id` 与 `source_row_hash`）

---

## 1. `manual_instructions`（人工指定指令 · 对应 `M06→M01 `instruction.recipe` / M06→M01 `instruction.tool_set``）
- **PK**：`(snapshot_id, instruction_id)`
- **列**：`instruction_id: id`, `lot_id: id`, `product_id: id?`, `step_id: id`, `designated_tool_id: id?`, `designated_recipe_id: id?`, `consistency_code: id?`, `valid_from: timestamp_us?`, `valid_to: timestamp_us?`。
- **说明**：在有效窗口 `[valid_from, valid_to)` 内优先于自动冻结区；违反硬资格则拒绝并记 `WARN_CUT_MANUAL_INSTR_INELIGIBLE`。

## 2. `dispatch_reservations`（派工预约 · 对应 `M01 `eligibility.location.*` / 数据层初始条件（冻结占用，不进约束表）`）
- **PK**：`(snapshot_id, lot_id, step_id)`
- **列**：`lot_id: id`, `step_id: id`, `tool_id: id`。
- **说明**：外部派工系统已为批次预留的机台锁定记录。

## 3. `tool_designations`（指定机台表 · 对应 `M01 `eligibility.location.*` / 数据层初始条件（冻结占用，不进约束表）`）
- **PK**：`(snapshot_id, lot_id, step_id)`
- **列**：`lot_id: id`, `product_id: id`, `route_id: id`, `step_id: id`, `designated_tool_id: id`。
- **说明**：强制要求指定 `(lot_id, step_id)` 必须在 `designated_tool_id` 上执行。

## 4. `eligible_tool_instructions`（MES 候选机台白名单 · 对应 M01 来源覆盖行 / M07 `dedication.rework_return_tool`）
- **PK**：`(snapshot_id, lot_id, step_id, tool_id)`
- **列**：`lot_id: id`, `product_id: id`, `route_id: id`, `step_id: id`, `tool_id: id`。
- **说明**：由上游 MES 显式下发的单批次可用机台候选集（与 `tool_recipe_capability` 取交集）。

## 5. `upstream_priority_instructions`（上游优先序指令 · 对应 M06→M12 `instruction.priority`）
- **PK**：`(snapshot_id, lot_id, step_id)`
- **列**：`lot_id: id`, `route_id: id`, `step_id: id`, `preferred_tool_id: id?`, `priority_rank: int32`。
- **说明**：上游计划或规则引擎下发的工序级推荐机台与排序名次。

## 6. `upstream_location_instructions`（上游位置/厂区指令 · 对应 M06→M01 `instruction.location`）
- **PK**：`(snapshot_id, lot_id, step_id)`
- **列**：`lot_id: id`, `product_id: id`, `route_id: id`, `step_id: id`, `facility_id: id?`, `schedule_flag: id?`。
- **说明**：指定工序必须执行的厂区/设施约束。

## 7. `remeasurement_instructions`（复测指定表 · 对应 M01 `eligibility.location.*`）
- **PK**：`(snapshot_id, lot_id, step_id)`
- **列**：`lot_id: id`, `product_id: id`, `route_id: id`, `step_id: id`, `tool_id: id`。
- **说明**：量测复测时强制回到原量测机台或指定复测机台。
