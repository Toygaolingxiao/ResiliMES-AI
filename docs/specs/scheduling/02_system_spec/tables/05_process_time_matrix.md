# 分表 05 · 加工与间隔时间矩阵（`process_time_matrix.parquet`）

- **表名**：`process_time_matrix`
- **类别**：高基数静态主数据（按 `wafer_count` 展开的长表规范化结构，取代按 1..25 片横铺的 50 列宽表）
- **刷新频率**：按天或工艺标准工时更新时刷新
- **主键（PK）**：`(snapshot_id, tool_id, product_id, route_id, step_id, wafer_count, matrix_scope)`（持久化表对齐 `catalog.py`）
- **排序键（Sort By）**：`tool_id, product_id, route_id, step_id, wafer_count`

---

## 1. 项目定义（Column Specification）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|
| `matrix_scope` | 矩阵作用域 | `id` | `str` | PK | 否 | `"PRODUCTION" \| "DUMMY"` | 区分量产批次与调机片（DM）的工时矩阵 | `"PRODUCTION"` |
| `tool_id` | 机台编号 | `id` | `str \| None` | FK → `tools` | 是 | 非空或 `null`（按机群通用时为 `null`） | 机台级精确工时；未命中时回退查 `tool_group_id` | `"LITHO-02"` |
| `tool_group_id` | 机群编号 | `id` | `str` | FK → `tools.tool_group_id` | 否 | 非空字符串 | 机群级默认工时（SMT2020 标准工时挂在机群级） | `"Litho_BE_1"` |
| `product_id` | 产品编号 | `id` | `str` | PK | 否 | 非空字符串 | 产品标识 | `"PROD-A28"` |
| `route_id` | 工艺路线编号 | `id` | `str` | PK | 否 | 非空字符串 | 路线标识 | `"ROUTE-A28-MAIN"` |
| `step_id` | 工序步号 ID | `id` | `str` | PK, FK → `route_steps` | 否 | 非空字符串 | 工序标识 | `"L1-LITHO-010"` |
| `wafer_count` | 晶圆片数 | `int32` | `int` | PK | 否 | `1 <= wafer_count <= 25`（批设备可更大，或 `0` 表示与片数无关） | 按实际片数精确查工时，避免按单价线性推算误差 | `25` |
| `cycle_time_ms` | 纯加工时长 | `int64` | `int` | — | 否 | `> 0`（毫秒） | 批次在机台上的实际加工时长（不含换型与间隔） | `2700000` |
| `interval_time_ms` | 批间固定间隔时长 | `int64` | `int` | — | 否 | `>= 0`（毫秒，默认 `0`） | 连续加工时的固定清腔/传片/温控间隔（对应 C16 的 Interval 部分） | `120000` |
| `mdm_version` | 主数据版本号 | `id` | `str` | PK | 否 | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |

---

## 2. 查询优先级与表级校验规则

1. **三级查询优先级**：先查 `(matrix_scope, tool_id, product_id, route_id, step_id, wafer_count)` → 未命中查机群级 `(tool_id=null, tool_group_id, ...)` → 未命中查 `wafer_count=0`（批固定）→ 最后回退 `route_steps.standard_tact_ms`（若 `processing_unit == "WAFER"` 则乘以 `wafer_count`）。
2. **数值校验**：`cycle_time_ms > 0`、`interval_time_ms >= 0`；负值或 0 加工时长在加载时直接报错。
3. **`unknown` 触发条件**：四级查询全部未命中时，返回 `unknown`（不静默按 0 秒加工放行）。
