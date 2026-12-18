# 分表 10 · 搬送路径能力与辅助资源主数据（`transfer_routes.parquet` & `aux_resources.parquet`）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **表名**：`transfer_routes` + `aux_resources`（以 `v2` 为主并完整吸收 `catalog.py` v1 全部列）
- **类别**：静态 / 准静态主数据（独立 Parquet 文件 + 内存只读缓存）
- **刷新频率**：厂区物流布局、搬送上限或光罩资产变更时刷新

---

## 1. `transfer_routes` 项目定义（搬送路径、时长、禁行与并发上限）

- **主键（PK）**：`(snapshot_id, source_location_id, destination_location_id)`
- **排序键（Sort By）**：`source_location_id, destination_location_id`

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 版本归属 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | 否 | `v1` | `YYYYMMDDHHMMSS_mmm` | 持久化快照主键前缀 | `"20261214004000_000"` |
| `source_location_id` | 起点位置 ID | `id` | `str` | PK, FK → `locations` | 否 | `v1` | 非空字符串 | 起点 Bay/Stocker/Building 位置编码 | `"LOC-F1-B03"` |
| `destination_location_id` | 终点位置 ID | `id` | `str` | PK, FK → `locations` | 否 | `v1` | 非空字符串 | 终点位置编码 | `"LOC-F2-B08"` |
| `transfer_duration_s` | 标准搬送时长（秒，`v1` 列） | `duration_s` (`int64`) | `int` | — | 否 | `v1` | `>= 0`（整秒） | 保留 `v1` 列；若仅导入 `v1` 则按 `* 1000` 换算为 `transfer_duration_ms` | `180` |
| `transfer_duration_ms` | 标准搬送时长（毫秒） | `int64` | `int` | — | 否 | `v2` | `>= 0`（毫秒） | 该路径标准搬运耗时（用于生成 `lot_plans` 的 `TRANSFER` 段） | `180000` |
| `capacity_limit` | 路径并行搬送上限 | `int32` | `int \| None` | — | 是 | `v1` | `>= 1`、`0`（禁止并发）或 `null`（明确不限并发） | 同一时刻该路径最多允许同时在途的批次数（对应 M11 `transfer.capacity` / `REQ-C-10`） | `10` |
| `is_prohibited` | 是否禁止搬送 | `bool` | `bool` | — | 否 | `v1` | `true / false` | `true` 表示该起止位置间禁止直达搬运（对应 M11 `transfer.route_deny` / `REQ-C-10`） | `false` |
| `mdm_version` | 主数据版本号 | `id` | `str` | — | 否 | `v2` | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |
| `source_row_hash` | 来源行哈希 | `utf8` | `str \| None` | — | 是 | `v1` | 可空 | 导入审计哈希 | `"sha256:..."` |

**三值可行性规则（严格遵守 M11 `transfer.route_deny` / M11 `transfer.capacity`）**：当两位置不同（`source != destination`）且未出现在 `transfer_routes` 中时，引擎**判定为 `unknown`**（生产按 `denied` 处理，绝不默认放行）。同位置自环（`source == destination`）默认 `transfer_duration_ms = 0` 且允许（除非显式声明自环策略）。SMT2020 等无显式路径表的基准数据集，由第 1 册 §5 合成适配器按同区 `60_000 ms` / 跨区 `180_000 ms` 显式展开完整 `transfer_routes` 表。

---

## 2. `aux_resources` 项目定义（光罩 Reticle 等物理辅助资源）

- **主键（PK）**：`(snapshot_id, aux_resource_id)`
- **排序键（Sort By）**：`resource_type, aux_resource_id`

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 版本归属 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | 否 | `v1` | `YYYYMMDDHHMMSS_mmm` | 持久化快照主键前缀 | `"20261214004000_000"` |
| `aux_resource_id` | 物理资源副本 ID | `id` | `str` | PK | 否 | `v1` | 全厂唯一字符串 | 单个物理光罩副本 ID（如 `RET-A28-L1-1`） | `"RET-A28-L1-1"` |
| `resource_type` | 资源类型 | `id` | `str` | — | 否 | `v1` | `"RETICLE" \| "FIXTURE" \| "OTHER"` | 沿用 `v1` 列名，区分光罩、治具等物理资源 | `"RETICLE"` |
| `is_active` | 是否启用可用 | `bool` | `bool` | — | **否** | `v1` | `true / false` | 吸收 `v1` 非空列；`false` 表示报废/送检停用，不得分配（对应 M10 `aux.*`） | `true` |
| `aux_resource_group_id` | 辅助资源组 ID | `id` | `str \| None` | FK ← `route_steps` | 是 | `v1` | 非空字符串或 `null` | 同一光罩型号的多套物理副本共享同一组 ID（参与 M10 `aux.*` 分组匹配时必填） | `"RET-GRP-A28-L1"` |
| `home_location_id` | 默认存放库位 | `id` | `str \| None` | FK → `locations` | 是 | `v2` | 可空 | 光罩柜（Reticle Stocker）位置编码 | `"RET-STK-01"` |
| `mount_ms` | 跨机台换装时长 | `int64` | `int` | — | 否 | `v2` | `>= 0`（毫秒，默认 `300_000` = 5 min） | 光罩从另一台机台或光罩柜安装到目标机台的准备时间 | `300000` |
| `mdm_version` | 主数据版本号 | `id` | `str` | — | 否 | `v2` | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |
| `source_row_hash` | 来源行哈希 | `utf8` | `str \| None` | — | 是 | `v1` | 可空 | 导入审计哈希 | `"sha256:..."` |

**校验规则（对应 M10 `aux.*`）**：① 资源必须 `is_active == true`；② 同一 `aux_resource_id` 在任意时刻（含跨机换装 `MOUNT` 区间 `[next.starts_at_ms - mount_ms, next.starts_at_ms)` 与加工 `IN_USE` 区间）只能被 1 台机台占用；③ 跨机使用时须满足 `next.starts_at_ms >= prev.ends_at_ms + mount_ms`；④ `MOUNT` 区间计入目标机台 `tools.aux_inventory_capacity`（占 1 个挂载槽位），并允许与机台 `SETUP` 并行重叠，不额外产生机台阻塞块（若 `mount_ms > setup_ms`，生产事件须待 `MOUNT` 完成后开工）；⑤ 任一时刻单台机台同时挂载（`MOUNT` + `IN_USE`）的资源总数不得超过 `tools.aux_inventory_capacity`。
