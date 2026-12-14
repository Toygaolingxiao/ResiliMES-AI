# 分表 23 · 上一版排程结果承接与上游目标输入（`carry_over` & `targets`）

- **所属规格**：`SCHED-SS-v2.2`（契约版本 `scheduling.io/v2`）
- **定位**：明确回答**“本轮 `ScheduleInput` 如何吃进上一版 `ScheduleOutput`”**，以及 P1 计划基线、P4 优先度视图、外部人工指令与规则冲突记录的逐项字段定义。

---

## 1. 上一版排程结果如何进入本轮 `ScheduleInput`（`carry_over`）

每次滚动重排不是从零开始，而是由 `CutBuilder` 读取上一版 `ACTIVE` 的 `ScheduleOutput`（即其 `PlanMeta`、`schedule_events` 与 `lot_plans`），经第 1 册第 4 步核验后生成 `ScheduleInput.carry_over`：

### 1.1 上版头信息引用（`PreviousPlanRef`）
| 字段名 | 中文名 | 类型 | 可空 | 说明 |
|---|---|---|---|---|
| `previous_plan_id` | 上一版计划 ID | `str \| None` | 是 | 首轮冷启动无上版时为 `null` |
| `previous_issued_at_ms` | 上一版基准时刻 | `int64 \| None` | 是 | 用于计算距上次重排间隔 |
| `previous_valid_until_ms` | 上一版有效期 | `int64 \| None` | 是 | 新版被拒时供自动续期计算 |
| `previous_renew_count` | 上一版已续期次数 | `int32` | 否 | 默认 `0`，决定是否已达 `max_renewals=3` 上限 |
| `previous_plan_objective` | 上一版目标分值 | `float64 \| None` | 是 | 与本版 `objective_value` 做差求 `objective_delta` |

### 1.2 继承的冻结负荷表（`carry_over.frozen_loads[]`）
来源于上一版 `ScheduleOutput` 中 `schedule_flag == "FROZEN"` 且本轮**尚未开工、尚未完工、且未触发 8 类解冻条件**的作业：

| 字段名 | 中文名 | 类型 | 可空 | 说明 |
|---|---|---|---|---|
| `load_id` | 原冻结 Load ID | `str` | 否 | 沿用上一版 `load_id` |
| `tool_id` / `unit_id` | 锁定机台 / 腔体 | `str` / `str \| None` | 否/是 | 本轮排程器须保持归属不变 |
| `lot_ids` | 锁定批次列表 | `tuple[str, ...]` | 否 | 单片长度 1，合批 `>= 2` |
| `step_id` | 锁定工序 ID | `str` | 否 | 对应 `route_steps.step_id` |
| `logical_recipe_id` | 锁定逻辑 Recipe | `str` | 否 | 用于核对资格与换型 |
| `prev_starts_at_ms` | 上一版计划开工时刻 | `int64` | 否 | 供冻结区顺序保持与延迟追踪 |

### 1.3 本轮显式解冻明细（`carry_over.unfrozen_events[]`）
上一版 `FROZEN` 负荷中，因现场变化或人工覆盖而被本轮 `CutBuilder` 合法解冻的记录（用于免计二次搬送与 P5 解释）：

| 字段名 | 中文名 | 类型 | 可空 | 说明 |
|---|---|---|---|---|
| `load_id` / `tool_id` | 原冻结 Load / 机台 | `str` | 否 | 被解冻的旧承诺 |
| `lot_ids` | 受影响批次列表 | `tuple[str, ...]` | 否 | — |
| `reason` | 8 类解冻原因码 | `enum` | 否 | `"tool_down" \| "pm" \| "qtime_emergency" \| "hot_lot" \| "hold" \| "eligibility" \| "manual_override" \| "other"` |
| `detail` | 原因详情 | `str` | 否 | 具体触发事实（如机台故障时间或覆盖指令 ID） |

### 1.4 上一版机台队列与批次锁定快照（供算 `nervousness` 与二次搬送）
- `previous_tool_queues: dict[tool_id, tuple[lot_id, ...]]`：来源于上一版 `schedule_events` 按 `(tool_id, starts_at)` 排出的批次序列，用于计算 `PlanDiff.nervousness`。
- `previous_locked_lot_targets: dict[(lot_id, step_id), tool_id]`：来源于上一版 `lot_plans` 中 `commitment == "LOCKED"` 的目标机台映射，用于精确判定本轮的 `retargeted_from_tool_id` 与 `counts_as_second_transport`。

---

## 2. 上游目标与冲突裁决输入（`ScheduleInput.targets`）

| 字段 / 子表 | 类型 | 可空 | 说明 |
|---|---|---|---|
| `planning_baseline_hash` | `str \| None` | 是 | P1 `PlanningBaseline.content_hash`；缺失记 `WARN_CUT_BASELINE_ABSENT` |
| `priority_view_hash` | `str \| None` | 是 | P4 `PriorityView.content_hash`；缺失记 `WARN_CUT_PRIORITY_MISSING_LOT` |
| `lot_priorities[]` | `tuple[LotPriorityEntry, ...]` | 否 | 每批次 `(lot_id, band, urgency_key[], step_dues: dict[step_id, int], source ∈ {"priority_view","fallback_lot_attr"}, has_manual_override, override_expires_at_ms\|None)` |
| `active_instructions[]` | `tuple[ActiveInstruction, ...]` | 否 | 通过硬资格核验的有效人工指定/预约（`instruction_id, lot_id, step_id, designated_tool_id, designated_recipe_id, valid_until_ms`） |
| `rule_conflicts[]` | `tuple[RuleConflictRecord, ...]` | 否 | 遵循 `CONSTRAINT_SEMANTICS.md` 规则 6：记录冲突时 `(entity_id, winning_rule_id, suppressed_rule_id, reason)`（如人工指定胜出压制旧自动冻结） |
| `release_caps` | `dict[str, int]` | 否 | 按产品或 Q-time `chain_id` 的本窗口入口在制上限 |
| `weight_profile_id` / `weight_profile_hash` | `str` | 否 | 版本化多目标权重配置 ID 与 SHA-256 |
