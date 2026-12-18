# 分表 16 · 物理位置与库容主数据（`locations.parquet`）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **表名**：`locations`（`schema/v2` 新增扩展主表，`LocationMaster`，作为 `tools`、`tool_ports`、`lot_state_cut`、`aux_resources` 与 `transfer_routes` 的唯一位置真值表）
- **类别**：静态主数据（独立 Parquet 文件 + 内存只读缓存）
- **刷新频率**：厂区布局、Stocker/OHB 改造或库容调整时刷新
- **主键（PK）**：`(snapshot_id, location_id)`（内存只读缓存按 `(mdm_version, location_id)` 索引）
- **排序键（Sort By）**：`building_id, area_id, location_id`

---

## 1. 项目定义（Column Specification）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | 否 | `YYYYMMDDHHMMSS_mmm` | 持久化快照主键前缀 | `"20261214004000_000"` |
| `location_id` | 物理位置唯一 ID | `id` | `str` | PK | 否 | 全厂唯一非空字符串 | Stocker、OHB、Bay 或机台端口位置的统一主键 | `"LOC-F1-B03-STK1"` |
| `location_kind` | 位置类型 | `id` | `str` | — | 否 | `"BUILDING" \| "FLOOR" \| "AREA" \| "STOCKER" \| "OHB" \| "TOOL_PORT"` | 区分物理层级与暂存设施类型 | `"STOCKER"` |
| `parent_location_id` | 上级位置 ID | `id` | `str \| None` | FK → `locations` | 是 | 顶层 `BUILDING` 为 `null` | 构成位置树 `BUILDING → FLOOR → AREA → STOCKER/OHB/TOOL_PORT` | `"BAY-LITHO-A"` |
| `building_id` | 所属厂房 / 栋号 | `id` | `str` | — | 否 | 非空字符串（单厂填 `"FAB1"`） | 跨栋搬送路径与禁行规则的一级位置键 | `"FAB1"` |
| `floor_id` | 所属楼层 | `id` | `str \| None` | — | 是 | 可空 | 跨楼层升降机搬运参考 | `"F1"` |
| `area_id` | 所属 Bay / 区域 | `id` | `str` | — | 否 | 非空字符串 | 同区/跨区默认搬送归属 | `"BAY-LITHO-A"` |
| `carrier_capacity` | 载具（FOUP）库容上限 | `int32` | `int \| None` | — | 是 | `>= 1` 或 `null`（区域级节点不限） | Stocker / OHB 可存放的最大 FOUP 数量，满库时不可再送入暂存 | `240` |
| `is_active` | 是否启用 | `bool` | `bool` | — | 否 | `true / false` | Stocker 维护或区域封闭时置 `false` | `true` |
| `mdm_version` | 主数据版本号 | `id` | `str` | — | 否 | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |
| `source_row_hash` | 来源行哈希 | `utf8` | `str \| None` | — | 是 | 可空 | 导入审计哈希 | `"sha256:..."` |

---

## 2. 表级校验规则

1. **无环位置树**：`parent_location_id` 不得指向自身或形成环路，违者抛 Fatal 码 `ERR_CUT_LOCATION_CYCLE`。
2. **外键锚点与冗余列一致性**：`tools.location_id`、`tool_ports.location_id`、`lot_state_cut.location_id` 以及 `transfer_routes` 的 `source/destination_location_id` 必须全部存在于本表；且 `tools` 与 `lot_state_cut` 中冗余保存的 `building_id / floor_id / area_id` 必须以 `locations[location_id]` 为真值完全一致，矛盾则报 `ERR_CUT_LOCATION_CYCLE` / 加载失败。
3. **`STOCKER / OHB` 容量检查**：`location_kind ∈ {"STOCKER", "OHB"}` 时 `carrier_capacity` 应为正整数；缺失时若启用库容检查则判 `unknown`。
