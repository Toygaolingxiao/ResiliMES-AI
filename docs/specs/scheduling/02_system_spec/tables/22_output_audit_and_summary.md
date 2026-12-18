# 分表 22 · 排程输出汇总、审计、出处与上行反馈 Schema（`ScheduleOutput` 伴随表 & `ScheduleFeedback`）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **所属规格**：`SCHED-SS-v2.3`（契约版本 `scheduling.io/v2`）
- **定位**：与 [14_schedule_events.md](./14_schedule_events.md)（机台视角）和 [15_lot_plans_and_transfers.md](./15_lot_plans_and_transfers.md)（批次视角）共同组成完整的 `ScheduleOutput` 契约，完整定义 `PlanMeta`、`qtime_audit`、`unscheduled`、`PlanDiff`、`PlanMetrics`、`PlanProvenance` 与上行 `ScheduleFeedback` 的逐项字段与精确计算公式。

---

## 1. `PlanMeta`（计划头信息 · `output_meta.json`）

| 字段名 | 中文名 | 类型 | 可空 | 值域 / 说明 | 示例值 |
|---|---|---|---|---|---|
| `schema_version` | 契约版本 | `str` | 否 | 固定 `"scheduling.io/v2"` | `"scheduling.io/v2"` |
| `plan_id` | 计划版本号 | `str` | 否 | `YYYYMMDDHHMMSS_mmm`（同毫秒追加 `_01` 递增） | `"20261214004001_000"` |
| `parent_plan_id` | 上一版生效计划 ID | `str \| None` | 是 | 首版为 `null`，构成计划版本链 | `"20261214003501_000"` |
| `snapshot_id` | 关联断面 ID | `str` | 否 | 与输入 `ScheduleInput.meta.snapshot_id` 相同 | `"20261214004000_000"` |
| `input_hash` | 输入断面哈希 | `str` | 否 | 与输入 `ScheduleInput.meta.input_hash` 相同 | `"sha256:..."` |
| `issued_at_ms` | 计划基准时刻 | `int64` | 否 | 等于输入 `as_of_ms` | `14400000` |
| `valid_until_ms` | 计划有效期 | `int64` | 否 | 初始 `issued_at_ms + 900_000`；续期取 `max(valid_until_ms, as_of_ms + 300_000)` | `15300000` |
| `renew_count` | 连续续期次数 | `int32` | 否 | `0 <= renew_count <= max_renewals`（默认 `3`） | `0` |
| `status` | 计划状态 | `enum` | 否 | `"DRAFT" \| "ACTIVE" \| "REJECTED" \| "SUPERSEDED" \| "EXPIRED"` | `"ACTIVE"` |
| `engine_mode` | 排程解法模式 | `enum` | 否 | `"default_rule" \| "heuristic" \| "exact" \| "drl" \| "hybrid"` | `"hybrid"` |
| `reject_reason` | 拒收原因 | `enum \| None` | 是 | `status == "REJECTED"` 时必填：`"hard_constraint_violation" \| "dual_view_mismatch" \| "nervousness_hold"` | `null` |

---

## 2. `qtime_audit`（Q-time 窗口审计表 · `qtime_audit.parquet`，`schema/v2`）

- **PK**：`(snapshot_id, plan_id, instance_id)`

| 物理列名 | 中文名 | 类型 | 可空 | 值域 / 精确判定规则 |
|---|---|---|---|---|
| `snapshot_id` / `plan_id` | 断面 / 计划 ID | `id` | 否 | 持久化主键前缀 |
| `instance_id` | 窗口实例 ID | `id` | 否 | 对应 `active_qtimes.instance_id` 或视界内新打开的规则实例 ID |
| `rule_id` / `lot_id` | 规则 / 批次 ID | `id` | 否 | 关联静态规则与批次 |
| `state_at_cut` | 断面时刻状态 | `id` | 否 | `"OPEN_FEASIBLE" \| "OPEN_BREACHED" \| "UPCOMING_IN_HORIZON"` |
| `hard` | 是否硬约束 | `bool` | 否 | `true / false` |
| `deadline_at_ms` | 窗口截止时刻 | `int64` | 否 | 已开窗取 `active_qtimes.deadline_at_ms`；视界内新开窗取 `planned_origin_anchor_ms + limit_ms` |
| `predicted_slack_ms` | 计划预测松弛 | `int64 \| None` | 是 | `deadline_at_ms - planned_target_anchor_ms`；目标步未排入当前视界时为 `null` |
| `status` | 审计判定状态 | `id` | 否 | 按以下互斥顺序判定：<br>• `HELD`：批次在断面时已 `HELD` 或因 `auto_hold` 转挂起；<br>• `BREACHED_AT_CUT`：`state_at_cut == "OPEN_BREACHED"`（触发告警，未 Hold 时仍正常排程）；<br>• `LIVE_AT_HORIZON`：`predicted_slack_ms is None` 且 `deadline_at_ms > as_of_ms + horizon_ms`（自然超出视界，留待后续滚动周期跟踪）；<br>• `VIOLATED_NEW`：`state_at_cut != "OPEN_BREACHED"` 且（`predicted_slack_ms < 0` 或 `predicted_slack_ms is None` 且 `deadline_at_ms <= as_of_ms + horizon_ms`）；<br>• `AT_RISK`：`0 <= predicted_slack_ms < qtime_at_risk_threshold_ms`（默认 `600_000 ms` = 10 min）；<br>• `SAFE`：`predicted_slack_ms >= qtime_at_risk_threshold_ms` |
| `binding_tool_id` | 关键瓶颈机台 | `id \| None` | 是 | 造成该窗口松弛最紧的目标机台 ID |

---

## 3. `unscheduled`（未排入批次清单 · `unscheduled.parquet`，`schema/v2`）

- **PK**：`(snapshot_id, plan_id, lot_id, step_id, pass_count)`

| 物理列名 | 中文名 | 类型 | 可空 | 说明 |
|---|---|---|---|---|
| `snapshot_id` / `plan_id` | 断面 / 计划 ID | `id` | 否 | 持久化主键前缀 |
| `lot_id` / `step_id` / `pass_count` | 批次 / 工序 / 重入次序 | `id` / `id` / `int32` | 否 | 未能排入当前视界的待排工序实例（`pass_count >= 1`） |
| `reason_code` | 未排原因码 | `id` | 否 | `"held_at_cut" \| "qtime_infeasible" \| "wip_cap" \| "no_eligible_tool" \| "unknown_constraint" \| "beyond_horizon"` |
| `blocking_constraint_id` | 阻塞约束编号 | `id \| None` | 是 | 约束表行 id（例如 `"eligibility.qualification"`、`"eligibility.inhibit"`、`"timelag.qtime"`） |
| `detail` | 原因详情 | `utf8` | 否 | 机器与人均可读的解释说明 |

---

## 4. `PlanDiff`（相对上一版计划变动与抖动指标）

变动率严格基于**新旧两版同时待排的公共批次实例交集 $C$** 计算（杜绝队首正常完工离机导致的虚假 100% 变动，与仓库 [freeze.py](../../../../../resilimes/smt/freeze.py) 口径一致），并区分**近期窗口拦截指标**（`nervousness_window_ms`，默认 `4h`）与**全视界观测指标**：

| 字段名 | 中文名 | 类型 | 精确定义与公式 |
|---|---|---|---|
| `compared_near_count` | 近窗公共待排批次数 | `int32` | $\|C_{\text{near}}\|$：上一版与本版同时待排且新/旧任一计划开工落在 `[as_of_ms, as_of_ms + nervousness_window_ms)` 内的公共 `(lot_id, step_id, pass_count)` 集合大小 |
| `tool_change_rate` | 近窗机台改派率 | `float64` | 范围 `[0.0, 1.0]`：`count(old_tool != new_tool for x in C_near) / max(|C_near|, 1)` |
| `kendall_tau` | 近窗相对顺序逆序率 | `float64` | 范围 `[0.0, 1.0]`：按机群汇总公共待排批次相对次序的逆序对数 / 总公共对数（正常队首消耗离机时逆序数为 `0`） |
| `nervousness` | 近期窗口计划变动率（拦截用） | `float64` | 范围 `[0.0, 1.0]`，等于 **`max(tool_change_rate, kendall_tau)`**；无上一版计划或 $\|C_{\text{near}}\| == 0$ 时为 `0.0`。超过 `0.4` 时触发第 4 册变动抑制检查 |
| `full_horizon_nervousness` | 全视界计划变动率（观测用） | `float64` | 同一公式在全 `horizon_ms`（24h–72h）公共交集 $C_{\text{full}}$ 上的取值，仅作观测统计，不用于替换拦截 |
| `moved_lots` | 改派机台批次数 | `int32` | 全视界公共交集中更换了 `target_tool_id` 的批次总数 |
| `physical_second_transport_count` | 物理二次搬送总次数 | `int32` | `lot_plans` 中 `is_physical_second_transport == true` 的条数（反映真实 OHT 返工搬运负荷） |
| `second_transport_by_cause` | 按原因分类的物理二次搬送 | `dict[str, int]` | 按 `second_transport_cause`（`tool_down / pm / qtime_emergency / hot_lot / manual_override / replan` 等）分解计数 |
| `unjustified_retarget_count` | 违规改派冻结项次数 | `int32` | `lot_plans` 中 `is_unjustified_retarget == true` 的条数（通过 `validate_output` 的合法计划必为 `0`） |
| `unfrozen_count` / `new_frozen_count` | 解冻 / 新冻结数 | `int32` | 本轮 8 类合法解冻的 load 数 / 新进入 `FROZEN` 区的 load 数 |
| `objective_value` | 本版外置统一目标分值 | `float64` | 由第 5 册 §3 外置统一评分函数基于 `PlanMetrics` 与 `WeightProfile` 计算（越大越好，跨解法直接可比） |
| `objective_delta` | 目标净改善量 | `float64 \| None` | `objective_value - previous_plan_objective`（无上一版时为 `null`）；相对改善率达 `min_improve`（默认 `>= 2%`）且新 Q-time 违规不增加时允许高变动替换 |
| `override_nervousness` | 是否跳过变动拦截 | `bool` | 硬异常触发（`manual / tool_down / qtime_slack`）或旧版续期达上限强制生效时为 `true` |

---

## 5. `PlanMetrics`（窗口预期 KPI 汇总）

| 字段名 | 类型 | 说明 |
|---|---|---|
| `expected_completed_steps` / `expected_completed_routes` | `int32` | 视界内预计完工工序数 / 整条路线完工批次数 |
| `expected_on_time_lots` / `expected_late_lots` | `int32` | 视界内预计准时 / 逾期完工批次数 |
| `expected_new_qtime_violations` | `int32` | `qtime_audit` 中 `status == "VIOLATED_NEW"` 的计数（硬约束底线要求 `== 0`） |
| `expected_breached_at_cut_count` | `int32` | `qtime_audit` 中 `status == "BREACHED_AT_CUT"` 的计数（用于告警与未 Hold 批次追踪） |
| `expected_setup_count` / `expected_total_setup_ms` | `int32` / `int64` | `tool_nonprod_events` 中 `SETUP` 块数量与总换型毫秒数 |
| `bottleneck_utilization` | `float64` | 瓶颈机群生产时长 / 可用时长（`[0.0, 1.0]`） |
| `avg_batch_fill_ratio` | `float64` | 批处理机台平均满批率（`[0.0, 1.0]`） |

---

## 6. `PlanProvenance`（求解出处与 P5 三档证据）

| 字段名 | 类型 | 可空 | 说明 |
|---|---|---|---|
| `source` | `enum` | 否 | `"rule" \| "solver" \| "rl" \| "fallback"`（与 `resilimes/optimize/explain_bridge.SOURCES` 一致） |
| `evidence_tier` | `enum` | 否 | `"recorded" \| "attributed" \| "unknown"`（与 `resilimes/explain/schema.TIERS` 一致；RL 权重解释固定为 `"unknown"`） |
| `fallback_reason` | `str` | 否 | 正常为 `""`；降级取 `"time_limit" \| "infeasible" \| "unavailable" \| "solver_error" \| "policy_mask_empty" \| "policy_error"` |
| `profile_id` / `profile_hash` | `str` | 否 | 本次使用的 `WeightProfile` 版本与 SHA-256 |
| `policy_checkpoint_hash` | `str \| None` | 是 | `drl` 模式必填（权重文件 SHA-256） |
| `solve_wall_ms` | `int64` | 否 | 实际求解墙钟耗时（毫秒） |
| `solver_status` / `solver_gap` | `str \| None` / `float \| None` | 是 | CP-SAT 返回状态与最优间隙 |
| `binding_constraints` | `list[str]` | 否 | 影响关键决策的约束 ID 与实例 ID 列表 |

---

## 7. `ScheduleFeedback`（P3 与运行控制器上行反馈契约）

由 P3 派工层与重排控制器在每次偏离事件、每次重排完成后及周期心跳时生成，用于触发 `deviation_burst`、Q-time 风险告警以及向 P1 日计划汇总交期缺口：

| 字段名 | 中文名 | 类型 | 可空 | 值域 / 说明 | 示例值 |
|---|---|---|---|---|---|
| `at_ms` | 反馈生成时刻 | `int64` | 否 | 相对 `epoch_utc` 的毫秒时间戳 | `14700000` |
| `active_plan_id` | 当前生效计划 ID | `str \| None` | 是 | 处于 `NO_ACTIVE_PLAN` 时为 `null` | `"20261214004001_000"` |
| `deviations_since_plan` | 自当前计划生效以来的累计偏离数 | `int32` | 否 | `>= 0`，供 KPI 报表统计履约率 | `5` |
| `deviations_since_last_trigger` | 自上次触发以来的增量偏离数 | `int32` | 否 | `>= 0`，超过 `8` 触发 `deviation_burst` 并立即归零（防重排风暴） | `2` |
| `deviation_by_reason` | 9 类偏离原因分布 | `dict[str, int]` | 否 | 键限定为第 4 册 §4.1 的 9 类标准偏离原因码 | `{"not_arrived": 3, "pm": 2}` |
| `qtime_risk_lot_ids` | Q-time 风险 / 已违约告警批次列表 | `tuple[str, ...]` | 否 | 包含 `AT_RISK`、`BREACHED_AT_CUT` 及 `VIOLATED_NEW` 对应批次 ID | `("LOT-1001",)` |
| `tool_group_utils` | 各机群实测利用率 | `dict[str, float]` | 否 | `{tool_group_id: [0.0, 1.0]}`，供 P1 校核产能假设 | `{"Litho_BE_1": 0.91}` |
| `nervousness` | 最近一次生效计划的近窗变动率 | `float64` | 否 | `[0.0, 1.0]`，来自最近一次 `ACTIVE` 的 `PlanDiff.nervousness` | `0.12` |
| `due_shortfall_lots` | 预计交期缺口明细 | `tuple[DueShortfallEntry, ...]` | 否 | 每项 `(lot_id, due_at_ms, est_finish_ms, shortfall_ms)`，记录供 P1 下一次日计划重算使用，不直接篡改当班交期 | `[{"lot_id": "LOT-1045", ...}]` |
