# 分表 01 · 机台基础主数据（`tools.parquet`）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **表名**：`tools`（`schema/v2` 主表，完整吸收 `catalog.py` v1 `tools` 与 `tool_groups` 全部列；`v1` 导入适配器按 `(snapshot_id, tool_id)` 自动连接 `tools + tool_groups`；端口主数据见独立分表 [17_tool_ports.md](./17_tool_ports.md)）
- **类别**：静态 / 准静态主数据（独立 Parquet 文件 + 内存只读缓存）
- **刷新频率**：机台增减、改造或配置变更时刷新（不随 5 分钟排程断面重复拷贝）
- **主键（PK）**：`(snapshot_id, tool_id)`（持久化表主键；内存只读缓存按 `(mdm_version, tool_id)` 索引）
- **排序键（Sort By）**：`tool_group_id, tool_id`

---

## 1. 项目定义（Column Specification）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 版本归属 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `dictionary<int32, utf8>` (`id`) | `str` | PK | 否 | `v1` | `YYYYMMDDHHMMSS_mmm` | 持久化快照主键前缀 | `"20261214004000_000"` |
| `tool_id` | 机台编号 | `id` | `str` | PK | 否 | `v1` | 非空唯一字符串 | 全厂唯一机台标识，供排程、派工、甘特与 MES 使用 | `"LITHO-02"` |
| `tool_name` | 机台名称 | `utf8` | `str` | — | 否 | `v2` | 非空字符串 | 现场展示名称（不参与算法匹配） | `"ASML Scanner #2"` |
| `process_area_id` | 所属工程 / 工序段 | `id` | `str \| None` | — | 是 | `v1 (tool_groups)` | 如 `LITHO / ETCH / CVD / DIFF / CMP / WET / MET` | 机台所属工艺工程，用于区域负荷统计与瓶颈识别 | `"LITHO"` |
| `tool_group_id` | 所属机群 | `id` | `str` | — | 否 | `v1 (tool_groups)` | 非空字符串 | 工艺能力同构的平行机台组（对应 SMT2020 `STNFAM`） | `"Litho_BE_1"` |
| `building_id` | 所属厂房 / 栋号 | `id` | `str` | — | 否 | `v2` | 非空字符串（单厂填 `"FAB1"`） | 跨栋搬送路径的一级位置键（须与 `locations[location_id]` 一致） | `"FAB1"` |
| `floor_id` | 所属楼层 | `id` | `str \| None` | — | 是 | `v1` | 如 `"F1" / "F2"` | 楼层标识，供跨楼层升降机搬送估算 | `"F2"` |
| `area_id` | 所属 Bay / 区域 | `id` | `str` | — | 否 | `v1 (tool_groups)` | 非空字符串 | 同栋内分区（对应 SMT2020 `STNGRP`），须与 `locations` 一致 | `"BAY-LITHO-A"` |
| `location_id` | 物理位置编码 | `id` | `str` | FK → `locations` | 否 | `v1 (tool_groups)` | 非空字符串 | 精确位置 ID，作为搬送路径 `source/destination_location_id` 键 | `"LOC-F1-B03"` |
| `unit_ids` | 腔体 / Tube 列表 | `list<id>` | `tuple[str, ...]` | — | 否 | `v2` | 至少 1 项（单腔机填 `["MAIN"]`） | 机台内部物理腔体、炉管（Tube）或子处理单元标识，与 `ToolStateCut.unit_history` 对应 | `["CH-A", "CH-B"]` |
| `load_port_count` | 外部装卸口数 | `int32` | `int` | — | 否 | `v2` | `>= 1` | 机台物理外部 FOUP 装载口数量（对应 `tool_ports`） | `3` |
| `internal_carrier_buffer_capacity` | 机台内部载具缓存槽位数 | `int32` | `int` | — | 否 | `v2` | `>= 0`（非批单机填 `0`，炉管填内缓存槽位数如 `12–25`） | 炉管内部 cassette stocker / 机台内置 FOUP 暂存槽位数；P2 冻结区 FOUP 容量上限为 `可用进料口数 + internal_carrier_buffer_capacity` | `24` |
| `port_aggregation_rule` | 多端口排除聚合规则 | `id` | `str` | — | 否 | `v2` | `"any_port" \| "all_port" \| "highest_priority_port"`（默认 `"any_port"`） | M01 `eligibility.tool_mode` 机台多端口聚合口径，结合 `tool_ports` 判定整机是否排除 | `"any_port"` |
| `max_parallel_count` | 最大并行加工数 | `int32` | `int` | — | 否 | `v1` | `>= 1`（`<= len(unit_ids)`） | 同一时刻整机最多同时加工的 Load 数（单腔为 1，多腔可 `> 1`，对应 M04 `capacity.parallel_batch`） | `2` |
| `is_batch_tool` | 是否批处理设备 | `bool` | `bool` | — | 否 | `v2` | `true / false` | 标记炉管/湿法槽等合批设备 | `false` |
| `batch_min_lots` | 默认最小开批数 | `int32` | `int` | — | 否 | `v2` | `>= 1`（非批设备为 `1`） | 机台级默认最小开批 Lot 数；若 `route_steps.batch_min_lots` 非空则优先按工序覆盖 | `1` |
| `max_batch_lots` | 单批最大 Lot 数 | `int32` | `int` | — | 否 | `v1` | `>= batch_min_lots` | 机台物理单批 Lot 数上限（对应 M04 `batch.lot_limit` / `batch.wafer_limit`） | `6` |
| `max_batch_wafers` | 单批最大晶圆片数 | `int32` | `int` | — | 否 | `v1` | `>= 1` | 单次合批允许的晶圆总片数上限（对应 M04 `batch.lot_limit` / `batch.wafer_limit`） | `150` |
| `batch_max_wait_ms` | 组批最大等待时长 | `int64` | `int \| None` | — | 是 | `v2` | `>= 0`（毫秒）；非批设备为 `null` | 普通批达到该等待时间后允许不满批开炉（默认 `1_800_000` = 30 min） | `1800000` |
| `hot_batch_wait_ms` | 热片组批最大等待时长 | `int64` | `int \| None` | — | 是 | `v2` | `>= 0`（毫秒）；非批设备为 `null` | 批内含 VIP/Hot lot 时的缩短等待上限（默认 `600_000` = 10 min） | `600000` |
| `processing_unit` | 加工计时单位 | `id` | `str` | — | 否 | `v1` | `"WAFER" \| "LOT" \| "BATCH"` | 决定加工时间按片累加、按 Lot 计还是整批固定（对应 SMT2020 `PTPER`） | `"LOT"` |
| `aux_inventory_capacity` | 辅助资源挂载容量 | `int32` | `int` | — | 否 | `v1` | `>= 0` | 机台同时可挂载的光罩等辅助资源上限（非光刻为 0，对应 M10 `aux.*`） | `1` |
| `is_bottleneck_candidate` | 是否瓶颈候选机群 | `bool` | `bool` | — | 否 | `v2` | `true / false` | 标记是否纳入瓶颈 CP-SAT 候选范围（也可按实时负荷比动态选择） | `true` |
| `mdm_version` | 主数据版本号 | `id` | `str` | — | 否 | `v2` | 非空字符串 | 主数据版本溯源（非持久化 PK，仅作版本索引） | `"mdm-20261214-01"` |
| `updated_at` | 最后更新时间 | `timestamp[us, UTC]` | `int` (ms) | — | 否 | `v2` | UTC 时间戳 | 该机台主数据最后生效时刻 | `2026-12-14T00:00:00Z` |
| `source_row_hash` | 来源行哈希 | `utf8` | `str \| None` | — | 是 | `v1` | 可空 | 导入审计哈希 | `"sha256:..."` |

---

## 2. 表级校验规则与三值可行性

1. **主键唯一**：同一 `snapshot_id`（或 `mdm_version`）下 `tool_id` 不得重复；违者报 `ERR_CUT_DUPLICATE_PK`。
2. **位置树一致性**：`location_id` 必须存在于 `locations.parquet`，且冗余列 `building_id / floor_id / area_id` 必须与 `locations[location_id]` 完全一致；矛盾则报 `ERR_CUT_LOCATION_CYCLE` / 加载失败。
3. **容量合法**：必须满足 `1 <= batch_min_lots <= max_batch_lots`、`max_batch_wafers >= 1`、`1 <= max_parallel_count <= len(unit_ids)`、`load_port_count >= 1`、`internal_carrier_buffer_capacity >= 0`。
4. **`unknown` 触发条件**：若 `is_batch_tool == true` 但 `max_batch_lots` 或 `max_batch_wafers` 缺失，或 `port_aggregation_rule` 缺失，涉及该机台的候选判定一律返回 `unknown`（生产按 `denied` 处理）。
