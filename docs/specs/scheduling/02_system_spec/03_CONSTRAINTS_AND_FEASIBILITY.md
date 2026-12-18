# 第 3 册 · 约束与三值可行性式样（Constraints & Feasibility）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **所属规格**：`SCHED-SS-v2.3` / 第 3 册（契约版本 `scheduling.io/v2`）
- **覆盖要件**：`REQ-C-01~10`、`REQ-E-01`、`REQ-NF-03`
- **语义基准**：[CONSTRAINT_MECHANISMS.md](../../../design/CONSTRAINT_MECHANISMS.md)（12 机制 + 约束表；旧 33 类编号只作 legacy 追溯，映射见该文 §6.1）

---

## 1. 统一三值可行性接口（One Feasibility API）

所有消费者（规则派工、启发式构造、CP-SAT 建模、DRL 动作掩码与独立输出校验器）必须通过同一套语义接口判定候选动作是否可行，严禁各写一套边界规则。

```text
FeasibilityVerdict = "allowed" | "denied" | "unknown"

check_candidate(action: CandidateAction, state: ConstraintState) -> FeasibilityResult:
    verdict: FeasibilityVerdict
    constraint_id: str | null       # denied/unknown 时的首个阻塞约束 ID（如 "batch.lot_limit", "dedication.linked_steps", "timelag.qtime"）
    instance_id: str | null         # 重复约束实例 ID（如具体 Q-time 窗口或 PM 周期 ID）
    expected: str | null            # 约束要求（用于审计与 P5 解释）
    actual: str | null              # 实际观测值
```

**生产执行规则**：
1. `allowed`：允许排入或执行。
2. `denied`：禁止排入或执行；CP-SAT 不建立该变量/置 0，DRL 动作掩码置 `False`。
3. `unknown`（主数据或关键状态缺失）：**生产排程与派工一律按 `denied` 处理，绝不静默放行**；同时写入 `diagnostics.unknown_feasibility_count` 与 `unscheduled(reason_code="unknown_constraint")`，与真实业务违规分开统计。

---

## 2. v1 10 类核心约束的精确边界、等号与时态语义

每行约束均严格对应 `CONSTRAINT_MECHANISMS.md` 的机制与约束表行定义，并明确半开区间、时态语义（`start-only` / `interval` / `deadline` / `cumulative`）、等号边界与 `unknown` 条件：

| 要件 | 约束名称 | 对应机制与约束表行 | 时态语义 | 精确判定公式与等号边界 | 判 `unknown` 的条件（严格不默认放行） |
|---|---|---|---|---|---|
| `REQ-C-01` | **设备 E10、多腔并行与端口容量** | M01 `eligibility.tool_mode`（Excluded equipment）、M04 `capacity.parallel_batch`（Parallel processing capacity） | `interval` + `cumulative` | 机台 `e10_state ∈ {PRD, SBY}` 且通过 `tool_ports` 排除聚合规则（§2.1）；单腔 `(tool_id, unit_id)` 并发数 `<= 1`，整机 `tool_id` 同时运行 Load 数 `<= max_parallel_count`（默认 `1`）；`starts_at_ms >= free_at_ms`；`[starts_at_ms, ends_at_ms)` 与任一 `unavailable_windows` 交集为空；`IN_PROCESS` 不可抢占；冻结区 FOUP 数 `<= 可用进料口数 + internal_carrier_buffer_capacity`。 | `e10_state`、`max_parallel_count`、端口模式或聚合规则缺失。 |
| `REQ-C-02` | **工序先后、放行、定时解挂与搬送** | M02 `window.hold`（Hold and release）、M02 `window.release`（Lot release time）、M03 `route.order_skip`（Process order and skip）、M03 `route.rework_return`（Rework return） | `start-only` + `interval` | `starts_at_ms >= max(as_of_ms, earliest_ready_at_ms)`（含 `release_at_ms` 与视界内 `hold_release_at_ms`，等号通过；`hold_release_at_ms` 为空或 `>= as_of_ms + horizon_ms` 的 `HELD` 批次按 `EXCL_CUT_HELD` 移出可排）；后道工序 `next.starts_at_ms >= prev.ends_at_ms + transfer_ms`（等号通过）；抽检跳步按确定性规则标 `SKIPPED`；返工遵循 `rework_rules` 入口/返回栈帧并用 `pass_count` 区分重入实例。 | 前序完工时刻、放行时间、返工规则或搬送路径缺失。 |
| `REQ-C-03` | **冻结区遵守与人工覆盖** | 数据层初始条件（冻结占用，不进约束表）（WIP freeze / designated occupancy） | `interval` | `carry_over.frozen_loads` 中的 load 保持原 `tool_id` 与相对顺序；仅在 `unfrozen_events`（8 类合法原因，含 `manual_override` 外部人工有效指令优先覆盖并记录冲突证据）中出现的允许重排；未冻结批次仅在满足 `hot_insert` / `qtime_insert` 时允许插队。 | 冻结/指定记录缺少目标机台或有效期定义。 |
| `REQ-C-04` | **Q-time 三态、四锚点、嵌套与告警** | M09 `timelag.qtime`（Q-time zone） | `deadline` | 支持 4 种计时锚点（`END_TO_START / END_TO_END / START_TO_START / START_TO_END`）及链式+嵌套并存（每条规则独立带 `instance_id` 计时）：<br>• `OPEN_FEASIBLE`（`hard=true`）：`target_anchor_ms <= deadline_at_ms`（等号通过）；<br>• 未来未开窗口（查 `qtime_zones` 缓存）：`target_anchor_ms - origin_anchor_ms <= limit_ms`（等号通过，CP-SAT 用 `int64` 毫秒直建），且链入口满足 `chain_in_wip[chain_id] + 1 <= release_caps[chain_id]`；<br>• `OPEN_BREACHED`（详见 §2.2）：任意硬窗违约触发告警 `WARN_CUT_QTIME_BREACHED`；未被 Hold 时仍作为排程对象，优先级严格低于所有 `OPEN_FEASIBLE` 硬窗口、高于普通批次；同批次未违约子窗仍保持硬约束。 | 窗口存在但 `limit_ms`、`anchor_mode` 或 `opened_at_ms`（已开窗时）缺失。 |
| `REQ-C-05` | **PM 日历不跨越** | M02 `window.planned_pm`（Planned maintenance window） | `interval` 或 `start-only` | 按 `maintenance_windows.semantics_flag` 判定：<br>• `no_overlap_window`（默认）：生产/换型 `[starts_at_ms, ends_at_ms)` 与 `kind == "pm"` 窗口交集为空，`ends_at_ms == pm.starts_at_ms` 或 `starts_at_ms == pm.ends_at_ms` 均通过；<br>• `no_start_in_window`：仅禁止 `starts_at_ms ∈ [pm.starts_at_ms, pm.ends_at_ms)`，`starts_at_ms == pm.ends_at_ms` 通过。 | PM 窗口缺少起止时间或 `semantics_flag`。 |
| `REQ-C-06` | **机台资格、禁用、气体与号机记忆** | M07 `dedication.linked_steps`（Equipment memory / dedication）、M01 `eligibility.qualification`（Equipment capability）、M05 `tool_state.consumable`（Gas / consumable match）、M01 `eligibility.inhibit`（Multi-dimensional inhibit） | **`start-only`**（以 `starts_at_ms` 判定资格/禁用有效期） | 同时满足：`tool_recipe_capability`（含 `unit_id`）合格且 `starts_at_ms < qualification_expires_at`；未命中 `inhibit_rules`（按 `rule_type` 精确匹配 8 种键型与 `sub_lot_type`，并在 `[effective_from, effective_until)` 内；命中但在 `inhibit_exceptions` 豁免则放行）；满足 `remembered_tools` 号机记忆，**例外改绑（re-pin）**：当记忆机台处于 `UDT / ENG / NST` 或停机不可用时长超过 `repin_down_threshold_ms`（默认 `0 ms`，即停机即允许改绑，与 `resilimes/smt/simulate.py` 一致）时，同 `tool_group_id` 下通过资格与禁用校验的可用兄弟机台判 `allowed`，排入后更新后续步骤的 `remembered_tools` 并在 `reason_code` / `binding_constraints` 记录改绑证据；`required_gas_ids`（`[]` 为无需气体，`null` 判 `unknown`）全部被 `process_gas_capability` 覆盖。 | 资格表缺失该 recipe、`required_gas_ids is None`、用气机台缺气体配置或 `inhibit_rules.rule_type` 未映射。 |
| `REQ-C-07` | **顺序相关换型与间隔** | M05 `tool_state.setup`（Setup and interval） | `interval` | 同一 `(tool_id, unit_id)` 上相邻 Load 必须满足 `next.starts_at_ms >= prev.ends_at_ms + interval_time_ms(prev) + setup_ms(prev, next)`（等号通过），时间块严格按 `prev.prod → process_interval [prev.ends_at_ms, prev.ends_at_ms + interval_time_ms) → SETUP [next.starts_at_ms - setup_ms, next.starts_at_ms) → next.prod` 排布（保持 `setup.ends_at_ms == next.starts_at_ms` 不变式）：前序 `interval_time_ms > 0` 时写入 `tool_nonprod_events(event_kind="BLOCKED", reason_code="process_interval", linked_load_id=prev.load_id)`；同 recipe 换型为 `0 ms`（显式配置非零重置除外），不同 recipe 严格查 `setup_times`（机台→机群→通配 `from="*"`），非零时写入 `tool_nonprod_events(event_kind="SETUP", linked_load_id=next.load_id)`；若完全缺边则判 **`unknown`**（基准数据集由上游合成适配器补全完整边表，引擎绝不默认放行）。 | `setup_times` 缺失对应换型边或工时矩阵四级查询全部未命中。 |
| `REQ-C-08` | **炉管合批** | M04 `batch.lot_limit` / `batch.wafer_limit`（Batch size） | `interval` | 组内所有批次 `logical_recipe_id` 相同；有效上下限优先取 `route_steps.batch_min_lots / batch_max_lots`（空则取 `tools` 默认值，上限不超过 `tools.max_batch_lots`）；`len(lot_ids) <= eff_max_batch_lots` 且 `sum(wafer_count) <= max_batch_wafers`（等号通过）；`len(lot_ids) >= eff_batch_min_lots`（超时开炉标 `min_not_met` 允许）；`starts_at_ms >= max(lot.earliest_ready_at_ms)`。 | `max_batch_lots`、`max_batch_wafers` 或任一批次 `wafer_count` 缺失。 |
| `REQ-C-09` | **辅助资源 / 光罩互斥与挂载容量** | M10 `aux.*`（Reticle / auxiliary resource） | `interval` + `cumulative` | 同一物理 `aux_resource_id` 须 `is_active == true` 且在 `[starts_at_ms, ends_at_ms)`（含跨机换装 `MOUNT` 区间 `[next.starts_at_ms - mount_ms, next.starts_at_ms)` 与加工 `IN_USE` 区间）全厂互斥；跨机台换装须满足 `next.starts_at_ms >= prev.ends_at_ms + mount_ms`（同机连续使用不计 `mount_ms`）；**`MOUNT` 区间计入目标机台 `tools.aux_inventory_capacity`（1 个挂载槽位），且可与机台 `SETUP` 并行重叠，不额外生成机台阻塞块（若 `mount_ms > setup_ms`，生产事件仍须等待 `MOUNT` 完成方可开工）**；任一时刻单台机台同时挂载（`MOUNT` + `IN_USE`）的辅助资源总数 `<= tools.aux_inventory_capacity`（等号通过）。 | 需要 `aux_resource_group_id` 但无资源主数据、资源 `is_active` 缺失或 `aux_inventory_capacity` 缺失。 |
| `REQ-C-10` | **路径级搬送能力与禁行** | M11 `transfer.route_deny`（Prohibited transfer route）、M11 `transfer.capacity`（Transfer capacity and completion） | `interval` + `cumulative` | 任意跨位置 `TRANSFER` 段对应的 `(from_location_id, to_location_id)` 不得命中 `is_prohibited == true`；同一路径同时重叠的 `TRANSFER` 半开区间数 `<= capacity_limit`（等号通过；`capacity_limit` 为 `null` 表示明确不限并发；`0` 表示禁止并发除非包显式声明）。 | 跨位置移动但 `transfer_routes` 缺失该路径定义（基准数据集由合成适配器显式展开）。 |

---

## 2.1 `Tube / Chamber` 与 `Load Port` 的排程层级分工

- **`Tube / Chamber`（`unit_id`）归 P2 排程层决策**：凡可独立换型、独立 PM、独立供气或独立单腔禁用的炉管/腔体，在 P2 求解器内部作为独立资源槽位 `(tool_id, unit_id)` 排程（单槽并发上限为 `1`，整机并发上限为 `tools.max_parallel_count`），并在输出事件中明确写入 `unit_id`。内部机械手串行联动、不可独立派工的微腔体合并在 `tool_id` 级处理（`unit_id = "MAIN"`）。
- **`Load Port`（`port_id`）分层管控与炉管内缓存**：
  - P2 排程层不提前几小时写死 `LP1` 还是 `LP2`，只校验两项硬条件：
    1. **端口可用与载具兼容**：按机台 `port_aggregation_rule`（默认 `any_port`；支持 `all_port` / `highest_priority_port` 对应 M01 `eligibility.tool_mode`）判定机台未被排除，且至少存在 1 个 `port_direction ∈ {"LOAD", "BOTH"}`、`is_enabled == true`、`port_mode != "EXCLUDED"`、运行态非 `DOWN` 且兼容批次 `carrier_type / sub_lot_type` 的进料端口（`allowed_carrier_types is None` 判 `unknown`）；
    2. **冻结区 FOUP 容量上限**：机台 `FROZEN` 区提前锁定归属的 FOUP 总数 `<= 可用进料端口数 + tools.internal_carrier_buffer_capacity`（非批单机内缓存为 `0`，300mm 扩散炉填实际炉内暂存槽位数如 `12–25`，既兼容 6-lot 合批又不突破物理暂存容量）。
  - 具体 `port_id` 指派与 `RESERVED` 锁口由 P3 实时派工 / MCS 在下发 OHT 搬送指令瞬间根据 `ToolStateCut.port_states[]` 完成。

---

## 2.2 Q-time 嵌套违约、`OPEN_BREACHED` 告警与资源竞争次序

1. **告警与可排性**：任意硬窗进入 `OPEN_BREACHED`（`slack_ms < 0`）立即记录 `WARN_CUT_QTIME_BREACHED` 并在 `qtime_audit` 标为 `BREACHED_AT_CUT`，提醒现场工艺处置。**只要批次未被 MES Hold（且未开启 `breached_qtime_mode == "auto_hold"`），该批次仍是合法的排程对象，必须正常排入计划流转，不得丢弃。**
2. **嵌套父子窗处理**：若外层父窗（如 `1→3`）已进入 `OPEN_BREACHED` 而内层子窗（如 `2→3`）仍为 `OPEN_FEASIBLE`：
   - 默认 `soft_penalty` 模式下：父窗触发告警并走软罚（不送入精确求解器硬约束），内层仍可行的子窗 `2→3` **依然保持硬约束**；
   - `auto_hold` 模式下：只要批次任意一条 `hard == true` 窗口进入 `OPEN_BREACHED`，即整批转 `HELD` 并记 `EXCL_CUT_QTIME_BREACHED_HOLD`。
3. **机台资源竞争严格三级优先序**：在 `soft_penalty` 模式下，同一机群/机台的调度排序严格遵守：
   **`OPEN_FEASIBLE` 硬窗口批次 > `OPEN_BREACHED`（未 Hold 需尽快流转）批次 > 无活跃 Q-time 的普通批次**（与 `resilimes/smt/hard_qtime.py` 做法一致），杜绝已违约批次抢占仍可挽救的 `OPEN_FEASIBLE` 机台容量而引发二次连锁违约。
4. **视界末状态判定（对应 M09 `timelag.qtime` 规则 2）**：若 `OPEN_FEASIBLE` 窗口的目标步未排入当前视界（`predicted_slack_ms is None`）：
   - 当 `deadline_at_ms <= as_of_ms + horizon_ms` → 判 `VIOLATED_NEW`（不可静默放行）；
   - 当 `deadline_at_ms > as_of_ms + horizon_ms` → 判 `LIVE_AT_HORIZON`（自然超出视界，留待后续滚动周期跟踪）。

---

## 3. 机制覆盖范围（旧 33 类为 legacy）

以下按机制与约束表行列出覆盖范围，旧编号映射见 [CONSTRAINT_MECHANISMS.md](../../../design/CONSTRAINT_MECHANISMS.md) §6.1：

- **v1 已覆盖（10 类要件，对应 18 个约束表行）**：
  M04 `batch.lot_limit` / `batch.wafer_limit`（Batch size）、M07 `dedication.linked_steps`（Equipment memory / dedication）、M01 `eligibility.qualification`（Equipment capability）、M01 `eligibility.tool_mode`（Excluded equipment）、M02 `window.hold`（Hold and release）、M05 `tool_state.consumable`（Gas / consumable match）、M01 `eligibility.inhibit`（Multi-dimensional inhibit）、M05 `tool_state.setup`（Setup and interval）、数据层初始条件（冻结占用，不进约束表）（WIP freeze / designated occupancy）、M02 `window.release`（Lot release time）、M02 `window.planned_pm`（Planned maintenance window）、M04 `capacity.parallel_batch`（Parallel processing capacity）、M03 `route.order_skip`（Process order and skip）、M11 `transfer.route_deny`（Prohibited transfer route）、M09 `timelag.qtime`（Q-time zone）、M10 `aux.*`（Reticle / auxiliary resource）、M03 `route.rework_return`（Rework return）、M11 `transfer.capacity`（Transfer capacity and completion）。
- **v1.1 / v2 渐进启用（其余约束表行）**：
  M08 `sync.pairing`（Bonding synchronisation）、M03 `route.branch_return`（Branch return）、M05 `tool_state.conditioning`（Conditioning dummy）、M06→M01 `instruction.recipe`（Manual recipe designation）、M06→M01 `instruction.tool_set`（Manual equipment designation）、M05 `tool_state.cumulative_pm`（Cumulative maintenance）、M01 `eligibility.lot_lifecycle`（Excluded lots）[终态过滤已内置，v2 扩充完整生命周期词表]、M01 `eligibility.location.*`（Flow and fab location restriction）、M06→M12 `instruction.priority`（Upstream priority instruction）、M02 `window.calendar`（Non-working calendar）、M01+M02 `eligibility.alarm_deny`（Online alarm prohibition）、M06→M01 `instruction.location`（Upstream location instruction）、M04 `capacity.segment_block`（Pilot segment block）、M01 来源覆盖行 / M07 `dedication.rework_return_tool`（MES equipment candidate set）、数据层时长函数（不进约束表）（Tact / process duration）[事后工时核对]。启用时均注册进同一 `ConstraintRegistry`，不改契约骨架。
