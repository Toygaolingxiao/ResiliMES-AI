# 分表 10 · 搬送路径能力与辅助资源主数据（`transfer_routes.parquet` & `aux_resources.parquet`）

- **表名**：`transfer_routes` + `aux_resources`（对齐 `catalog.py`）
- **类别**：静态 / 准静态主数据（独立 Parquet 文件 + 内存只读缓存）
- **刷新频率**：厂区物流布局、搬送上限或光罩资产变更时刷新

---

## 1. `transfer_routes` 项目定义（搬送路径、时长、禁行与并发上限）

- **主键（PK）**：`(snapshot_id, source_location_id, destination_location_id)`（持久化表对齐 `catalog.py`）
- **排序键（Sort By）**：`source_location_id, destination_location_id`

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|
| `source_location_id` | 起点位置 ID | `id` | `str` | PK | 否 | 非空字符串 | 起点 Bay/Stocker/Building 位置编码 | `"LOC-F1-B03"` |
| `destination_location_id` | 终点位置 ID | `id` | `str` | PK | 否 | 非空字符串 | 终点位置编码 | `"LOC-F2-B08"` |
| `transfer_duration_ms` | 标准搬送时长 | `int64` | `int` | — | 否 | `>= 0`（毫秒） | 该路径标准搬运耗时（用于生成 `lot_plans` 的 `TRANSFER` 段） | `180000` |
| `capacity_limit` | 路径并行搬送上限 | `int32` | `int \| None` | — | 是 | `>= 1` 或 `null`（不限） | 同一时刻该路径最多允许同时在途的批次数（对应 `C33` / `REQ-C-10`） | `10` |
| `is_prohibited` | 是否禁止搬送 | `bool` | `bool` | — | 否 | `true / false` | `true` 表示该起止位置间禁止直达搬运（对应 `C27` / `REQ-C-10`） | `false` |
| `mdm_version` | 主数据版本号 | `id` | `str` | PK | 否 | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |

**三值可行性规则（严格遵守 `C27` / `C33`）**：当两位置不同（`source != destination`）且未出现在 `transfer_routes` 中时，引擎**判定为 `unknown`**（生产按 `denied` 处理，绝不静默默认放行）。SMT2020 等无显式路径表的基准数据集，由上游适配器在加载期按同区 `60s` / 跨区 `180s` 显式展开为完整 `transfer_routes` 表供引擎读取。

---

## 2. `aux_resources` 项目定义（光罩 Reticle 等物理辅助资源）

- **主键（PK）**：`(snapshot_id, aux_resource_id)`（持久化表对齐 `catalog.py`）
- **排序键（Sort By）**：`aux_resource_group_id, aux_resource_id`

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|
| `aux_resource_id` | 物理资源副本 ID | `id` | `str` | PK | 否 | 全厂唯一字符串 | 单个物理光罩副本 ID（如 `RET-A28-L1-1`） | `"RET-A28-L1-1"` |
| `aux_resource_group_id` | 辅助资源组 ID | `id` | `str` | FK ← `route_steps` | 否 | 非空字符串 | 同一光罩型号的多套物理副本共享同一组 ID | `"RET-GRP-A28-L1"` |
| `resource_kind` | 资源类型 | `id` | `str` | — | 否 | `"RETICLE" \| "FIXTURE" \| "OTHER"` | 区分光罩、治具等物理资源 | `"RETICLE"` |
| `home_location_id` | 默认存放库位 | `id` | `str \| None` | — | 是 | 可空 | 光罩柜（Reticle Stocker）位置编码 | `"RET-STK-01"` |
| `mount_ms` | 跨机台换装时长 | `int64` | `int` | — | 否 | `>= 0`（毫秒，默认 `300_000` = 5 min） | 光罩从另一台机台或光罩柜安装到目标机台的准备时间 | `300000` |
| `mdm_version` | 主数据版本号 | `id` | `str` | PK | 否 | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |

**校验规则（对应 `C29`）**：同一 `aux_resource_id` 在任意时刻只能被 1 台机台占用；跨机使用时须满足 `next.starts_at_ms >= prev.ends_at_ms + mount_ms`。
