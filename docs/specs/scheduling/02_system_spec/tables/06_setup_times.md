# 分表 06 · 顺序相关换型矩阵（`setup_times.parquet`）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **表名**：`setup_times`（以 `v2` 为主并完整吸收 `catalog.py` v1 全部列与枚举，统一常规换型、光刻专项换型、气体切换与 SMT2020 `setup.txt`）
- **类别**：高基数静态主数据（独立 Parquet 文件 + 内存只读缓存）
- **刷新频率**：按天或换型标准调整时刷新
- **主键（PK）**：`(snapshot_id, tool_id, tool_group_id, from_logical_recipe_id, to_logical_recipe_id, scope)`（**全部主键列严格非空**：按机群通用时 `tool_id` 填 `"*"`，由 `tool_group_id` 保障不同机群唯一不冲突；导入 `v1` 仅有 `tool_id` 的表时按 `tools.tool_group_id` 回填；任意前序/未知初始态时 `from_logical_recipe_id` 填 `"*"`，杜绝可空列进主键）
- **排序键（Sort By）**：`tool_id, from_logical_recipe_id, to_logical_recipe_id`

---

## 1. 项目定义（Column Specification）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 版本归属 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | 否 | `v1` | `YYYYMMDDHHMMSS_mmm` | 持久化快照主键前缀 | `"20261214004000_000"` |
| `tool_id` | 机台编号 | `id` | `str` | PK, FK → `tools`（非 `"*"` 时） | **否** | `v1` | 具体 `tool_id` 或 `"*"`（机群通用） | 机台级精确换型时长；填 `"*"` 时按 `tool_group_id` 生效（注：多机群共用 `"*"` 时由复合键含 `tool_group_id` 或机台展开保障唯一） | `"LITHO-02"` |
| `tool_group_id` | 机群编号 | `id` | `str` | PK (`v2` 机群级), FK → `tools.tool_group_id` | 否 | `v2` | 非空字符串 | 机群级换型时长（SMT2020 使用机群级；当 `tool_id == "*"` 时与本列共同确定唯一行） | `"Litho_BE_1"` |
| `from_logical_recipe_id` | 前序逻辑 Recipe | `id` | `str` | PK | **否** | `v1` | 具体 recipe 或 `"*"`（任意前序 / 未知初始态） | 机台上一炉（来自 `ToolStateCut.unit_history.last_logical_recipe_id` 或前一个计划事件）的 recipe | `"LRCP-A28-L1"` |
| `to_logical_recipe_id` | 目标逻辑 Recipe | `id` | `str` | PK | 否 | `v1` | 非空字符串 | 即将开工批次的 recipe | `"LRCP-B14-L1"` |
| `setup_duration_s` | 换型时长（秒，`v1` 列） | `duration_s` (`int64`) | `int` | — | 否 | `v1` | `>= 0`（整秒） | 保留 `v1` 非空列；`v2` 运行态统一用 `setup_ms`（若仅导入 `v1` 则按 `* 1000` 换算） | `600` |
| `setup_ms` | 换型时长（毫秒） | `int64` | `int` | — | 否 | `v2` | `>= 0`（毫秒） | 产生独立 `SETUP` 事件块的时间长度 | `600000` |
| `scope` | 规则作用域 | `id` | `str` | PK | 否 | `v1` | `"standard" \| "litho" \| "gas_change"`（或站点自定义扩展） | 沿用 `v1` 枚举并扩展 `"gas_change"` | `"standard"` |
| `mdm_version` | 主数据版本号 | `id` | `str` | — | 否 | `v2` | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |
| `source_row_hash` | 来源行哈希 | `utf8` | `str \| None` | — | 是 | `v1` | 可空 | 导入审计哈希 | `"sha256:..."` |

---

## 2. 查询优先级与表级校验规则

1. **相同 Recipe 零换型**：当 `from_logical_recipe_id == to_logical_recipe_id` 时，换型固定为 `0 ms`（除非表中显式配置了非零同程序重置时间）。
2. **三级查询与三值可行性（严格遵守 M05 `tool_state.setup`）**：`(tool_id, from, to)` → `(tool_id="*", tool_group_id, from, to)` → `(tool_id="*", tool_group_id, from="*", to)`（目标 recipe 独立换型，对应 SMT2020 route `STIME`）。若三级查询全部未命中，**判定为 `unknown`**（生产按 `denied` 处理，绝不默认放行；SMT2020 等基准数据集由第 1 册 §5 合成适配器补全完整换型边表）。
3. **机台初始未知态**：若机台 `unit_history.last_logical_recipe_id` 为 `null`（如刚开机或换班无记录），按 `from="*"` 规则查询；若无 `from="*"` 记录则判 `unknown`。
4. **输出体现**：当 `setup_ms > 0` 时，在 `ScheduleOutput.tool_schedules` 中生成独立的 `event_kind = "SETUP"` 时间块 `[starts_at_ms, starts_at_ms + setup_ms)`，持久化导出至 `tool_nonprod_events.parquet`。
