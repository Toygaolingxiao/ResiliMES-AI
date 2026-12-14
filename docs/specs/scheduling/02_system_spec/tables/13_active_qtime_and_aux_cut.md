# 分表 13 · 已开 Q-time 计时器、辅助资源与机群在制断面（`active_qtime_and_aux_cut`）

- **表名 / 对象**：`ScheduleInput.fab_cut.active_qtimes`、`aux_states`、`group_wip`
- **类别**：动态断面（每次排程由 `CutBuilder` 生成；仅记录动态态，静态规则分别查 `08_qtime_zones.md` 与 `10_transfer_routes_and_aux.md`）

---

## 1. `active_qtimes`（已打开 Q-time 计时器）

- **主键（PK）**：`(snapshot_id, instance_id)`
- **说明**：仅包含断面时刻**已经触发开始计时且尚未关闭**的 Q-time 窗口。若某工序同时触发链式与嵌套规则（如 `ope1→2` 与父窗 `ope1→3`），此处各自生成独立一行。

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | 否 | `YYYYMMDDHHMMSS_mmm` | 关联本次断面 | `"20261214004000_000"` |
| `instance_id` | 窗口实例 ID | `id` | `str` | PK | 否 | 全局唯一（含返工次序号） | 区分同一批次重复进入或返工重开的窗口实例（PR #208 规则 5） | `"QT-LOT1001-R01-pass1"` |
| `rule_id` | 关联规则 ID | `id` | `str` | FK → `qtime_zones` | 否 | 必须存在于 `qtime_zones` | 指向静态 Q-time 定义 | `"QT-A28-CLEAN-DEP"` |
| `lot_id` | 批次编号 | `id` | `str` | FK → `lot_state_cut` | 否 | 必须存在于 `lot_states` | 计时所属批次 | `"LOT-1001"` |
| `origin_sequence` / `target_sequence` | 起止顺序号 | `int32` | `int` | — | 否 | `origin < target` | 方便快速判断当前是否仍处窗口跨度内 | `50` / `70` |
| `anchor_mode` | 计时起止锚点 | `id` | `str` | — | 否 | `"END_TO_START" \| "END_TO_END" \| "START_TO_START" \| "START_TO_END"` | 与 `qtime_zones.anchor_mode` 一致 | `"END_TO_START"` |
| `limit_ms` | 最大允许间隔 | `int64` | `int` | — | 否 | `> 0`（毫秒） | 规则上限 | `14400000` |
| `kind` | 窗口拓扑类型 | `id` | `str` | — | 否 | `"single" \| "nested" \| "chained" \| "overlapping"` | 供约束图与解释使用 | `"nested"` |
| `parent_instance_id` | 嵌套父窗实例 ID | `id` | `str \| None` | FK → `active_qtimes` | 是 | 可空 | 指向同一批次已打开的外层父窗实例 | `"QT-LOT1001-1TO3-pass1"` |
| `chain_id` / `chain_index` | 所属链 ID / 段号 | `id` / `int32` | `str \| None` / `int` | — | 是/否 | 可空 / `>= 0` | 关联 `chain_in_wip` 与入口上限 | `"CHAIN-A28-L1"` / `0` |
| `hard` | 是否硬约束 | `bool` | `bool` | — | 否 | `true / false` | `true` 作为硬护栏，`false` 计软罚 | `true` |
| `state` | 断面时刻状态 | `id` | `str` | — | 否 | `"OPEN_FEASIBLE" \| "OPEN_BREACHED"` | 关键分流标志：`OPEN_BREACHED` 不作为硬约束进 CP-SAT（防整厂无解） | `"OPEN_FEASIBLE"` |
| `opened_at_ms` | 实际开窗时刻 | `int64` | `int` | — | 否 | `<= as_of_ms`（毫秒） | 起点工序实际完工/开工时间戳 | `12000000` |
| `deadline_at_ms` | 绝对截止时刻 | `int64` | `int` | — | 否 | `opened_at_ms + limit_ms` | 目标锚点不得晚于该时刻 | `26400000` |
| `min_need_ms` | 剩余最小必要工时 | `int64` | `int` | — | 否 | `>= 0`（毫秒） | 从当前步到目标锚点前的最小纯加工+搬送时间（按 `anchor_mode` 计算） | `5400000` |
| `slack_ms` | 断面剩余松弛 | `int64` | `int` | — | 否 | 可正可负（`deadline - as_of - min_need`） | `< 0` 必为 `OPEN_BREACHED`；`>= 0` 为 `OPEN_FEASIBLE` | `6600000` |

---

## 2. `aux_states`（辅助资源实时占用断面）

- **主键（PK）**：`(snapshot_id, aux_resource_id)`

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|
| `aux_resource_id` | 物理资源副本 ID | `id` | `str` | PK, FK → `aux_resources` | 否 | 必须存在于 `aux_resources` | 如物理光罩副本 | `"RET-A28-L1-1"` |
| `mounted_on_tool_id` | 当前挂载机台 | `id` | `str \| None` | FK → `tools` | 是 | `null` 表示在光罩柜（Stocker） | 判断同机复用是否免换装 | `"LITHO-02"` |
| `location_id` | 当前所在位置 | `id` | `str \| None` | — | 是 | 可空 | 当前库位或机台位置 | `"LOC-F1-B03"` |
| `active` | 是否健康可用 | `bool` | `bool` | — | 否 | `true / false` | 光罩破损/送检时为 `false`，不可分配 | `true` |
| `free_at_ms` | 预计释放时刻 | `int64` | `int` | — | 否 | `>= as_of_ms`（空闲时 `== as_of_ms`） | 若当前随在制批次使用，与该在制槽位 `free_at_ms` 一致 | `14400000` |

---

## 3. `group_wip`（机群实时在制与瓶颈负荷汇总）

- **主键（PK）**：`(snapshot_id, tool_group_id)`

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | 说明 | 示例值 |
|---|---|---|---|---|---|
| `tool_group_id` | 机群编号 | `id` | `str` | 对应 `tools.tool_group_id` | `"Litho_BE_1"` |
| `up_tool_count` | 在线可用机台数 | `int32` | `int` | `e10_state ∈ {PRD, SBY}` 的机台数 | `12` |
| `waiting_lots` / `in_transit_lots` / `in_process_lots` | 排队/在途/在制批次数 | `int32` | `int` | 实时分状态在制计数（供 `downstream_starvation` 与 DRL 特征使用） | `28 / 4 / 11` |
| `queued_work_ms` | 排队总标准工时 | `int64` | `int` | 当前机群等待队列总加工时长（毫秒） | `145200000` |
| `target_wip` | 目标在制批次数 | `int32` | `int \| None` | 来自 L1 投片控制/CONWIP；未配置为 `null` | `20` |
| `bottleneck_load_ratio` | 瓶颈负荷比 | `float64` | `float` | `queued_work_ms / max(up_tool_count * horizon_ms, 1)`，用于 Top-K 瓶颈排序 | `0.86` |
