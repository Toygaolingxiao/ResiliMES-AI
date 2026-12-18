# 分表 03 · 机台工艺气体能力表（`process_gas_capability.parquet`）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **表名**：`process_gas_capability`（以 `v2` 为主并完整吸收 `catalog.py` v1 列）
- **类别**：准静态主数据（独立分表，仅记录有工艺气体约束的机台，如离子注入 Implanter、刻蚀 Etch、CVD）
- **刷新频率**：机台换气瓶、改气体配置时刷新
- **主键（PK）**：`(snapshot_id, tool_id, unit_id, gas_type_id)`（`unit_id` 非空，整机通用填 `"ALL"`，避免双源/多腔机台同气体主键冲突；`v1` 导入时自动填充 `unit_id = "ALL"`）
- **排序键（Sort By）**：`tool_id, unit_id, gas_type_id`
- **设计约束**：禁止在排程期用正则从 recipe 字符串里猜解气体名称；气体需求由 `route_steps.required_gas_ids` 强类型声明，与本表做集合包含检查。

---

## 1. 项目定义（Column Specification）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 版本归属 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | 否 | `v1` | `YYYYMMDDHHMMSS_mmm` | 持久化快照主键前缀 | `"20261214004000_000"` |
| `tool_id` | 机台编号 | `id` | `str` | PK, FK → `tools` | 否 | `v1` | 非空字符串 | 配置有工艺气体约束的机台 ID | `"IMP-04"` |
| `unit_id` | 腔体 / 离子源编号 | `id` | `str` | PK | 否 | `v2` | `"ALL"` 表示整机通用，或填写属于 `tools.unit_ids` 的具体腔体/离子源 | 多腔体/双源机台指定到具体腔体，作为非空 PK 杜绝主键冲突 | `"SRC-1"` |
| `gas_type_id` | 可用气体类型 ID | `id` | `str` | PK | 否 | `v1` | 规范气体代码（如 `"B"`, `"P"`, `"As"`, `"BF3"`） | 机台当前已接通且可用的气体种别 | `"B"` |
| `is_active` | 是否在供气可用 | `bool` | `bool` | — | 否 | `v2` | `true / false`（`v1` 导入默认 `true`） | 气瓶耗尽或阀门锁定时置 `false` | `true` |
| `gas_change_setup_ms` | 同机切气准备时长 | `int64` | `int` | — | 否 | `v2` | `>= 0`（毫秒，默认 `0`） | 若机台 `ToolStateCut.unit_history.last_gas_id != required_gas_id` 时的额外换气/吹扫时间 | `900000` |
| `mdm_version` | 主数据版本号 | `id` | `str` | — | 否 | `v2` | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |
| `source_row_hash` | 来源行哈希 | `utf8` | `str \| None` | — | 是 | `v1` | 可空 | 导入审计哈希 | `"sha256:..."` |

---

## 2. 表级校验规则与三值可行性

1. **匹配判定（对应 M05 `tool_state.consumable`）**：
   - 若某工序 `route_steps.required_gas_ids is None`（字段缺失/未知）：**返回 `unknown`**（生产按 `denied` 处理，绝不静默放行）。
   - 若 `route_steps.required_gas_ids == []`（显式声明本工序无需工艺气体）：返回 `allowed`。
   - 若 `required_gas_ids` 非空：汇总该机台对应 `unit_id` 与 `"ALL"` 在本表中所有 `is_active == true` 的 `gas_type_id` 集合，必须**完全包含** `required_gas_ids`，满足则 `allowed`，不满足则 `denied`。
   - 若 `required_gas_ids` 非空但该机台在本表中无任何配置记录（无法确定其供气能力）：返回 `unknown`（生产按 `denied` 处理）。
2. **与 `SBY` 历史状态联动**：当机台空闲且 `last_gas_id` 与新批次所需主气体不同时，换型耗时取 `max(setup_ms, gas_change_setup_ms)`（或按工厂配置叠加，在详细设计中按参数化开关锁定）。
