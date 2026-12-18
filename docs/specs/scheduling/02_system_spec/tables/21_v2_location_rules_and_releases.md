# 分表 21 · 批次放行计划与精细位置规则表（1 张 `v1 启用` + 3 张 `v2 预留`）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **实现期标注**：`lot_releases` 为 **`v1 启用`**（对应 M02 `window.release` 放行时刻与投片计划）；其余 3 张位置细则表为 **`v2 预留`**（空表兼容）
- **基线定义**：严格按 `resilimes/schema/catalog.py` 精确列定义（所有表均含 `snapshot_id` 与 `source_row_hash`）

---

## 1. `lot_releases`（批次放行 / 投片计划表 · 对应 M02 `window.release` · **`v1 启用`**）
- **PK**：`(snapshot_id, lot_id)`
- **Sort By**：`release_at, lot_id`

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 可空 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | 否 | 持久化主键前缀 | `"20261214004000_000"` |
| `lot_id` | 批次编号 | `id` | 否 | 待放行或已放行批次 ID | `"LOT-2001"` |
| `release_at` | 最早放行时刻 | `timestamp[us, UTC]` | 否 | 任何工序开工不得早于 `release_at`（等号通过，对应 M02 `window.release`） | `2026-12-14T06:00:00Z` |
| `wafer_count` | 投片片数 | `int32` | 否 | 批次晶圆片数（`>= 1`） | `25` |
| `source_row_hash` | 审计哈希 | `string` | 是 | 来源行哈希 | `"sha256:..."` |

---

## 2. `lot_location_rules`（批次级位置禁止规则 · 对应 M01 `eligibility.location.*` · `v2 预留`）
- **PK**：`(snapshot_id, lot_id, step_id, location_id)`
- **列**：`lot_id: id`, `product_id: id`, `route_id: id`, `step_id: id`, `location_id: id`, `is_prohibited: bool`。
- **说明**：限定特定批次在某道工序禁止进入或使用某位置。

## 3. `step_location_rules`（工序级位置允许/禁止规则 · 对应 `M01 `eligibility.location.*` / M06→M01 `instruction.location`` · `v2 预留`）
- **PK**：`(snapshot_id, product_id, route_id, step_id, location_id)`
- **列**：`product_id: id`, `route_id: id`, `step_id: id`, `location_id: id`, `is_permitted: bool`, `is_prohibited: bool`。
- **说明**：规定某产品某道工序允许或禁止在指定区域/厂区加工。

## 4. `macro_transfer_rules`（宏观跨区搬送指令 · 对应 `M01 `eligibility.location.*` / M06→M01 `instruction.location`` · `v2 预留`）
- **PK**：`(snapshot_id, product_id, route_id, step_id, destination_location_id)`
- **列**：`product_id: id`, `route_id: id`, `step_id: id`, `destination_location_id: id`, `status: id`, `is_cancelled: bool`。
- **说明**：高阶物流调度下发的跨区/跨厂宏观流向规则。
