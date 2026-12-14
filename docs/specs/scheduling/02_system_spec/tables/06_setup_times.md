# 分表 06 · 顺序相关换型矩阵（`setup_times.parquet`）

- **表名**：`setup_times`（统一常规换型、光刻专项换型与 SMT2020 `setup.txt`）
- **类别**：高基数静态主数据（独立 Parquet 文件 + 内存只读缓存）
- **刷新频率**：按天或换型标准调整时刷新
- **主键（PK）**：`(snapshot_id, tool_id, from_logical_recipe_id, to_logical_recipe_id, scope)`（持久化表对齐 `catalog.py`）
- **排序键（Sort By）**：`tool_group_id, tool_id, from_logical_recipe_id, to_logical_recipe_id`

---

## 1. 项目定义（Column Specification）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|
| `scope` | 规则作用域 | `id` | `str` | PK | 否 | `"GENERAL" \| "LITHO_OPT" \| "GAS_CHANGE"` | 区分常规换型、光刻专项换型及气体切换规则 | `"GENERAL"` |
| `tool_id` | 机台编号 | `id` | `str \| None` | FK → `tools` | 是 | 非空或 `null` | 机台级精确换型时长；为 `null` 时按机群级生效 | `"LITHO-02"` |
| `tool_group_id` | 机群编号 | `id` | `str` | FK → `tools.tool_group_id` | 否 | 非空字符串 | 机群级换型时长（SMT2020 使用机群级） | `"Litho_BE_1"` |
| `from_logical_recipe_id` | 前序逻辑 Recipe | `id` | `str \| None` | PK | 是 | 非空或 `null`（`null` 表示任意前序 / 未知初始态） | 机台上一炉（来自 `ToolStateCut.unit_history.last_logical_recipe_id` 或前一个计划事件）的 recipe | `"LRCP-A28-L1"` |
| `to_logical_recipe_id` | 目标逻辑 Recipe | `id` | `str` | PK | 否 | 非空字符串 | 即将开工批次的 recipe | `"LRCP-B14-L1"` |
| `setup_ms` | 换型时长 | `int64` | `int` | — | 否 | `>= 0`（毫秒） | 产生独立 `SETUP` 事件块的时间长度 | `600000` |
| `mdm_version` | 主数据版本号 | `id` | `str` | PK | 否 | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |

---

## 2. 查询优先级与表级校验规则

1. **相同 Recipe 零换型**：当 `from_logical_recipe_id == to_logical_recipe_id` 时，换型固定为 `0 ms`（除非表中显式配置了非零同程序重置时间）。
2. **三级查询与三值可行性（严格遵守 `C16`）**：`(tool_id, from, to)` → `(tool_group_id, from, to)` → `(tool_group_id, from=null, to)`（目标 recipe 独立换型，对应 SMT2020 route STIME）。若三级查询全部未命中，**判定为 `unknown`**（生产按 `denied` 处理，绝不静默默认放行；SMT2020 等基准数据集由上游适配器显式补全完整换型边表）。
3. **机台初始未知态**：若机台 `unit_history.last_logical_recipe_id` 为 `null`（如刚开机或换班无记录），按 `from=null` 规则处理；若无 `from=null` 记录则判 `unknown`。
4. **输出体现**：当 `setup_ms > 0` 时，在 `ScheduleOutput.tool_schedules` 中生成独立的 `event_kind = "SETUP"` 时间块 `[starts_at_ms, starts_at_ms + setup_ms)`，持久化导出至 `tool_nonprod_events.parquet`。
