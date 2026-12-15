# 分表 23 · 上一版排程结果继承与上游目标输入（`carry_over` & `targets`）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束编号 C01–C33 与 `docs/design/CONSTRAINT_SEMANTICS.md`（33 类约束语义，#208）一致。本文件是契约层规格，不表示引擎已逐类实现 33 类约束，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **所属规格**：`SCHED-SS-v2.3`（契约版本 `scheduling.io/v2`）
- **定位**：明确规定**本轮 `ScheduleInput` 如何读取上一版 `ScheduleOutput`**，以及 P1 `PlanningBaseline` 缓存引用、P4 `PriorityView`、外部人工指令与规则冲突记录的逐项字段定义。

---

## 1. 上一版排程结果如何进入本轮 `ScheduleInput`（`carry_over`）

每次滚动重排不是从零开始，而是由 `CutBuilder` 读取上一版 `ACTIVE` 的 `ScheduleOutput`（即其 `PlanMeta`、`schedule_events` 与 `lot_plans`），经第 1 册第 4 步核验后生成 `ScheduleInput.carry_over`：

### 1.1 上版头信息引用（`PreviousPlanRef`）
| 字段名 | 中文名 | 类型 | 可空 | 说明 |
|---|---|---|---|---|
| `previous_plan_id` | 上一版计划 ID | `str \| None` | 是 | 首轮冷启动无上版时为 `null` |
| `previous_issued_at_ms` | 上一版基准时刻 | `int64 \| None` | 是 | 用于计算距上次重排间隔 |
| `previous_valid_until_ms` | 上一版有效期 | `int64 \| None` | 是 | 新版被拒时供保底续期 `max(previous_valid_until_ms, as_of_ms + 300_000)` 使用 |
| `previous_renew_count` | 上一版已续期次数 | `int32` | 否 | 默认 `0`，决定是否已达 `max_renewals=3` 上限 |
| `previous_plan_objective` | 上一版外置统一评分 | `float64 \| None` | 是 | 与本版 `objective_value` 做差计算 `objective_delta` 与相对改善率 |

### 1.2 继承的冻结负荷表（`carry_over.frozen_loads[]`）
来源于上一版 `ScheduleOutput` 中 `schedule_flag == "FROZEN"` 且本轮**尚未开工、尚未完工、且未触发 8 类解冻条件**的作业：

| 字段名 | 中文名 | 类型 | 可空 | 说明 |
|---|---|---|---|---|
| `load_id` | 原冻结 Load ID | `str` | 否 | 沿用上一版 `load_id` |
| `tool_id` / `unit_id` | 锁定机台 / 腔体 | `str` / `str \| None` | 否/是 | 本轮排程器须保持归属不变 |
| `lot_members` | 锁定批次成员列表 | `tuple[LoadLotMember, ...]` | 否 | 每项含 `{lot_id, step_id, sequence, pass_count}`（`pass_count >= 1`），单片长度 1，合批 `>= 2`，原生支持同 recipe 跨产品/跨工序冻结合批 |
| `lot_ids` | 锁定批次 ID 列表 | `tuple[str, ...]` | 否 | 与 `[m.lot_id for m in lot_members]` 严格同序一致 |
| `logical_recipe_id` | 锁定逻辑 Recipe | `str` | 否 | 用于核对资格与换型 |
| `prev_starts_at_ms` | 上一版计划开工时刻 | `int64` | 否 | 供冻结区顺序保持与延迟追踪 |

### 1.3 本轮显式解冻明细（`carry_over.unfrozen_events[]`）
上一版 `FROZEN` 负荷中，因现场变化或人工覆盖而被本轮 `CutBuilder` 合法解冻的记录（用于区分合法物理二次搬送与违规改派，并供 P5 解释）：

| 字段名 | 中文名 | 类型 | 可空 | 说明 |
|---|---|---|---|---|
| `load_id` / `tool_id` | 原冻结 Load / 机台 | `str` | 否 | 被解冻的旧承诺 |
| `lot_ids` | 受影响批次列表 | `tuple[str, ...]` | 否 | — |
| `reason` | 8 类解冻原因码 | `enum` | 否 | `"tool_down" \| "pm" \| "qtime_emergency" \| "hot_lot" \| "hold" \| "eligibility" \| "manual_override" \| "other"` |
| `detail` | 原因详情 | `str` | 否 | 具体触发事实（如机台故障时间或覆盖指令 ID） |

### 1.4 上一版机台队列与批次锁定快照（供算 `nervousness` 与二次搬送）
- `previous_tool_queues: dict[tool_id, tuple[tuple[str, str, int, int], ...]]`：来源于上一版 `schedule_events` 按 `(tool_id, starts_at_ms)` 排出的待排实例序列 `(lot_id, step_id, pass_count, prev_starts_at_ms)`，用于第 22 分表 §4 计算近期窗口（`nervousness_window_ms`）与全视界的公共交集变动率。
- `previous_locked_lot_targets: dict[tuple[str, str, int], str]`：键为 `(lot_id, step_id, pass_count)`、值为 `tool_id`，来源于上一版 `lot_plans` 中 `commitment == "LOCKED"` 的目标机台映射，用于精确判定本轮的 `retargeted_from_tool_id`、`is_physical_second_transport` 与 `is_unjustified_retarget`。

---

## 2. 上游目标与冲突裁决输入（`ScheduleInput.targets`）

为守住 `CutBuilder < 100 ms` 性能上限，**全路线 300–580 步的 `step_due` 留在按天刷新的只读 `PlanningBaseline` 缓存中（通过 `planning_baseline_hash` 引用），严禁在每 5 分钟断面重复拷贝全路线字典**。

| 字段 / 子表 | 类型 | 可空 | 说明 |
|---|---|---|---|
| `planning_baseline_hash` | `str \| None` | 是 | P1 `PlanningBaseline.content_hash`（指向按天刷新的只读基线缓存）；整份缺失记 `WARN_CUT_BASELINE_ABSENT` |
| `priority_view_hash` | `str \| None` | 是 | P4 `PriorityView.content_hash`；整份缺失记 `WARN_CUT_PRIORITY_ABSENT` |
| `lot_priorities[]` | `tuple[LotPriorityEntry, ...]` | 否 | 每批次仅含轻量字段：`(lot_id, band, urgency_key[], current_step_due_ms\|None, current_latest_start_ms\|None, near_step_dues_ms: dict[step_id, int]（最多近 3 步）, source ∈ {"priority_view","fallback_lot_attr"}, has_manual_override, override_expires_at_ms\|None)` |
| `active_instructions[]` | `tuple[ActiveInstruction, ...]` | 否 | 通过硬资格核验的有效人工指定/预约（`instruction_id, lot_id, step_id, designated_tool_id, designated_recipe_id, valid_until_ms`） |
| `rule_conflicts[]` | `tuple[RuleConflictRecord, ...]` | 否 | 遵循 `CONSTRAINT_SEMANTICS.md` 规则 6：记录冲突时 `(entity_id, winning_rule_id, suppressed_rule_id, reason)`（如人工指定胜出压制旧自动冻结） |
| `release_caps` | `dict[str, int]` | 否 | 按产品或 Q-time `chain_id` 的本窗口入口在制上限 |
| `weight_profile_id` / `weight_profile_hash` | `str` | 否 | 版本化多目标权重配置 ID 与 SHA-256 |

### 2.1 与仓库现有 `PlanningBaseline` & `PriorityView` 代码的精确适配规则

1. **适配 `resilimes/planning/baseline.py`（`PlanningBaseline` / `LotBaseline`）**：
   - `LotBaseline.steps: tuple[int, ...]` 为 0-based 整数步号、`step_due: tuple[float, ...]` 为浮点秒，`CutBuilder` 按 `route_steps` 将整数步号映射为 `step_id`，并将 `round(step_due_s * 1000)` 转为 `int64` 毫秒写入只读基线缓存；
   - 因现有 `LotBaseline` 不含 `latest_start` 字段，`current_latest_start_ms` 在断面阶段按 `current_step_due_ms - standard_tact_ms` 确定性派生（不修改现有 `PlanningBaseline` 契约与既有测试）。
2. **适配 `resilimes/priority/view.py`（`PriorityView` / `LotPriorityView`）**：
   - `LotPriorityView.band`、`urgency_key` 直接映射；`expires_at: float | None`（浮点秒）换算为 `override_expires_at_ms = round(expires_at * 1000)`；若 `as_of_ms >= override_expires_at_ms` 则按 `WARN_CUT_OVERRIDE_EXPIRED` 失效回退至 `baseline_band / baseline_rank`。
