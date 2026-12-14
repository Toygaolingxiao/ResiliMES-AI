# 分表 17 · 机台装卸口主数据（`tool_ports.parquet`）

- **表名**：`tool_ports`（对齐 `catalog.py` 的 `tool_ports`，从 `tools` 独立拆分，按 1 行/端口组织）
- **类别**：准静态主数据（独立 Parquet 文件 + 内存只读缓存；端口实时占用态存放在分表 11 `tool_state_cut.port_states[]`）
- **刷新频率**：机台端口模式调整、屏蔽或载具兼容配置变更时刷新
- **主键（PK）**：`(snapshot_id, tool_id, port_id)`
- **排序键（Sort By）**：`tool_id, port_id`

---

## 1. 项目定义（Column Specification）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | 否 | `YYYYMMDDHHMMSS_mmm` | 持久化主键前缀（对齐 `catalog.py`） | `"20261214004000_000"` |
| `tool_id` | 所属机台编号 | `id` | `str` | PK, FK → `tools` | 否 | 必须存在于 `tools` | 端口归属的机台 | `"LITHO-02"` |
| `port_id` | 装卸口编号 | `id` | `str` | PK | 否 | 机台内唯一（如 `"LP1"`, `"LP2"`, `"LP3"`） | 物理 Load Port 标识（SEMI E87） | `"LP1"` |
| `port_direction` | 端口方向 | `id` | `str` | — | 否 | `"LOAD" \| "UNLOAD" \| "BOTH"` | 仅 `LOAD` 与 `BOTH` 端口可作为进料投递目标 | `"BOTH"` |
| `port_mode` | 端口运行模式 | `id` | `str` | — | 否 | `"NORMAL" \| "DEDICATED" \| "EXCLUDED"` | 为 `"EXCLUDED"` 时该端口不参与排程与叫料（若整机全部进料端口均 `EXCLUDED`，对应 `C10` 机台排除） | `"NORMAL"` |
| `allowed_carrier_types` | 允许载具（FOUP）类型 | `list<id>` | `tuple[str, ...] \| None` | — | 是 | `null`=未知（判 `unknown`）；非空列表=允许的 `carrier_type` 集合 | 检查批次所在 FOUP 是否可装入该端口（如金属/非金属隔离 FOUP） | `["FOUP_STD", "FOUP_CU"]` |
| `allowed_sub_lot_types` | 允许批次子类型 | `list<id>` | `tuple[str, ...] \| None` | — | 是 | `null`=不限子类型；非空如 `["PROD", "HOT"]` 或 `["DM"]` | 支持专供 Hot Lot 或专供 Dummy 调机片的专用端口配置 | `["PROD", "ENG"]` |
| `location_id` | 端口 OHT 投递坐标 | `id` | `str` | FK → `locations` | 否 | 必须存在于 `locations` | AMHS/OHT 投递 FOUP 的精确目标位置 | `"LOC-F1-B03-LP1"` |
| `mdm_version` | 主数据版本号 | `id` | `str` | — | 否 | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |

---

## 2. P2 排程层 vs P3/MCS 派工层的 Port 分工规则

1. **P2 排程层（24h 视界）不提前写死 `LP1` vs `LP2`**：
   - P2 仅校验两项硬条件：① 目标机台至少存在 1 个 `port_direction ∈ {"LOAD", "BOTH"}`、`port_mode != "EXCLUDED"`、运行态非 `DOWN` 且兼容批次 `carrier_type / sub_lot_type` 的可用端口（否则该机台对本批次判 `denied`）；② 机台 `FROZEN` 区提前叫料到门口待命的 FOUP 数不超过该机台当前可用进料端口数（防止 OHT 堵死）。
2. **P3 实时派工 / MCS（搬送下发瞬间）分配具体 `port_id`**：
   - 消费 `where-next` 的 `target_tool_id` 时，实时读取 `ToolStateCut.port_states[]`，挑选一个状态为 `EMPTY` 且满足 `allowed_carrier_types / allowed_sub_lot_types` 的 `port_id`，立即置为 `RESERVED(lot_id)` 后下发 OHT 搬运。
