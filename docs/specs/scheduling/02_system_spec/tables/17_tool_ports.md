# 分表 17 · 机台装卸口主数据（`tool_ports.parquet`）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **表名**：`tool_ports`（以 `v2` SEMI E87 物理装卸口设计为主，按 1 行/端口组织，并完整吸收 `catalog.py` v1 的 `port_mode_id / mode_priority / is_enabled` 端口模式列；实时占用态存放在分表 11 `tool_state_cut.port_states[]`）
- **类别**：准静态主数据（独立 Parquet 文件 + 内存只读缓存）
- **刷新频率**：机台端口模式调整、屏蔽或载具兼容配置变更时刷新
- **主键（PK）**：`(snapshot_id, tool_id, port_id)`（`v1` 导入无物理口号时自动合成 `port_id = f"MODE-{port_mode_id}"`）
- **排序键（Sort By）**：`tool_id, mode_priority, port_id`

---

## 1. 项目定义（Column Specification）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 版本归属 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | 否 | `v1` | `YYYYMMDDHHMMSS_mmm` | 持久化快照主键前缀 | `"20261214004000_000"` |
| `tool_id` | 所属机台编号 | `id` | `str` | PK, FK → `tools` | 否 | `v1` | 必须存在于 `tools` | 端口归属的机台 | `"LITHO-02"` |
| `port_id` | 物理装卸口编号 | `id` | `str` | PK | 否 | `v2` | 机台内唯一（如 `"LP1"`, `"LP2"`, `"LP3"`） | 物理 Load Port 标识（SEMI E87） | `"LP1"` |
| `port_mode_id` | 端口模式编号（`v1` 吸收） | `id` | `str` | — | 否 | `v1` | 如 `"NORMAL" \| "DEDICATED" \| "EXCLUDED"` 或站点模式码 | 保留 `v1` 字段，用于 M01 `eligibility.tool_mode` 端口排除规则判定 | `"NORMAL"` |
| `mode_priority` | 端口模式优先级（`v1` 吸收） | `int32` | `int \| None` | — | 是 | `v1` | `>= 0`（越小越优先） | 当 `tools.port_aggregation_rule == "highest_priority_port"` 时，按最高优先级端口决定整机是否排除 | `1` |
| `is_enabled` | 端口是否启用（`v1` 吸收） | `bool` | `bool \| None` | — | 是 | `v1` | `true / false` | `false` 表示该端口停用不参与进料（`null` 时在生产判 `unknown`） | `true` |
| `port_direction` | 端口方向 | `id` | `str` | — | 否 | `v2` | `"LOAD" \| "UNLOAD" \| "BOTH"` | 仅 `LOAD` 与 `BOTH` 端口可作为进料投递目标 | `"BOTH"` |
| `port_mode` | 端口运行模式 | `id` | `str` | — | 否 | `v2` | `"NORMAL" \| "DEDICATED" \| "EXCLUDED"` | 为 `"EXCLUDED"` 时该端口不参与排程与叫料（按 `port_aggregation_rule` 汇总对应 M01 `eligibility.tool_mode`） | `"NORMAL"` |
| `allowed_carrier_types` | 允许载具（FOUP）类型 | `list<id>` | `tuple[str, ...] \| None` | — | 是 | `v2` | `null`=未知（判 `unknown`）；非空列表=允许的 `carrier_type` 集合 | 检查批次所在 FOUP 是否可装入该端口（如金属/非金属隔离 FOUP） | `["FOUP_STD", "FOUP_CU"]` |
| `allowed_sub_lot_types` | 允许批次子类型 | `list<id>` | `tuple[str, ...] \| None` | — | 是 | `v2` | `null`=不限子类型；非空如 `["PROD", "HOT"]` 或 `["DM"]` | 支持专供 Hot Lot 或专供 Dummy 调机片的专用端口配置 | `["PROD", "ENG"]` |
| `location_id` | 端口 OHT 投递坐标 | `id` | `str` | FK → `locations` | 否 | `v2` | 必须存在于 `locations` | AMHS/OHT 投递 FOUP 的精确目标位置 | `"LOC-F1-B03-LP1"` |
| `mdm_version` | 主数据版本号 | `id` | `str` | — | 否 | `v2` | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |
| `source_row_hash` | 来源行哈希 | `utf8` | `str \| None` | — | 是 | `v1` | 可空 | 导入审计哈希 | `"sha256:..."` |

---

## 2. P2 排程层 vs P3/MCS 派工层的 Port 分工与炉管内缓存规则

1. **P2 排程层（24h 视界）不提前写死 `LP1` vs `LP2`**：
   - P2 校验三项硬条件：
     1. 按 `tools.port_aggregation_rule`（`any_port / all_port / highest_priority_port`）结合 `is_enabled` 与 `port_mode` 确认机台未被 M01 `eligibility.tool_mode` 排除（规则或模式缺失判 `unknown`）；
     2. 目标机台至少存在 1 个 `port_direction ∈ {"LOAD", "BOTH"}`、`is_enabled == true`、`port_mode != "EXCLUDED"`、运行态非 `DOWN` 且兼容批次 `carrier_type / sub_lot_type` 的进料端口（`allowed_carrier_types is None` 判 `unknown`；无兼容口判 `denied`）；
     3. 机台 `FROZEN` 区提前锁定归属的 FOUP 总数 **`<= 当前可用进料端口数 + tools.internal_carrier_buffer_capacity`**（非批单机内缓存为 `0`，300mm 扩散炉内缓存为 `12–25`，保证 6-lot 合批能正常进入冻结区而不突破物理暂存容量）。
2. **P3 实时派工 / MCS（搬送下发瞬间）分配具体 `port_id`**：
   - 消费 `where-next` 的 `target_tool_id` 时，实时读取 `ToolStateCut.port_states[]`，挑选一个状态为 `EMPTY` 且满足 `allowed_carrier_types / allowed_sub_lot_types` 的 `port_id`，立即置为 `RESERVED(lot_id)` 后下发 OHT 分批搬运。
