# 分表 02 · 机台工艺资格表（`tool_recipe_capability.parquet`）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **表名**：`tool_recipe_capability`（以 `v2` 为主并完整吸收 `catalog.py` v1 列）
- **类别**：高基数准静态主数据（1 对多关系，独立文件不与 `tools.parquet` 混存）
- **刷新频率**：分钟级或 MES 资格变更事件增量刷新（最终执行前 P3 仍做实时 recipe 检查）
- **主键（PK）**：`(snapshot_id, tool_id, unit_id, logical_recipe_id)`（`unit_id` 非空，整机通用填 `"ALL"`，避免多腔机台不同腔体同 recipe 主键冲突；`v1` 导入时自动填充 `unit_id = "ALL"`）
- **排序键（Sort By）**：`logical_recipe_id, tool_id, unit_id`

---

## 1. 项目定义（Column Specification）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 版本归属 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | 否 | `v1` | `YYYYMMDDHHMMSS_mmm` | 持久化快照主键前缀 | `"20261214004000_000"` |
| `tool_id` | 机台编号 | `id` | `str` | PK, FK → `tools` | 否 | `v1` | 非空字符串 | 具备该工艺资格的机台 ID | `"LITHO-02"` |
| `unit_id` | 腔体 / Tube 编号 | `id` | `str` | PK | 否 | `v2` | `"ALL"` 表示整机通用，或填写属于 `tools.unit_ids` 的具体腔体 | 支持多腔机台不同腔体独立管理资格，且作为非空 PK 杜绝主键冲突 | `"CH-A"` |
| `logical_recipe_id` | 逻辑 Recipe 编号 | `id` | `str` | PK | 否 | `v1` | 非空字符串 | 工艺路线步骤引用的逻辑工艺程序 ID | `"LRCP-A28-L1"` |
| `machine_recipe_id` | 机台物理 Recipe 编号 | `id` | `str \| None` | — | 是 | `v2` | 非空字符串或 `null` | 下发到机台 EAP 的物理程序名（不同机台型号可能不同） | `"MRCP-ASML-A28L1"` |
| `is_qualified` | 是否合格启用 | `bool` | `bool` | — | 否 | `v2` | `true / false`（`v1` 导入默认 `true`） | `false` 表示资格已过期或临时撤销，不可排入 | `true` |
| `qualification_expires_at` | 资格到期时间 | `timestamp[us, UTC]` | `int \| None` | — | 是 | `v2` | UTC 时间戳或 `null`（永久） | `start-only` 时态语义：`starts_at_ms >= expires_at_ms` 判 `denied` | `2026-12-31T23:59:59Z` |
| `preference_rank` | 机台偏好序 | `int32` | `int` | — | 否 | `v2` | `>= 0`（默认 `0`，越小越优先） | 工艺推荐优先级（仅作软偏好，不覆盖硬约束） | `0` |
| `mdm_version` | 主数据版本号 | `id` | `str` | — | 否 | `v2` | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |
| `source_row_hash` | 来源行哈希 | `utf8` | `str \| None` | — | 是 | `v1` | 可空 | 导入审计哈希 | `"sha256:..."` |

---

## 2. 表级校验规则与三值可行性

1. **外键完整性**：`tool_id` 必须存在于 `tools.parquet`；若 `unit_id != "ALL"`，必须属于该机台的 `tools.unit_ids`。
2. **查询优先级与三值可行性（对应 M01 `eligibility.qualification`）**：
   - 先查具体 `(tool_id, unit_id, logical_recipe_id)`，未命中再查整机通用 `(tool_id, "ALL", logical_recipe_id)`；
   - 存在记录且 `is_qualified == true` 且未过期（`qualification_expires_at is None` 或 `starts_at_ms < qualification_expires_at`）→ 资格维度 `allowed`（仍须叠加 `inhibit_rules` 与 `process_gas_capability`）；
   - 存在记录但 `is_qualified == false` 或已过期，或该 `logical_recipe_id` 在全厂有资格记录但不含该 `(tool_id, unit_id)` → `denied`；
   - 该 `logical_recipe_id` 在整张资格表中完全无任何记录 → 判 `unknown`（生产按 `denied` 处理并记 `unknown_feasibility_count`）。
3. **SMT2020 适配说明**：SMT2020 按机群同构资格展开，适配器按 `tool_group_id` 自动展开为 `(tool_id, "ALL", logical_recipe_id)` 映射。
