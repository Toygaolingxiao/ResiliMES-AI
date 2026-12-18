# 分表 11 · 设备实时动态断面（`tool_state_cut`）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **表名 / 对象**：`ScheduleInput.fab_cut.tool_states`（归档时可导出为 `tool_state_cut.parquet`）
- **类别**：动态断面（每次 5 分钟周期或事件触发重排时由 `CutBuilder` 生成；仅包含会随时间变化的实时态，静态规格外键指向 [01_tools.md](./01_tools.md)）
- **主键（PK）**：`(snapshot_id, tool_id)`
- **排序键（Sort By）**：`tool_id`

---

## 1. 主表 `ToolStateCut` 项目定义

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | 否 | `YYYYMMDDHHMMSS_mmm` | 关联本次排程断面 | `"20261214004000_000"` |
| `tool_id` | 机台编号 | `id` | `str` | PK, FK → `tools` | 否 | 必须存在于 `tools.parquet` | 机台唯一标识 | `"LITHO-02"` |
| `e10_state` | SEMI E10 设备状态 | `id` | `str` | — | 否 | `"PRD" \| "SBY" \| "SDT" \| "UDT" \| "ENG" \| "NST"` | 决定机台当前是否可排（见第 1 册 §1.1 六态说明） | `"SBY"` |
| `e10_since_ms` | 当前状态起始时刻 | `int64` | `int` | — | 否 | `<= as_of_ms`（毫秒） | 进入当前 E10 状态的时刻，用于计算故障已持续时长或空闲时长 | `14100000` |
| `running_loads` | 当前在制占用列表 | `list<struct>` | `tuple[RunningLoad, ...]` | — | 否 | 长度 `<= tools.max_parallel_count`，且单 `unit_id` 最多 1 条 | 见 §2 子结构；`SBY/SDT/UDT/ENG/NST` 时为空列表 | `[]` |
| `unit_history` | 子单元历史运行态 | `list<struct>` | `tuple[UnitHistory, ...]` | — | 否 | 对应 `tools.unit_ids` | 见 §3 子结构；在 `SBY` 态保留上一炉的 recipe、gas 与完工时刻 | `[{...}]` |
| `mounted_aux_resource_ids` | 当前已挂载辅助资源 | `list<id>` | `tuple[str, ...]` | FK → `aux_resources` | 否 | 长度 `<= tools.aux_inventory_capacity` | 决定同机台复用光罩是否免除 `mount_ms` 及核对挂载容量上限 | `["RET-A28-L1-1"]` |
| `port_states` | 装卸口实时状态列表 | `list<struct>` | `tuple[PortState, ...]` | FK → `tool_ports` | 否 | 对应 `tool_ports` 各 `port_id` | 见 §4 子结构；供 P2 核算可用进料端口数、供 P3/MCS 挑空 Port 并置 `RESERVED` | `[{...}]` |
| `unavailable_windows` | 窗口内不可用区间 | `list<struct>` | `tuple[UnavailableWindow, ...]` | — | 否 | 按 `starts_at_ms` 升序无重叠 | 合并后的 PM / `UDT` 修复 ETR / `ENG` / `NST` 半开区间 `[starts_at_ms, ends_at_ms)`，每条带 `instance_id`、`unit_id\|null`、`kind` 与 `semantics_flag` | `[{...}]` |
| `cumulative_counters` | 累计计数器列表（预留） | `list<struct>` | `tuple[CounterState, ...]` | — | 否 | 可为空列表 `[]` | 预留给累计膜厚/片数保养（M05 `tool_state.cumulative_pm`）：`(unit_id, counter_name, current_value, alert_threshold)` | `[]` |

---

## 2. 嵌套子结构 `RunningLoad`（当前在制槽位）

| 字段 | 类型 | 可空 | 说明 |
|---|---|---|---|
| `load_id` | `str` | 否 | 正在执行的 Load / Control Job ID |
| `unit_id` | `str \| None` | 是 | 正在加工的腔体/Tube ID（单腔机为 `"MAIN"`） |
| `lot_members` | `tuple[LoadLotMember, ...]` | 否 | 正在加工的批次成员列表（每项 `{lot_id, step_id, sequence, pass_count}`，合批 `>= 2`），原生支持同 recipe 跨产品/跨工序在制合批 |
| `lot_ids` | `tuple[str, ...]` | 否 | 与 `[m.lot_id for m in lot_members]` 严格同序一致的批次 ID 列表 |
| `logical_recipe_id` | `str` | 否 | 正在执行的逻辑 Recipe |
| `started_at_ms` | `int` | 否 | 实际开工时刻（`<= as_of_ms`） |
| `free_at_ms` | `int` | 否 | 预计完工释放时刻（`>= as_of_ms`；原预计早于 `as_of_ms` 时裁定为 `as_of_ms + overrun_grace_ms`（默认 `60_000 ms`）并记 `WARN_CUT_IN_PROCESS_OVERDUE`；若已连续逾期超过 `max_overdue_ms`（默认 `1_800_000 ms`）额外记 `WARN_CUT_IN_PROCESS_STALLED` 提示人工核查） |

## 3. 嵌套子结构 `UnitHistory`（`SBY` 历史态，细到 Tube / Chamber）

| 字段 | 类型 | 可空 | 说明 |
|---|---|---|---|
| `unit_id` | `str` | 否 | 对应 `tools.unit_ids` 中的具体腔体或炉管 |
| `last_logical_recipe_id` | `str \| None` | 是 | 上一次在该子单元运行的逻辑 Recipe（未知为 `null`） |
| `last_machine_recipe_id` | `str \| None` | 是 | 上一次运行的物理 Recipe（未知为 `null`） |
| `last_gas_id` | `str \| None` | 是 | 上一次使用的主工艺气体（用于计算 `gas_change_setup_ms`） |
| `last_finished_at_ms` | `int \| None` | 是 | 上一次完工时刻（`as_of_ms - last_finished_at_ms` 即当前空闲时长，用于触发 `conditioning_dummy` 调机片） |

## 4. 嵌套子结构 `PortState`（装卸口实时态，SEMI E87）

| 字段 | 类型 | 可空 | 说明 |
|---|---|---|---|
| `port_id` | `str` | 否 | 对应 `tool_ports.port_id`（如 `"LP1"`） |
| `port_state` | `str` | 否 | `"EMPTY" \| "LOADED" \| "RESERVED" \| "CLAMPED" \| "DOWN" \| "EXCLUDED"` |
| `occupied_by_carrier_id` | `str \| None` | 是 | `LOADED / CLAMPED` 时记录当前停放的 FOUP ID |
| `reserved_for_lot_id` | `str \| None` | 是 | `RESERVED` 时记录已预留给哪个在途/即将搬入的批次 |

---

## 5. 断面自检规则

1. `e10_state == "PRD"` 时 `1 <= len(running_loads) <= tools.max_parallel_count`，同一 `unit_id` 在 `running_loads` 中最多出现 1 次，且其中每个 `lot_id` 在 `lot_state_cut` 中必须为 `lifecycle == "IN_PROCESS"` 且 `current_tool_id == tool_id`；不匹配报 `ERR_CUT_TOOL_LOAD_MISMATCH`。
2. `e10_state == "UDT"` 且无 ETR 时，必须生成 `[as_of_ms, as_of_ms + horizon_ms)` 不可用区间并记 `WARN_CUT_UDT_UNKNOWN_ETR`。
3. `len(mounted_aux_resource_ids) <= tools.aux_inventory_capacity`。
