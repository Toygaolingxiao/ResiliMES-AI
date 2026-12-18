# 分表 09 · 机台保养与计划停机日历（`maintenance_windows.parquet`）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **表名**：`maintenance_windows`（以 `v2` 为主并完整吸收 `catalog.py` v1 全部列，对应计划保养日历与 SMT2020 `pmcal.txt`）
- **类别**：准静态计划数据（独立 Parquet 文件，小时级或 CMMS 保养计划变更时刷新）
- **刷新频率**：小时级或维修计划调整事件刷新
- **主键（PK）**：`(snapshot_id, instance_id)`（每条保养周期带独立 `instance_id`，遵循旧册（legacy）规则 5；同机台/腔体 `(snapshot_id, tool_id, unit_id, starts_at, ends_at)` 不得重复）
- **排序键（Sort By）**：`tool_id, starts_at`

---

## 1. 项目定义（Column Specification）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 版本归属 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | 否 | `v1` | `YYYYMMDDHHMMSS_mmm` | 持久化快照主键前缀 | `"20261214004000_000"` |
| `instance_id` | 保养周期实例 ID | `id` | `str` | PK | 否 | `v2` | 唯一字符串 | 重复周期 PM 的独立实例标识（遵循 PR #208 规则 5） | `"PM-LITHO02-20261214-01"` |
| `tool_id` | 机台编号 | `id` | `str` | FK → `tools` | 否 | `v1` | 非空字符串 | 受保养影响的机台 ID | `"LITHO-02"` |
| `unit_id` | 腔体 / Tube 编号 | `id` | `str \| None` | — | 是 | `v2` | `null` 表示整机保养 | 多腔体机台仅单腔保养时填写（其余腔体仍可运行） | `null` |
| `kind` | 停机类型 | `id` | `str` | — | 否 | `v2` | `"pm" \| "eng" \| "nst" \| "planned_down"` | 对应输出甘特的 `event_kind`（`pm/planned_down → PM`，`eng/nst → BLOCKED`） | `"pm"` |
| `semantics_flag` | 维护窗校验语义 | `id` | `str` | — | 否 | `v2` | `"no_overlap_window" \| "no_start_in_window"`（默认 `"no_overlap_window"`） | 按机制文档 M02 `window.planned_pm` 明确区分“禁止重叠”与“仅禁止窗内开工” | `"no_overlap_window"` |
| `starts_at` | 计划开始时间 | `timestamp[us, UTC]` | `int` (`starts_at_ms`) | — | 否 | `v1` | UTC 时间戳 | 保养窗口左闭端点 | `2026-12-14T08:00:00Z` |
| `ends_at` | 计划结束时间 | `timestamp[us, UTC]` | `int` (`ends_at_ms`) | — | 否 | `v1` | 严格 `> starts_at` | 保养窗口右开端点（半开区间 `[starts_at, ends_at)`） | `2026-12-14T10:00:00Z` |
| `is_active` | 是否生效 | `bool` | `bool` | — | 否 | `v1` | `true / false` | 标记该保养窗口当前是否启用；仅 `true` 参与排程阻塞与甘特生成 | `true` |
| `is_movable` | 是否允许排程挪动 | `bool` | `bool` | — | 否 | `v2` | `true / false`（v1 默认 `false`） | v1 固定日历不挪动 PM；预留给 v2 PM-排程联合优化 | `false` |
| `pm_description` | 保养内容说明 | `utf8` | `str \| None` | — | 是 | `v2` | 可空 | 展示在甘特悬停提示与 P5 解释中 | `"Weekly laser calibration"` |
| `mdm_version` | 主数据版本号 | `id` | `str` | — | 否 | `v2` | 非空字符串 | 版本溯源 | `"mdm-20261214-01"` |
| `source_row_hash` | 来源行哈希 | `utf8` | `str \| None` | — | 是 | `v1` | 可空 | 导入审计哈希 | `"sha256:..."` |

---

## 2. 表级校验规则（对应 M02 `window.planned_pm`）

1. **区间合法**：`starts_at < ends_at`；缺失起止时间或 `semantics_flag` 且 `is_active == true` 时在加载期报错或判 `unknown`，不得静默忽略。
2. **输出体现**：落在排程视界 `[as_of_ms, as_of_ms + horizon_ms)` 内的生效保养窗口，必须以独立事件块（`event_kind = "PM"` 或 `"BLOCKED"`）写入 `ScheduleOutput.tool_schedules`，持久化导出至 `tool_nonprod_events.parquet`。
3. **等号边界**：`no_overlap_window` 下，生产作业或换型在 `pm.starts_at_ms` 恰好结束、或在 `pm.ends_at_ms` 恰好开始，均视为**不重叠（通过）**；`no_start_in_window` 下，在 `pm.ends_at_ms` 恰好开始通过。
