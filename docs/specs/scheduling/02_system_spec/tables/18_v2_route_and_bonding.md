# 分表 18 · 键合、分支、返工与跳步规则表（`v2 预留` · 5 张 `catalog.py` 表）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **实现期标注**：**`v2 预留`**（`rework_rules` 与 `step_skip_rules` 在 v1 仅做简化适配；`bonding_*`、`branch_rules` 仅保留 Schema 与空表兼容，v1 编码期不实现复杂约束逻辑）
- **基线定义**：严格按 `resilimes/schema/catalog.py` 精确列定义（所有表均含 `snapshot_id: id (not null)` 与 `source_row_hash: string (nullable)` 审计列）

---

## 1. `bonding_tools`（键合机台清单 · 对应 M08 `sync.pairing` · `v2 预留`）
- **PK**：`(snapshot_id, tool_id)`

| 物理列名 | 中文名 | 类型 | 可空 | 说明 |
|---|---|---|---|---|
| `tool_id` | 键合机台 ID | `id` | 否 | 参与晶圆键合同步约束的设备标识 |

## 2. `bonding_rules`（晶圆键合配对规则 · 对应 M08 `sync.pairing` · `v2 预留`）
- **PK**：`(snapshot_id, bonding_rule_id)`

| 物理列名 | 中文名 | 类型 | 可空 | 说明 |
|---|---|---|---|---|
| `bonding_rule_id` | 键合规则 ID | `id` | 否 | 规则唯一标识 |
| `bonding_name` | 键合工艺名称 | `string` | 是 | 展示名称 |
| `device_product_id` | 器件晶圆产品 ID | `id` | 否 | 主批次产品 |
| `base_product_id` | 基底晶圆产品 ID | `id` | 否 | 必须同步配对消耗的伙伴批次产品 |
| `route_id` | 工艺路线 ID | `id` | 否 | 适用路线 |
| `bonding_step_id` | 键合工序 ID | `id` | 否 | 要求两批次与机台原子同步开工的工序 |

## 3. `branch_rules`（分支路线返回规则 · 对应 M03 `route.branch_return` · `v2 预留`）
- **PK**：`(snapshot_id, product_route_id, branch_route_id, branch_entry_step_id)`

| 物理列名 | 中文名 | 类型 | 可空 | 说明 |
|---|---|---|---|---|
| `product_route_id` | 主工艺路线 ID | `id` | 否 | 批次所属主路线 |
| `branch_route_id` | 分支路线 ID | `id` | 否 | 切入的子分支路线 |
| `branch_entry_step_id` | 分支入口工序 ID | `id` | 否 | 进入分支时压入 `flow_stack` 的工序 |
| `return_step_id` | 规定返回工序 ID | `id` | 否 | 离开分支后唯一允许返回的主路线工序 |

## 4. `rework_rules`（返工返回规则 · 对应 M03 `route.rework_return` · `v1 基础支持 / v2 全量`）
- **PK**：`(snapshot_id, product_route_id, rework_route_id, rework_entry_step_id)`

| 物理列名 | 中文名 | 类型 | 可空 | 说明 |
|---|---|---|---|---|
| `product_route_id` | 主工艺路线 ID | `id` | 否 | 批次所属主路线 |
| `rework_route_id` | 返工路线 ID | `id` | 否 | 故障或量测失败后执行的返工路线 |
| `rework_entry_step_id` | 返工入口工序 ID | `id` | 否 | 触发返工的起始工序 |
| `return_step_id` | 返工后返回工序 ID | `id` | 否 | 返工完成后重新汇入主路线的工序 |

## 5. `step_skip_rules`（工序跳步规则 · 对应 M03 `route.order_skip` · `v1 基础支持 / v2 全量`）
- **PK**：`(snapshot_id, product_id, route_id, step_id)`

| 物理列名 | 中文名 | 类型 | 可空 | 说明 |
|---|---|---|---|---|
| `product_id` / `route_id` / `step_id` | 产品 / 路线 / 工序 ID | `id` | 否 | 允许跳过的目标工序 |
| `skip_code` | 跳步原因/规则码 | `id` | 否 | 如抽检免测码；命中时在 `lot_plans` 中标 `SKIPPED` |
