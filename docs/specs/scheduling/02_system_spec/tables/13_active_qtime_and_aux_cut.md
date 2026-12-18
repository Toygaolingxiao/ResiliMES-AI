# 分表 13 · 已开 Q-time 计时器、辅助资源与机群在制断面（`active_qtime_and_aux_cut`）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **表名 / 对象**：`ScheduleInput.fab_cut.active_qtimes`、`aux_states`、`group_wip`
- **类别**：动态断面（每次排程由 `CutBuilder` 生成；仅记录动态态，静态规则分别查 [08_qtime_zones.md](./08_qtime_zones.md) 与 [10_transfer_routes_and_aux.md](./10_transfer_routes_and_aux.md)）

---

## 1. `active_qtimes`（已打开 Q-time 计时器）

- **主键（PK）**：`(snapshot_id, instance_id)`
- **说明**：包含断面时刻**已经触发开始计时且尚未关闭**的 Q-time 窗口。对于 `START_TO_START / START_TO_END`，当批次已在 `origin_sequence` 处于 `IN_PROCESS` 时窗口即已打开（`opened_at_ms = process_started_at_ms`）；对于 `END_TO_START / END_TO_END`，在 `origin_sequence` 完工后打开。若某工序同时触发链式与嵌套规则（如 `ope1→2` 与父窗 `ope1→3`），此处各自生成独立一行。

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
| `hard` | 是否硬约束 | `bool` | `bool` | — | 否 | `true / false` | `true` 作为硬约束，`false` 计软罚 | `true` |
| `state` | 断面时刻状态 | `id` | `str` | — | 否 | `"OPEN_FEASIBLE" \| "OPEN_BREACHED"` | `OPEN_BREACHED` 立即触发 `WARN_CUT_QTIME_BREACHED` 告警，不进 CP-SAT 硬约束；批次未被 Hold 时仍正常参与排程，优先级排在 `OPEN_FEASIBLE` 之后、普通批次之前 | `"OPEN_FEASIBLE"` |
| `opened_at_ms` | 实际开窗时刻 | `int64` | `int` | — | 否 | `<= as_of_ms`（毫秒） | 起点工序实际完工/开工时间戳 | `12000000` |
| `deadline_at_ms` | 绝对截止时刻 | `int64` | `int` | — | 否 | `opened_at_ms + limit_ms` | 目标锚点不得晚于该时刻 | `26400000` |
| `min_need_ms` | 剩余最小必要工时 | `int64` | `int` | — | 否 | `>= 0`（毫秒） | 精确公式见 §1.1 | `5400000` |
| `slack_ms` | 断面剩余松弛 | `int64` | `int` | — | 否 | `deadline_at_ms - (as_of_ms + min_need_ms)` | `< 0` 必为 `OPEN_BREACHED`；`>= 0` 为 `OPEN_FEASIBLE` | `6600000` |

### 1.1 `min_need_ms` 与 `slack_ms` 精确计算公式

为消除在制、在途、多机台异构工时及四种锚点下的歧义，`min_need_ms` 定义为从 `as_of_ms` 到目标锚点的**零排队最小物理耗时**：

1. **当前态剩余时间 $t_{\text{curr}}$**：
   - `IN_PROCESS`：`running_load.free_at_ms - as_of_ms`（若当前步就是 `target_sequence` 且为 `*_TO_END`，则即为目标完工剩余时间；若为 `*_TO_START` 且已开工则窗口已关闭，不进 `active_qtimes`）；
   - `IN_TRANSIT` / `WAITING`：`max(0, earliest_ready_at_ms - as_of_ms)`；
   - `HELD`：`max(0, hold_release_at_ms - as_of_ms)`（无 `hold_release_at_ms` 时视为不可预测，状态维持挂起）。
2. **后续中间必测步耗时 $\sum_{s}$**：对 `current_sequence` 至 `target_sequence - 1` 间每一个非跳过必测步骤（`IN_PROCESS` 时从 `current_sequence + 1` 起），累加“该步在所有合格机台上的最小纯加工时长 + 到下一必测步的最小合法 `transfer_duration_ms`”。
3. **目标步耗时 $t_{\text{target}}$**：
   - `anchor_mode ∈ {"END_TO_START", "START_TO_START"}`：$t_{\text{target}} = 0$（仅须在截止前**开工**）；
   - `anchor_mode ∈ {"END_TO_END", "START_TO_END"}`：$t_{\text{target}} =$ 目标步在合格机台上的最小纯加工时长（须在截止前**完工**）。
4. 合计：`min_need_ms = t_curr + sum_mid + t_target`，`slack_ms = deadline_at_ms - (as_of_ms + min_need_ms)`。

---

## 2. `aux_states`（辅助资源实时占用断面）

- **主键（PK）**：`(snapshot_id, aux_resource_id)`

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | 否 | `YYYYMMDDHHMMSS_mmm` | 关联本次断面 | `"20261214004000_000"` |
| `aux_resource_id` | 物理资源副本 ID | `id` | `str` | PK, FK → `aux_resources` | 否 | 必须存在于 `aux_resources` | 如物理光罩副本 | `"RET-A28-L1-1"` |
| `mounted_on_tool_id` | 当前挂载机台 | `id` | `str \| None` | FK → `tools` | 是 | `null` 表示在光罩柜（Stocker） | 判断同机复用是否免换装 | `"LITHO-02"` |
| `location_id` | 当前所在位置 | `id` | `str \| None` | FK → `locations` | 是 | 可空 | 当前库位或机台位置 | `"LOC-F1-B03"` |
| `active` | 是否健康可用 | `bool` | `bool` | — | 否 | `true / false` | 光罩破损/送检时为 `false`，不可分配 | `true` |
| `free_at_ms` | 预计释放时刻 | `int64` | `int` | — | 否 | `>= as_of_ms`（空闲时 `== as_of_ms`） | 若当前随在制批次使用，与该在制槽位 `free_at_ms` 一致 | `14400000` |

---

## 3. `group_wip`（机群实时在制与瓶颈负荷汇总）

- **主键（PK）**：`(snapshot_id, tool_group_id)`

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | 说明与精确公式 | 示例值 |
|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | 关联本次断面 | `"20261214004000_000"` |
| `tool_group_id` | 机群编号 | `id` | `str` | 对应 `tools.tool_group_id` | `"Litho_BE_1"` |
| `up_tool_count` | 在线可用机台数 | `int32` | `int` | `e10_state ∈ {PRD, SBY}` 的机台数（为 `0` 时标记全宕机群，不进入 CP-SAT Top-K） | `12` |
| `waiting_lots` / `in_transit_lots` / `in_process_lots` | 排队/在途/在制批次数 | `int32` | `int` | 实时分状态在制计数（供 `downstream_starvation` 与 DRL 特征使用） | `28 / 4 / 11` |
| `queued_work_ms` | 折算合批后的待加工总工时 | `int64` | `int` | 统计当前 `waiting_lots + in_transit_lots` 的有效机台工时（毫秒）：单片步取标准工时，批处理步按 `standard_tact_ms / eff_batch_min_lots` 折算，避免 6-lot 炉管负荷虚高 6 倍 | `145200000` |
| `available_capacity_ms` | 视界内扣除 PM 后的有效机台总工时 | `int64` | `int` | $\sum_{\text{tool} \in \text{up}} \left(\text{max\_parallel\_count} \cdot \text{horizon\_ms} - \text{unavail\_overlap\_ms}\right)$ | `980000000` |
| `target_wip` | 目标在制批次数 | `int32` | `int \| None` | 来自 L1 投片控制/CONWIP；未配置为 `null` | `20` |
| `bottleneck_load_ratio` | 瓶颈负荷比 | `float64` | `float \| None` | 当 `up_tool_count == 0` 或 `available_capacity_ms == 0` 时固定为 **`null`**（全宕机群跳过 Top-K 精确求解）；否则等于 `queued_work_ms / available_capacity_ms`（用于 Top-K 降序排序） | `0.86` |
