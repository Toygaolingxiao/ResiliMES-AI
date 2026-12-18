# 分表 04 · 工艺路线步骤表（`route_steps.parquet`）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **表名**：`route_steps`（以 `v2` 为主并完整吸收 `catalog.py` v1 `route_steps` 全部列；同时可结合 `step_skip_rules` 判定抽检跳步）
- **类别**：静态主数据（独立 Parquet 存储 + 内存只读缓存，排程器按需查表，不在 `LotStateCut` 里重复展开 200–500 步）
- **刷新频率**：按天或工艺路线版本发布时刷新
- **主键（PK）**：`(snapshot_id, product_id, route_id, step_id)`
- **排序键（Sort By）**：`product_id, route_id, sequence`

---

## 1. 项目定义（Column Specification）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 版本归属 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | 否 | `v1` | `YYYYMMDDHHMMSS_mmm` | 持久化快照主键前缀 | `"20261214004000_000"` |
| `product_id` | 产品编号 | `id` | `str` | PK | 否 | `v1` | 非空字符串 | 产品标识（对应 SMT2020 `PART`） | `"PROD-A28"` |
| `route_id` | 工艺路线编号 | `id` | `str` | PK | 否 | `v1` | 非空字符串 | 路线标识（主路线、返工路线或分支路线） | `"ROUTE-A28-MAIN"` |
| `step_id` | 工序步号 ID | `id` | `str` | PK | 否 | `v1` | 非空字符串 | 路线内唯一工序标识（如 `"100.010"`） | `"L1-LITHO-010"` |
| `process_definition_id` | 工艺定义 ID | `id` | `str` | — | 否 | `v1` | 非空字符串（SMT2020 合成适配器填 `step_id`） | 支撑 M01 `eligibility.inhibit` `inhibit_rules` 的 `process_definition + tool` 禁用键型（吸收 `v1` 非空列） | `"PD-LITHO-L1"` |
| `sequence` | 顺序号 | `int32` | `int` | — | 否 | `v1` | `>= 0`，同路线内严格递增 | 决定工艺先后顺序（对应 M03 `route.order_skip`） | `12` |
| `operation_name` | 工序名称 | `utf8` | `str` | — | 否 | `v2` | 非空字符串 | 工序描述（如 `"L1 Expose"`） | `"L1_EXPOSE"` |
| `layer_id` | 工艺层标识 | `id` | `str \| None` | — | 是 | `v2` | 如 `"L1"`, `"M1"` | 光刻/金属层标识，用于层间追踪与号机记忆 | `"L1"` |
| `tool_group_id` | 目标机群 | `id` | `str` | FK → `tools.tool_group_id` | 否 | `v2` | 非空字符串 | 该工序默认使用的机群 | `"Litho_BE_1"` |
| `logical_recipe_id` | 逻辑 Recipe | `id` | `str` | FK → `tool_recipe_capability` | 否 | `v2` | 非空字符串 | 匹配机台资格与换型矩阵的逻辑程序 ID | `"LRCP-A28-L1"` |
| `machine_recipe_id` | 默认物理 Recipe | `id` | `str \| None` | — | 是 | `v1` | 可空 | 沿用 `v1` 列名；未指定机台级物理 recipe 时的默认值（亦支撑 M01 `eligibility.inhibit` `machine_recipe` 禁用匹配） | `"MRCP-A28-L1"` |
| `required_gas_ids` | 所需工艺气体列表 | `list<id>` | `tuple[str, ...] \| None` | FK → `process_gas_capability` | 是 | `v2` | `null`=未知（判 `unknown`）；`[]`=明确无需气体（判 `allowed`）；非空=强类型气体清单 | 严格区分“缺失未知”与“明确无需气体”，直接与机台气体能力表校验 | `["B"]` |
| `aux_resource_group_id` | 所需辅助资源组 | `id` | `str \| None` | FK → `aux_resources` | 是 | `v1` | 可空 | 如光刻所需的 Reticle 组 ID；无需辅助资源为 `null` | `"RET-GRP-A28-L1"` |
| `dedication_group_id` | 专用机台记忆组 | `id` | `str \| None` | — | 是 | `v2` | 可空 | 同一记忆组下的多道工序要求同批次使用同一台机台（对应 M07 `dedication.linked_steps` 号机记忆） | `"DED-LITHO-L1"` |
| `average_tact_s` | 标准加工时长（秒，`v1` 兼容列） | `float64` | `float \| None` | — | 是 | `v1` | `> 0` 或 `null` | 保留 `v1` 列名；`v2` 运行态统一取 `standard_tact_ms`（若仅填本列则自动按 `round(average_tact_s * 1000)` 换算） | `3600.0` |
| `standard_tact_ms` | 标准加工时长（毫秒） | `int64` | `int \| None` | — | 是 | `v2` | `> 0`（毫秒）或 `null` | `process_time_matrix` 未命中时的标准回退工时，及派生 `latest_start_ms` 的标准工时 | `3600000` |
| `batch_min_lots` | 工序级最小开批数覆盖 | `int32` | `int \| None` | — | 是 | `v2` | `>= 1` 或 `null` | 非空时覆盖 `tools.batch_min_lots`（与 SMT2020 `BATCHMN` 及真实工艺合批规则一致） | `4` |
| `batch_max_lots` | 工序级最大开批数覆盖 | `int32` | `int \| None` | — | 是 | `v2` | `>= batch_min_lots` 或 `null` | 非空时与 `tools.max_batch_lots` 取 `min`（对应 SMT2020 `BATCHMX`） | `6` |
| `sampling_rate` | 抽检比例 / 规则 | `float64` | `float` | — | 否 | `v2` | `(0.0, 1.0]`（默认 `1.0` 全检） | 抽检量测步比例（`1.0` 必做，`< 1.0` 按批次号确定性决定是否 `SKIPPED`） | `0.25` |
| `allow_skip` | 是否允许跳步 | `bool` | `bool` | — | 否 | `v2` | `true / false` | 标记该工序是否允许在排程输出中标为 `SKIPPED` | `true` |
| `mdm_version` | 主数据版本号 | `id` | `str` | — | 否 | `v2` | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |
| `source_row_hash` | 来源行哈希 | `utf8` | `str \| None` | — | 是 | `v1` | 可空 | 导入审计哈希 | `"sha256:..."` |

---

## 2. 表级校验规则与三值可行性

1. **顺序唯一且递增**：同一 `(snapshot_id, product_id, route_id)` 下 `sequence` 不得重复。
2. **合批覆盖合法性**：若 `batch_min_lots` 与 `batch_max_lots` 均非空，须满足 `1 <= batch_min_lots <= batch_max_lots`。
3. **抽检确定性**：`sampling_rate < 1.0` 时，由 `(lot_id, step_id)` 的确定性函数决定是否跳过（与 SMT2020 `measured` 口径一致），保证同一批次在规划层、排程层和仿真层跳步结果完全相同。
4. **`unknown` 触发条件**：若某步既不在 `process_time_matrix` 中有记录，又缺少 `standard_tact_ms` 与 `average_tact_s`，则加工时长未知，可行性判定返回 `unknown`。
