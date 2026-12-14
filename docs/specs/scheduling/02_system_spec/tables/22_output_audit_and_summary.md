# 分表 22 · 排程输出汇总、审计与出处 Schema（`ScheduleOutput` 完整伴随表）

- **所属规格**：`SCHED-SS-v2.2`（契约版本 `scheduling.io/v2`）
- **定位**：与 [14_schedule_events.md](./14_schedule_events.md)（机台视角）和 [15_lot_plans_and_transfers.md](./15_lot_plans_and_transfers.md)（批次视角）共同组成完整的 `ScheduleOutput` 契约，补齐 `PlanMeta`、`qtime_audit`、`unscheduled`、`PlanDiff`、`PlanMetrics`、`PlanProvenance` 与上行 `ScheduleFeedback` 的逐项字段与精确计算公式。

---

## 1. `PlanMeta`（计划头信息 · `output_meta.json`）

| 字段名 | 中文名 | 类型 | 可空 | 值域 / 说明 | 示例值 |
|---|---|---|---|---|---|
| `schema_version` | 契约版本 | `str` | 否 | 固定 `"scheduling.io/v2"` | `"scheduling.io/v2"` |
| `plan_id` | 计划版本号 | `str` | 否 | `YYYYMMDDHHMMSS_mmm` | `"20261214004001_000"` |
| `parent_plan_id` | 上一版生效计划 ID | `str \| None` | 是 | 首版为 `null`，构成计划版本链 | `"20261214003501_000"` |
| `snapshot_id` | 关联断面 ID | `str` | 否 | 与输入 `ScheduleInput.meta.snapshot_id` 相同 | `"20261214004000_000"` |
| `input_hash` | 输入断面哈希 | `str` | 否 | 与输入 `ScheduleInput.meta.input_hash` 相同 | `"sha256:..."` |
| `issued_at_ms` | 计划基准时刻 | `int64` | 否 | 等于输入 `as_of_ms` | `14400000` |
| `valid_until_ms` | 计划有效期 | `int64` | 否 | 初始 `issued_at_ms + 900_000`；续期每次 `+300_000` | `15300000` |
| `renew_count` | 连续续期次数 | `int32` | 否 | `0 <= renew_count <= max_renewals`（默认 `3`） | `0` |
| `status` | 计划状态 | `enum` | 否 | `"DRAFT" \| "ACTIVE" \| "REJECTED" \| "SUPERSEDED" \| "EXPIRED"` | `"ACTIVE"` |
| `engine_mode` | 排程解法模式 | `enum` | 否 | `"default_rule" \| "heuristic" \| "exact" \| "drl" \| "hybrid"` | `"hybrid"` |
| `reject_reason` | 拒收原因 | `enum \| None` | 是 | `status == "REJECTED"` 时必填：`"hard_constraint_violation" \| "dual_view_mismatch" \| "nervousness_hold"` | `null` |

---

## 2. `qtime_audit`（Q-time 窗口审计表 · `qtime_audit.parquet`）

- **PK**：`(snapshot_id, plan_id, instance_id)`

| 物理列名 | 中文名 | 类型 | 可空 | 值域 / 精确判定规则 |
|---|---|---|---|---|
| `instance_id` | 窗口实例 ID | `id` | 否 | 对应 `active_qtimes.instance_id` 或窗口内新打开的规则实例 ID |
| `rule_id` / `lot_id` | 规则 / 批次 ID | `id` | 否 | 关联静态规则与批次 |
| `state_at_cut` | 断面时刻状态 | `id` | 否 | `"OPEN_FEASIBLE" \| "OPEN_BREACHED" \| "UPCOMING_IN_HORIZON"` |
| `hard` | 是否硬约束 | `bool` | 否 | `true / false` |
| `predicted_slack_ms` | 计划预测松弛 | `int64 \| None` | 是 | `deadline_at_ms - planned_target_anchor_ms`；批次未排入窗口时为 `null` |
| `status` | 审计判定状态 | `id` | 否 | • `BREACHED_AT_CUT`：断面时已 `OPEN_BREACHED`<br>• `HELD`：批次因模式 B 转挂起<br>• `VIOLATED_NEW`：`state_at_cut != OPEN_BREACHED` 且 `predicted_slack_ms < 0`<br>• `AT_RISK`：`0 <= predicted_slack_ms < qtime_at_risk_threshold_ms`（默认 `600_000 ms` = 10 min）<br>• `SAFE`：`predicted_slack_ms >= qtime_at_risk_threshold_ms` |
| `binding_tool_id` | 关键瓶颈机台 | `id \| None` | 是 | 造成该窗口松弛最紧的目标机台 ID |

---

## 3. `unscheduled`（未排入批次清单 · `unscheduled.parquet`）

- **PK**：`(snapshot_id, plan_id, lot_id, step_id)`

| 物理列名 | 中文名 | 类型 | 可空 | 说明 |
|---|---|---|---|---|
| `lot_id` / `step_id` | 批次 / 工序 ID | `id` | 否 | 未能排入当前视界的待排工序 |
| `reason_code` | 未排原因码 | `id` | 否 | `"held_at_cut" \| "qtime_infeasible" \| "wip_cap" \| "no_eligible_tool" \| "unknown_constraint" \| "beyond_horizon"` |
| `blocking_constraint_id` | 阻塞约束编号 | `id \| None` | 是 | 对应 `CONSTRAINT_SEMANTICS.md` 的 `C01–C33`（如 `"C09"`, `"C15"`, `"C28"`） |
| `detail` | 原因详情 | `utf8` | 否 | 机器与人均可读的解释说明 |

---

## 4. `PlanDiff`（相对上一版计划变动与抖动指标）

| 字段名 | 中文名 | 类型 | 精确定义与公式 |
|---|---|---|---|
| `nervousness` | 计划变动率 | `float64` | 范围 `[0.0, 1.0]`。取上一版与本版 `tool_schedules` 中共同活跃机台队列的批次集合 `U`：`changed / max(|U|, 1)`，其中若某批次在新旧两版中的 `(tool_id, queue_rank)` 任一变化（含新增/移出）则计为 `changed`。 |
| `moved_lots` | 改派/改序批次数 | `int32` | 相对上一版更换了 `target_tool_id` 或队内顺序的批次总数 |
| `second_transport_count` | 二次搬送次数 | `int32` | `lot_plans` 中 `counts_as_second_transport == true` 的条数 |
| `unfrozen_count` / `new_frozen_count` | 解冻 / 新冻结数 | `int32` | 本轮 8 类合法解冻的 load 数 / 新进入 `FROZEN` 区的 load 数 |
| `objective_value` | 本版目标分值 | `float64` | 越大越好，按当前 `WeightProfile` 计算 |
| `objective_delta` | 目标净改善量 | `float64 \| None` | `objective_value - previous_plan_objective`（无上一版时为 `null`） |
| `override_nervousness` | 是否跳过变动拦截 | `bool` | 硬异常触发或旧版续期达上限强制生效时为 `true` |

---

## 5. `PlanMetrics`（窗口预期 KPI 汇总）

| 字段名 | 类型 | 说明 |
|---|---|---|
| `expected_completed_steps` / `expected_completed_routes` | `int32` | 视界内预计完工工序数 / 整条路线完工批次数 |
| `expected_on_time_lots` / `expected_late_lots` | `int32` | 视界内预计准时 / 逾期完工批次数 |
| `expected_new_qtime_violations` | `int32` | `qtime_audit` 中 `status == "VIOLATED_NEW"` 的计数（硬护栏要求 `== 0`） |
| `expected_setup_count` / `expected_total_setup_ms` | `int32` / `int64` | `tool_nonprod_events` 中 `SETUP` 块数量与总换型毫秒数 |
| `bottleneck_utilization` | `float64` | 瓶颈机群生产时长 / 可用时长（`[0.0, 1.0]`） |
| `avg_batch_fill_ratio` | `float64` | 批处理机台平均满批率（`[0.0, 1.0]`） |

---

## 6. `PlanProvenance`（求解出处与 P5 三档证据）

| 字段名 | 类型 | 可空 | 说明 |
|---|---|---|---|
| `source` | `enum` | 否 | `"rule" \| "solver" \| "policy" \| "fallback"` |
| `evidence_tier` | `enum` | 否 | 对齐 `resilimes/explain/schema.py`：`"recorded" \| "attributed" \| "unknown"` |
| `fallback_reason` | `str` | 否 | 正常为 `""`；降级取 `"time_limit" \| "infeasible" \| "unavailable" \| "solver_error" \| "policy_mask_empty" \| "policy_error"` |
| `profile_id` / `profile_hash` | `str` | 否 | 本次使用的 `WeightProfile` 版本与 SHA-256 |
| `policy_checkpoint_hash` | `str \| None` | 是 | `drl` 模式必填（权重文件 SHA-256） |
| `solve_wall_ms` | `int64` | 否 | 实际求解墙钟耗时（毫秒） |
| `solver_status` / `solver_gap` | `str \| None` / `float \| None` | 是 | CP-SAT 返回状态与最优间隙 |
| `binding_constraints` | `list[str]` | 否 | 影响关键决策的约束 ID 与实例 ID 列表 |
