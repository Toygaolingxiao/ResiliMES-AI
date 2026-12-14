# 第 3 册 · 约束与三值可行性式样（Constraints & Feasibility）

- **所属规格**：`SCHED-SS-v2.2` / 第 3 册（契约版本 `scheduling.io/v2`）
- **覆盖要件**：`REQ-C-01~10`、`REQ-E-01`、`REQ-NF-03`
- **唯一编号与语义基准**：[CONSTRAINT_SEMANTICS.md](../../../design/CONSTRAINT_SEMANTICS.md)（33 类约束与 7 条公共契约；本文所有 `C01–C33` 编号均经自动测试逐条核对）

---

## 1. 统一三值可行性接口（One Feasibility API）

所有消费者——规则派工、启发式构造、CP-SAT 建模、DRL 动作掩码与独立输出校验器——必须通过同一套语义接口判定候选动作是否可行，严禁各写一套边界规则。

```text
FeasibilityVerdict = "allowed" | "denied" | "unknown"

check_candidate(action: CandidateAction, state: ConstraintState) -> FeasibilityResult:
    verdict: FeasibilityVerdict
    constraint_id: str | null       # denied/unknown 时的首个阻塞约束 ID（如 "C01", "C04", "C28"）
    instance_id: str | null         # 重复约束实例 ID（如具体 Q-time 窗口或 PM 周期 ID）
    expected: str | null            # 约束要求（用于审计与 P5 解释）
    actual: str | null              # 实际观测值
```

**生产执行规则**：
1. `allowed`：允许排入或执行。
2. `denied`：禁止排入或执行；CP-SAT 不建立该变量/置 0，DRL 动作掩码置 `False`。
3. `unknown`（主数据或关键状态缺失）：**生产排程与派工一律按 `denied` 处理，绝不静默放行**；同时写入 `diagnostics.unknown_feasibility_count` 与 `unscheduled(reason_code="unknown_constraint")`，与真实业务违规分开统计。

---

## 2. v1 10 类核心约束的精确边界与等号规则

每类约束均严格对应 `CONSTRAINT_SEMANTICS.md` 的标准编号与定义，并明确半开区间、等号边界与 `unknown` 条件：

| 要件 | 约束名称 | 对应 `CONSTRAINT_SEMANTICS.md` 编号 | 精确判定公式与等号边界 | 判 `unknown` 的条件（严格不默认放行） |
|---|---|---|---|---|
| `REQ-C-01` | **设备 E10 与并行占用** | `C10`（Excluded equipment）、`C23`（Parallel processing capacity） | 机台 `e10_state ∈ {PRD, SBY}` 且非排除端口；同一机台同时运行数 `<= max_parallel_count`（默认 `1`）；`starts_at_ms >= free_at_ms`；`[starts_at_ms, ends_at_ms)` 与任一 `unavailable_windows` 交集为空（端点相等不重叠）；`IN_PROCESS` 不可抢占。 | `e10_state` 或 `max_parallel_count` 缺失。 |
| `REQ-C-02` | **工序先后、放行与搬送** | `C18`（Lot release time）、`C26`（Process order and skip）、`C30`（Rework return） | `starts_at_ms >= max(as_of_ms, earliest_ready_at_ms)`；后道工序 `next.starts_at_ms >= prev.ends_at_ms + transfer_ms`（等号通过）；抽检跳步按确定性规则标 `SKIPPED`。 | 前序完工时刻、放行时间或搬送路径缺失。 |
| `REQ-C-03` | **冻结区遵守与人工覆盖** | `C17`（WIP freeze / designated occupancy） | `carry_over.frozen_loads` 中的 load 保持原 `tool_id` 与相对顺序；仅在 `unfrozen_events`（8 类合法原因，含 `manual_override` 外部人工有效指令优先覆盖并记录冲突证据）中出现的允许重排；未冻结批次仅在满足 `hot_insert` / `qtime_insert` 时允许插队。 | 冻结/指定记录缺少目标机台或有效期定义。 |
| `REQ-C-04` | **Q-time 三态、四锚点与嵌套** | `C28`（Q-time zone） | 支持 4 种计时锚点（`END_TO_START / END_TO_END / START_TO_START / START_TO_END`）及链式+嵌套并存（如 `1→2`、`2→3` 与父窗 `1→3` 各自独立带 `instance_id` 计时）：<br>• `OPEN_FEASIBLE`（`hard=true`）：`target_anchor_ms <= deadline_at_ms`（等号通过）；<br>• 未来未开窗口（查 `qtime_zones` 缓存）：`target_anchor_ms - origin_anchor_ms <= limit_ms`（等号通过），且链入口满足 `chain_in_wip[chain_id] + 1 <= release_caps[chain_id]`；<br>• `OPEN_BREACHED`：不进精确求解硬约束，按 `breached_qtime_mode` 走软罚或自动转 `HELD`。 | 窗口存在但 `limit_ms`、`anchor_mode` 或 `opened_at_ms`（已开窗时）缺失。 |
| `REQ-C-05` | **PM 日历不跨越** | `C19`（Planned maintenance window） | 任意生产或换型事件的 `[starts_at_ms, ends_at_ms)` 不得与 `kind == "pm"` 的窗口重叠；`ends_at_ms == pm.starts_at_ms` 或 `starts_at_ms == pm.ends_at_ms` 均通过。 | PM 窗口缺少起止时间。 |
| `REQ-C-06` | **机台资格、禁用、气体与号机记忆** | `C04`（Equipment memory / dedication）、`C09`（Equipment capability）、`C14`（Gas / consumable match）、`C15`（Multi-dimensional inhibit） | 同时满足：`tool_recipe_capability` 合格未过期、未命中 `inhibit_rules`（或在 `inhibit_exceptions` 豁免）、满足 `remembered_tools` 号机记忆、且 `required_gas_ids`（为 `[]` 表示无需气体；为 `None` 判 `unknown`）全部被机台 `process_gas_capability` 覆盖。 | 资格表缺失该 recipe、`required_gas_ids is None` 或用气机台缺失气体配置。 |
| `REQ-C-07` | **顺序相关换型与间隔** | `C16`（Setup and interval） | 同 recipe 换型为 `0 ms`；不同 recipe 时严格查 `setup_times`（按机台→机群→目标 recipe 顺序），生成独立 `SETUP` 块置于 `tool_nonprod_events`；若完全缺边则判 **`unknown`**（SMT2020 等基准由上游适配器补全完整边表，引擎绝不静默默认放行）。 | `setup_times` 缺失对应换型边或工时矩阵缺记录。 |
| `REQ-C-08` | **炉管合批** | `C01`（Batch size） | 组内所有批次 `logical_recipe_id` 相同；`len(lot_ids) <= max_batch_lots` 且 `sum(wafer_count) <= max_batch_wafers`（等号通过）；`len(lot_ids) >= batch_min_lots`（超时开炉标 `min_not_met` 允许）；`starts_at_ms >= max(lot.earliest_ready_at_ms)`。 | `max_batch_lots`、`max_batch_wafers` 或任一批次 `wafer_count` 缺失。 |
| `REQ-C-09` | **辅助资源 / 光罩互斥** | `C29`（Reticle / auxiliary resource） | 同一物理 `aux_resource_id` 的占用半开区间 `[starts_at_ms, ends_at_ms)` 全厂互斥；跨机台换装须满足 `next.starts_at_ms >= prev.ends_at_ms + mount_ms`（同机连续使用不计 `mount_ms`）。 | 需要 `aux_resource_group_id` 但无对应资源主数据。 |
| `REQ-C-10` | **路径级搬送能力与禁行** | `C27`（Prohibited transfer route）、`C33`（Transfer capacity and completion） | 任意跨位置 `TRANSFER` 段对应的 `(from_location_id, to_location_id)` 不得命中 `is_prohibited == true`；同一路径同时重叠的 `TRANSFER` 半开区间数 `<= capacity_limit`（等号通过；`capacity_limit` 为 `null` 表示明确不限并发）。 | 跨位置移动但 `transfer_routes` 缺失该路径定义（SMT2020 等基准由上游适配器按区规则补全完整路径表，引擎绝不静默默认放行）。 |

---

## 2.1 `Tube / Chamber` 与 `Load Port` 的排程层级分工

- **`Tube / Chamber`（`unit_id`）归 P2 排程层决策**：凡可独立换型、独立 PM、独立供气或独立单腔禁用的炉管/腔体，在 P2 求解器内部作为独立资源槽位 `(tool_id, unit_id)` 排程，并在输出事件中明确写入 `unit_id`。内部机械手串行联动、不可独立派工的微腔体合并在 `tool_id` 级处理。
- **`Load Port`（`port_id`）分层管控**：P2 排程层不提前几小时写死 `LP1` 还是 `LP2`，只校验两项硬条件——① 目标机台至少存在 1 个可用且兼容 `carrier_type / sub_lot_type` 的进料端口（否则判 `denied`）；② 机台 `FROZEN` 区提前叫料 FOUP 数不超过可用进料端口数。具体 `port_id` 指派与 `RESERVED` 锁定由 P3 实时派工 / MCS 在下发搬送指令瞬间根据 `ToolStateCut.port_states[]` 完成。

---

## 3. 与 33 类 Fab 约束（PR #208）的演进映射

- **v1 已覆盖（10 类对应 16 个语义条目）**：`C01`、`C04`、`C09`、`C10`、`C14`、`C15`、`C16`、`C17`、`C18`、`C19`、`C23`、`C26`、`C27`、`C28`、`C29`、`C30`、`C33`（注：含 `C17` 冻结、`C18` 放行、`C30` 返工，合计 17 个语义条目）。
- **v1.1 / v2 渐进启用（其余 16 个语义条目）**：`C02`（Bonding）、`C03`（Branch return）、`C05`（Conditioning dummy）、`C06`（Recipe compatibility）、`C07`（Special instruction）、`C08`（Cumulative maintenance）、`C11`（Excluded lots）、`C12`（Flow/fab/MES restriction）、`C13`（Hold and release 定时释放扩展）、`C20`（Upstream priority instruction）、`C21`（Non-working calendar）、`C22`（Online alarm block）、`C24`（Upstream location instruction）、`C25`（Pilot segment block）、`C31`（MES equipment candidate set）、`C32`（Tact / process duration 事后核对）。启用时均注册进同一 `ConstraintRegistry`，不改契约骨架。
