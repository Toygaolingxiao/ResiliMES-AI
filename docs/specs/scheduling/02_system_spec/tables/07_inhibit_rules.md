# 分表 07 · 禁用规则与例外放行表（`inhibit_rules.parquet` & `inhibit_exceptions.parquet`）

- **表名**：`inhibit_rules` + `inhibit_exceptions`（将按维度分散的多张禁用查找表规范化合并为 2 张表）
- **类别**：准静态主数据（独立 Parquet 文件 + 内存只读缓存）
- **刷新频率**：分钟级或工程变更事件增量刷新（最终执行前 P3 仍做实时检查）
- **主键（PK）**：
  - `inhibit_rules`：`(snapshot_id, rule_id)`
  - `inhibit_exceptions`：`(snapshot_id, rule_id, except_lot_id)`

---

## 1. `inhibit_rules` 项目定义

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|
| `rule_id` | 禁用规则编号 | `id` | `str` | PK | 否 | 唯一字符串 | 禁用规则 ID，供例外表关联与冲突/拒绝证据引用 | `"INH-20261214-009"` |
| `tool_id` | 受限机台 | `id` | `str \| None` | FK → `tools` | 是 | `null` 表示通配（需至少填 1 个受限维度） | 指定禁用机台 | `"ETCH-07"` |
| `unit_id` | 受限腔体 / Tube | `id` | `str \| None` | — | 是 | `null` 表示整机禁用 | 仅禁用多腔机台的某一腔体 | `"CH-B"` |
| `product_id` | 受限产品 | `id` | `str \| None` | — | 是 | `null` 表示通配所有产品 | 禁用特定产品在该机台加工 | `"PROD-A28"` |
| `route_id` | 受限路线 | `id` | `str \| None` | — | 是 | `null` 表示通配 | 禁用特定工艺路线 | `null` |
| `step_id` | 受限工序 | `id` | `str \| None` | — | 是 | `null` 表示通配 | 禁用特定工序 | `"L2-ETCH-020"` |
| `logical_recipe_id` | 受限逻辑 Recipe | `id` | `str \| None` | — | 是 | `null` 表示通配 | 禁用特定逻辑程序 | `"LRCP-ETCH-02"` |
| `effective_from` | 生效时间 | `timestamp[us, UTC]` | `int \| None` | — | 是 | `null` 表示立即生效 | 规则开始生效时刻 | `2026-12-14T00:00:00Z` |
| `effective_until` | 失效时间 | `timestamp[us, UTC]` | `int \| None` | — | 是 | `null` 表示长期有效 | 规则自动解除时刻（半开区间 `[from, until)`） | `2026-12-15T00:00:00Z` |
| `reason` | 禁用原因 | `utf8` | `str` | — | 否 | 非空字符串 | 工程说明（如颗粒超标、腔体漂移），供 P5 解释引用 | `"Particle excursion on CH-B"` |
| `mdm_version` | 主数据版本号 | `id` | `str` | PK | 否 | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |

---

## 2. `inhibit_exceptions` 项目定义（单批次例外放行）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|
| `rule_id` | 关联禁用规则 ID | `id` | `str` | PK, FK → `inhibit_rules` | 否 | 必须存在于 `inhibit_rules` | 被豁免的禁用规则 | `"INH-20261214-009"` |
| `except_lot_id` | 豁免批次 ID | `id` | `str` | PK | 否 | 非空字符串 | 允许绕过该禁用规则的特定工程片/特批批次 | `"LOT-ENG-0012"` |
| `approved_by` | 审批人 | `utf8` | `str \| None` | — | 是 | 可空 | 审计留痕 | `"eng_tanaka"` |
| `mdm_version` | 主数据版本号 | `id` | `str` | PK | 否 | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |

---

## 3. 匹配与校验规则（对应 C15）

1. **非空防误杀**：一条 `inhibit_rules` 记录的 `(tool_id, product_id, route_id, step_id, logical_recipe_id)` 不可全部为 `null`（否则禁用全厂），加载时直接报错拦截。
2. **匹配判定**：所有非空字段均与候选动作匹配、且 `starts_at_ms` 落在 `[effective_from, effective_until)` 内 → 命中禁用；若 `(rule_id, lot_id)` 存在于 `inhibit_exceptions` 则豁免放行并记录豁免证据，否则返回 `denied(constraint_id="C15", instance_id=rule_id)`。
