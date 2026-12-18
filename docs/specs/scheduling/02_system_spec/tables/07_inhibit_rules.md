# 分表 07 · 禁用规则与例外放行表（`inhibit_rules.parquet` & `inhibit_exceptions.parquet`）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **表名**：`inhibit_rules` + `inhibit_exceptions`（以 `v2` 为主并完整吸收 `catalog.py` v1 支撑 M01 `eligibility.inhibit` 8 种键型的全部列）
- **类别**：准静态主数据（独立 Parquet 文件 + 内存只读缓存）
- **刷新频率**：分钟级或工程变更事件增量刷新（最终执行前 P3 仍做实时检查）
- **主键（PK）**：
  - `inhibit_rules`：`(snapshot_id, rule_id)`
  - `inhibit_exceptions`：`(snapshot_id, rule_id, except_lot_id)`
- **排序键（Sort By）**：`inhibit_rules` 按 `rule_type, tool_id, product_id`

---

## 1. `inhibit_rules` 项目定义（完整支持 M01 `eligibility.inhibit` 8 种禁用键型）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 版本归属 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | 否 | `v1` | `YYYYMMDDHHMMSS_mmm` | 持久化快照主键前缀 | `"20261214004000_000"` |
| `rule_id` | 禁用规则编号 | `id` | `str` | PK | 否 | `v1` | 唯一字符串 | 禁用规则 ID，供例外表关联与冲突/拒绝证据引用 | `"INH-20261214-009"` |
| `rule_type` | 禁用键型声明 | `id` | `str` | — | **否** | `v1` | M01 `eligibility.inhibit` 8 种标准键型：`product` / `flow_step_product` / `flow_step_product_tool` / `tool` / `machine_recipe` / `tool_machine_recipe` / `process_definition_tool` / `flow_step`（及 `v2` 扩展 `logical_recipe_tool`） | **决定哪些列必须非空、哪些列允许为 `null` 通配**；绝不把 `null` 无条件视为通配 | `"tool_machine_recipe"` |
| `product_id` | 受限产品 | `id` | `str \| None` | — | 是 | `v1` | 依 `rule_type` 决定 | 禁用特定产品 | `"PROD-A28"` |
| `route_id` | 受限路线（Flow） | `id` | `str \| None` | — | 是 | `v1` | 依 `rule_type` 决定 | 禁用特定工艺路线 | `null` |
| `step_id` | 受限工序 | `id` | `str \| None` | — | 是 | `v1` | 依 `rule_type` 决定 | 禁用特定工序 | `"L2-ETCH-020"` |
| `tool_id` | 受限机台 | `id` | `str \| None` | FK → `tools` | 是 | `v1` | 依 `rule_type` 决定 | 指定禁用机台 | `"ETCH-07"` |
| `unit_id` | 受限腔体 / Tube | `id` | `str \| None` | — | 是 | `v2` | `null` 表示整机禁用 | 仅禁用多腔机台的某一腔体 | `"CH-B"` |
| `machine_recipe_id` | 受限物理 Recipe | `id` | `str \| None` | — | 是 | `v1` | 依 `rule_type` 决定 | 支撑 M01 `eligibility.inhibit` 的 `machine_recipe` 与 `tool + machine_recipe` 键型 | `"MRCP-ETCH-02"` |
| `logical_recipe_id` | 受限逻辑 Recipe | `id` | `str \| None` | — | 是 | `v2` | `null` 表示通配 | 扩展支持按逻辑 Recipe 维度禁用 | `"LRCP-ETCH-02"` |
| `process_definition_id` | 受限工艺定义 ID | `id` | `str \| None` | — | 是 | `v1` | 依 `rule_type` 决定 | 支撑 M01 `eligibility.inhibit` 的 `process_definition + tool` 键型（关联 `route_steps.process_definition_id`） | `"PD-ETCH-L2"` |
| `sub_lot_type` | 受限批次子类型 | `id` | `str \| None` | — | 是 | `v1` | `null` 表示所有子类型；非空如 `"PROD"` / `"ENG"` | 吸收 `v1` 列，如仅禁用量产片放行工程片（导入层完成规范化） | `"PROD"` |
| `effective_from` | 生效时间 | `timestamp[us, UTC]` | `int \| None` | — | 是 | `v2` | `null` 表示立即生效 | 规则开始生效时刻 | `2026-12-14T00:00:00Z` |
| `effective_until` | 失效时间 | `timestamp[us, UTC]` | `int \| None` | — | 是 | `v2` | `null` 表示长期有效 | 规则自动解除时刻（`start-only` 时态语义：检查 `starts_at_ms ∈ [effective_from, effective_until)`） | `2026-12-15T00:00:00Z` |
| `reason` | 禁用原因 | `utf8` | `str` | — | 否 | `v2` | 非空字符串 | 工程说明（如颗粒超标、腔体漂移），供 P5 解释引用 | `"Particle excursion on CH-B"` |
| `mdm_version` | 主数据版本号 | `id` | `str` | — | 否 | `v2` | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |
| `source_row_hash` | 来源行哈希 | `utf8` | `str \| None` | — | 是 | `v1` | 可空 | 导入审计哈希 | `"sha256:..."` |

---

## 2. `inhibit_exceptions` 项目定义（单批次例外放行）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 版本归属 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | 否 | `v1` | `YYYYMMDDHHMMSS_mmm` | 持久化快照主键前缀 | `"20261214004000_000"` |
| `rule_id` | 关联禁用规则 ID | `id` | `str` | PK, FK → `inhibit_rules` | 否 | `v1` | 必须存在于 `inhibit_rules` | 被豁免的禁用规则 | `"INH-20261214-009"` |
| `except_lot_id` | 豁免批次 ID | `id` | `str` | PK | 否 | `v1` | 非空字符串 | 允许绕过该禁用规则的特定工程片/特批批次 | `"LOT-ENG-0012"` |
| `approved_by` | 审批人 | `utf8` | `str \| None` | — | 是 | `v2` | 可空 | 审计留痕 | `"eng_tanaka"` |
| `mdm_version` | 主数据版本号 | `id` | `str` | — | 否 | `v2` | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |
| `source_row_hash` | 来源行哈希 | `utf8` | `str \| None` | — | 是 | `v1` | 可空 | 导入审计哈希 | `"sha256:..."` |

---

## 3. 匹配与校验规则（严格遵守 M01 `eligibility.inhibit`）

1. **键型强制校验（防误杀与防漏检）**：每条规则的 `rule_type` 必须属于已注册键型集合，且该键型声明的必需列不得为 `null`；出现未映射 `rule_type` 或缺失被选中的 `machine_recipe_id` 时返回 **`unknown`**（生产按 `denied` 处理）。
2. **匹配判定（`start-only` 时态语义）**：在 `starts_at_ms` 落入 `[effective_from, effective_until)` 内，若该 `rule_type` 的全部键列（及非空 `unit_id / sub_lot_type`）与候选动作（按其选中的具体 `machine_recipe_id`）匹配 → 命中禁用；若 `(rule_id, lot_id)` 存在于 `inhibit_exceptions` 则对该条规则豁免放行并记录豁免证据，否则返回 `denied(constraint_id="eligibility.inhibit", instance_id=rule_id)`。
