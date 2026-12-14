# 分表 04 · 工艺路线步骤表（`route_steps.parquet`）

- **表名**：`route_steps`（融合 `catalog.py` 的 `route_steps` 与 `step_skip_rules` 抽检规则）
- **类别**：静态主数据（独立 Parquet 存储 + 内存只读缓存，排程器按需查表，不在 `LotStateCut` 里重复展开 200–500 步）
- **刷新频率**：按天或工艺路线版本发布时刷新
- **主键（PK）**：`(snapshot_id, product_id, route_id, step_id)`（持久化表对齐 `catalog.py`；运行态缓存按 `mdm_version` 索引）
- **排序键（Sort By）**：`product_id, route_id, sequence`

---

## 1. 项目定义（Column Specification）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|
| `product_id` | 产品编号 | `id` | `str` | PK | 否 | 非空字符串 | 产品标识（对应 SMT2020 `PART`） | `"PROD-A28"` |
| `route_id` | 工艺路线编号 | `id` | `str` | PK | 否 | 非空字符串 | 路线标识（主路线、返工路线或分支路线） | `"ROUTE-A28-MAIN"` |
| `step_id` | 工序步号 ID | `id` | `str` | PK | 否 | 非空字符串 | 路线内唯一工序标识（如 `"100.010"`） | `"L1-LITHO-010"` |
| `sequence` | 顺序号 | `int32` | `int` | — | 否 | `>= 0`，同路线内严格递增 | 决定工艺先后顺序（对应 C26） | `12` |
| `operation_name` | 工序名称 | `utf8` | `str` | — | 否 | 非空字符串 | 工序描述（如 `"L1 Expose"`） | `"L1_EXPOSE"` |
| `layer_id` | 工艺层标识 | `id` | `str \| None` | — | 是 | 如 `"L1"`, `"M1"` | 光刻/金属层标识，用于层间追踪与号机记忆 | `"L1"` |
| `tool_group_id` | 目标机群 | `id` | `str` | FK → `tools.tool_group_id` | 否 | 非空字符串 | 该工序默认使用的机群 | `"Litho_BE_1"` |
| `logical_recipe_id` | 逻辑 Recipe | `id` | `str` | FK → `tool_recipe_capability` | 否 | 非空字符串 | 匹配机台资格与换型矩阵的逻辑程序 ID | `"LRCP-A28-L1"` |
| `default_machine_recipe_id` | 默认物理 Recipe | `id` | `str \| None` | — | 是 | 可空 | 未指定机台级物理 recipe 时的默认值 | `"MRCP-A28-L1"` |
| `required_gas_ids` | 所需工艺气体列表 | `list<id>` | `tuple[str, ...] \| None` | FK → `process_gas_capability` | 是 | `null`=未知（判 `unknown`）；`[]`=明确无需气体（判 `allowed`）；非空=强类型气体清单 | 严格区分“缺失未知”与“明确无需气体”，直接与机台气体能力表校验 | `["B"]` |
| `aux_resource_group_id` | 所需辅助资源组 | `id` | `str \| None` | FK → `aux_resources` | 是 | 可空 | 如光刻所需的 Reticle 组 ID；无需辅助资源为 `null` | `"RET-GRP-A28-L1"` |
| `dedication_group_id` | 专用机台记忆组 | `id` | `str \| None` | — | 是 | 可空 | 同一记忆组下的多道工序要求同批次使用同一台机台（对应 C04 号机记忆） | `"DED-LITHO-L1"` |
| `standard_tact_ms` | 标准加工时长 | `int64` | `int \| None` | — | 是 | `> 0`（毫秒）或 `null` | `process_time_matrix` 未命中特定机台/片数时的标准回退工时 | `3600000` |
| `sampling_rate` | 抽检比例 / 规则 | `float64` | `float` | — | 否 | `(0.0, 1.0]`（默认 `1.0` 全检） | 抽检量测步比例（`1.0` 必做，`< 1.0` 按批次号确定性决定是否 `SKIPPED`） | `0.25` |
| `allow_skip` | 是否允许跳步 | `bool` | `bool` | — | 否 | `true / false` | 标记该工序是否允许在排程输出中标为 `SKIPPED` | `true` |
| `mdm_version` | 主数据版本号 | `id` | `str` | PK | 否 | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |

---

## 2. 表级校验规则与三值可行性

1. **顺序唯一且递增**：同一 `(mdm_version, product_id, route_id)` 下 `sequence` 不得重复。
2. **抽检确定性**：`sampling_rate < 1.0` 时，由 `(lot_id, step_id)` 的确定性函数决定是否跳过（与 SMT2020 `measured` 口径一致），保证同一批次在规划层、排程层和仿真层跳步结果完全相同。
3. **`unknown` 触发条件**：若某步既不在 `process_time_matrix` 中有记录，又缺少 `standard_tact_ms`（为 `null`），则加工时长未知，可行性判定返回 `unknown`。
