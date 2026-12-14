# 分表 01 · 机台基础主数据（`tools.parquet`）

- **表名**：`tools`（合并 `catalog.py` 的 `tools`、`tool_groups`、`tool_ports` 基础属性，按 1 行/机台组织）
- **类别**：静态 / 准静态主数据（独立 Parquet 文件 + 内存只读缓存）
- **刷新频率**：机台增减、改造或端口配置变更时刷新（不随 5 分钟排程断面重复拷贝）
- **主键（PK）**：`(snapshot_id, tool_id)`（持久化表对齐 `catalog.py`；运行态缓存按 `mdm_version` 索引）
- **排序键（Sort By）**：`tool_group_id, tool_id`

---

## 1. 项目定义（Column Specification）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|
| `tool_id` | 机台编号 | `dictionary<int32, utf8>` (`id`) | `str` | PK | 否 | 非空唯一字符串 | 全厂唯一机台标识，供排程、派工、甘特与 MES 对接使用 | `"LITHO-02"` |
| `tool_name` | 机台名称 | `utf8` | `str` | — | 否 | 非空字符串 | 现场展示名称（不参与算法匹配） | `"ASML Scanner #2"` |
| `process_area_id` | 所属工程 / 工序段 | `id` | `str` | — | 否 | 如 `LITHO / ETCH / CVD / DIFF / CMP / WET / MET` | 机台所属工艺工程，用于区域负荷统计与瓶颈识别 | `"LITHO"` |
| `tool_group_id` | 所属机群 | `id` | `str` | — | 否 | 非空字符串 | 工艺能力同构的平行机台组（对应 SMT2020 `STNFAM`） | `"Litho_BE_1"` |
| `building_id` | 所属厂房 / 栋号 | `id` | `str` | — | 否 | 非空字符串（单厂填 `"FAB1"`） | 跨栋搬送路径与跨楼层时间计算的一级位置键 | `"FAB1"` |
| `floor_id` | 所属楼层 | `id` | `str \| None` | — | 是 | 如 `"F1" / "F2"` | 楼层标识，供跨楼层升降机搬送估算 | `"F2"` |
| `area_id` | 所属 Bay / 区域 | `id` | `str` | — | 否 | 非空字符串 | 同栋内分区（对应 SMT2020 `STNGRP`），决定同区/跨区默认搬送时间 | `"BAY-LITHO-A"` |
| `location_id` | 物理位置编码 | `id` | `str` | FK → `transfer_routes` | 否 | 非空字符串 | 精确到 Stocker/Bay 的位置 ID，作为搬送路径 `source/dest_location_id` 键 | `"LOC-F1-B03"` |
| `unit_ids` | 腔体 / Tube 列表 | `list<id>` | `tuple[str, ...]` | — | 否 | 至少 1 项（单腔机填 `["MAIN"]`） | 机台内部物理腔体、炉管（Tube）或子处理单元标识，与 `ToolStateCut.unit_history` 对应 | `["CH-A", "CH-B"]` |
| `load_port_count` | 装卸口（Load Port）数 | `int32` | `int` | — | 否 | `>= 1` | 物理 FOUP 装载口数量，用于限制单机冻结区物理占位 | `3` |
| `port_mode` | 端口模式 | `id` | `str \| None` | — | 是 | `"NORMAL" \| "DEDICATED" \| "EXCLUDED"` | 端口可用模式；为 `"EXCLUDED"` 时该机台不参与排程（对应 `C10`） | `"NORMAL"` |
| `max_parallel_count` | 最大并行加工数 | `int32` | `int` | — | 否 | `>= 1` | 同一时刻机台最多同时加工的 Load 数（单槽位为 1，多腔体可 `> 1`，对应 `C23`） | `2` |
| `is_batch_tool` | 是否批处理设备 | `bool` | `bool` | — | 否 | `true / false` | 标记炉管/湿法槽等合批设备 | `false` |
| `batch_min_lots` | 最小开批数 | `int32` | `int` | — | 否 | `>= 1`（非批设备为 `1`） | MBS 规则下允许正常开批的最小 Lot 数（对应 `BATCHMN`） | `1` |
| `max_batch_lots` | 单批最大 Lot 数 | `int32` | `int` | — | 否 | `>= batch_min_lots` | 单次合批允许的 Lot 数上限（对应 C01） | `6` |
| `max_batch_wafers` | 单批最大晶圆片数 | `int32` | `int` | — | 否 | `>= 1` | 单次合批允许的晶圆总片数上限（对应 C01） | `150` |
| `batch_max_wait_ms` | 组批最大等待时长 | `int64` | `int \| None` | — | 是 | `>= 0`（毫秒）；非批设备为 `null` | 普通批达到该等待时间后允许不满批开炉（默认 `1_800_000` = 30 min） | `1800000` |
| `hot_batch_wait_ms` | 热片组批最大等待时长 | `int64` | `int \| None` | — | 是 | `>= 0`（毫秒）；非批设备为 `null` | 批内含 VIP/Hot lot 时的缩短等待上限（默认 `600_000` = 10 min） | `600000` |
| `processing_unit` | 加工计费/计时单位 | `id` | `str` | — | 否 | `"WAFER" \| "LOT" \| "BATCH"` | 决定加工时间按片累加、按 Lot 计还是整批固定（对应 SMT2020 `PTPER`） | `"LOT"` |
| `aux_inventory_capacity` | 辅助资源挂载容量 | `int32` | `int` | — | 否 | `>= 0` | 机台同时可挂载的光罩等辅助资源上限（非光刻为 0，对应 `C29`） | `1` |
| `is_bottleneck_candidate` | 是否瓶颈候选机群 | `bool` | `bool` | — | 否 | `true / false` | 标记是否纳入瓶颈 CP-SAT 候选范围（也可按实时负荷动态覆盖） | `true` |
| `mdm_version` | 主数据版本号 | `id` | `str` | PK | 否 | 非空字符串 | 指向主数据版本日志，供离线重放溯源 | `"mdm-20261214-01"` |
| `updated_at` | 最后更新时间 | `timestamp[us, UTC]` | `int` (ms) | — | 否 | UTC 时间戳 | 该机台主数据最后生效时刻 | `2026-12-14T00:00:00Z` |

---

## 2. 表级校验规则与三值可行性

1. **主键唯一**：同一 `mdm_version` 下 `tool_id` 不得重复；违者抛 `ERR_CUT_UNKNOWN_GROUP_REF` / 数据加载失败。
2. **容量合法**：必须满足 `1 <= batch_min_lots <= max_batch_lots`、`max_batch_wafers >= 1`、`max_parallel_count >= 1`、`len(unit_ids) >= 1`。
3. **`unknown` 触发条件**：若 `is_batch_tool == true` 但 `max_batch_lots` 或 `max_batch_wafers` 缺失，涉及该机台的合批候选判定一律返回 `unknown`（生产按 `denied` 处理）。
4. **使用方**：`CutBuilder`（校验设备归属与容量）、`Scheduler`（并行槽位/合批/位置查询）、`ScheduleOutput` 导出器（回填 `tool_location_id`）。
