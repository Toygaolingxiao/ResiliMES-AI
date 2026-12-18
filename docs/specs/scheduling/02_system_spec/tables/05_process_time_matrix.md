# 分表 05 · 加工与间隔时间矩阵（`process_time_matrix.parquet`）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **表名**：`process_time_matrix`（以 `v2` 为主并完整吸收 `catalog.py` v1 全部列与枚举）
- **类别**：高基数静态主数据（按 `wafer_count` 展开的长表规范化结构，取代按 1..25 片横铺的 50 列宽表）
- **刷新频率**：按天或工艺标准工时更新时刷新
- **主键（PK）**：`(snapshot_id, tool_id, product_id, route_id, step_id, wafer_count, matrix_scope)`（**全部主键列严格非空**：按机群通用配置时 `tool_id` 填通配符 `"*"` 并由 `tool_group_id` 指定目标机群，杜绝可空列进主键）
- **排序键（Sort By）**：`tool_id, logical_recipe_id, wafer_count`

---

## 1. 项目定义（Column Specification）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 版本归属 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | 否 | `v1` | `YYYYMMDDHHMMSS_mmm` | 持久化快照主键前缀 | `"20261214004000_000"` |
| `tool_id` | 机台编号 | `id` | `str` | PK, FK → `tools`（非 `"*"` 时） | **否** | `v1` | 具体 `tool_id` 或 `"*"`（机群通用） | 机台级精确工时；填 `"*"` 时按 `tool_group_id` 生效，杜绝 PK 含空值 | `"LITHO-02"` |
| `tool_group_id` | 机群编号 | `id` | `str` | FK → `tools.tool_group_id` | 否 | `v2` | 非空字符串 | 机群级默认工时（SMT2020 标准工时挂在机群级） | `"Litho_BE_1"` |
| `product_id` | 产品编号 | `id` | `str` | PK | 否 | `v1` | 非空字符串 | 产品标识 | `"PROD-A28"` |
| `route_id` | 工艺路线编号 | `id` | `str` | PK | 否 | `v1` | 非空字符串 | 路线标识 | `"ROUTE-A28-MAIN"` |
| `step_id` | 工序步号 ID | `id` | `str` | PK, FK → `route_steps` | 否 | `v1` | 非空字符串 | 工序标识 | `"L1-LITHO-010"` |
| `logical_recipe_id` | 逻辑 Recipe 编号 | `id` | `str` | FK → `tool_recipe_capability` | **否** | `v1` | 非空字符串 | 吸收 `v1` 非空列，供按 `(tool_id, logical_recipe_id, wafer_count)` 排序检索 | `"LRCP-A28-L1"` |
| `wafer_count` | 晶圆片数 | `int32` | `int` | PK | 否 | `v1` | `1 <= wafer_count <= 25`（批设备可更大，或 `0` 表示与片数无关） | 按实际片数精确查工时，避免按单价线性推算误差 | `25` |
| `cycle_duration_s` | 纯加工时长（秒，`v1` 列） | `duration_s` (`int64`) | `int \| None` | — | 是 | `v1` | `> 0`（整秒）或 `null` | 保留 `v1` 列；若未填 `cycle_time_ms` 则按 `* 1000` 换算 | `2700` |
| `interval_duration_s` | 批间间隔时长（秒，`v1` 列） | `duration_s` (`int64`) | `int \| None` | — | 是 | `v1` | `>= 0`（整秒）或 `null` | 保留 `v1` 列；若未填 `interval_time_ms` 则按 `* 1000` 换算 | `120` |
| `cycle_time_ms` | 纯加工时长（毫秒） | `int64` | `int` | — | 否 | `v2` | `> 0`（毫秒） | 批次在机台上的实际加工时长（不含换型与间隔） | `2700000` |
| `interval_time_ms` | 批间固定间隔时长（毫秒） | `int64` | `int` | — | 否 | `v2` | `>= 0`（毫秒，默认 `0`） | 连续加工时的固定清腔/传片/温控间隔（对应 M05 `tool_state.setup` 的 Interval 部分） | `120000` |
| `matrix_scope` | 矩阵作用域 | `id` | `str` | PK | 否 | `v1` | `"standard" \| "dummy"`（或站点自定义扩展） | 沿用 `v1` 枚举，区分量产与调机片（DM）工时矩阵 | `"standard"` |
| `mdm_version` | 主数据版本号 | `id` | `str` | — | 否 | `v2` | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |
| `source_row_hash` | 来源行哈希 | `utf8` | `str \| None` | — | 是 | `v1` | 可空 | 导入审计哈希 | `"sha256:..."` |

---

## 2. 查询优先级与表级校验规则

1. **四级查询优先级**：先查 `(matrix_scope, tool_id, product_id, route_id, step_id, wafer_count)` → 未命中查机群级 `(tool_id="*", tool_group_id, ...)` → 未命中查 `wafer_count=0`（批固定）→ 最后回退 `route_steps.standard_tact_ms`（若 `processing_unit == "WAFER"` 则乘以 `wafer_count`；并记录回退来源，满足 数据层时长函数（不进约束表） 要求）。
2. **数值校验**：`cycle_time_ms > 0`、`interval_time_ms >= 0`；负值或 0 加工时长在加载时直接报错；若 `tool_id == "*"`，则 `tool_group_id` 必须存在于 `tools.tool_group_id`。
3. **`unknown` 触发条件**：四级查询全部未命中时，返回 `unknown`（不静默按 0 毫秒加工放行）。
