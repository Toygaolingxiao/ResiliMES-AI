# 04 · 详细设计

- **文档编号**：`SCHED-DD-v1.0`
- **日期**：2026-12-19
- **状态**：设计稿（阶段 4：详细设计）。模块边界以 [`docs/ARCHITECTURE.md`](../../ARCHITECTURE.md) 为准。G4 尚未按本稿重新评审。
- **上位文档**：[03_BASIC_DESIGN.md](./03_BASIC_DESIGN.md)、[03_BASIC_DESIGN_ADDENDUM.md](./03_BASIC_DESIGN_ADDENDUM.md)、[02_SYSTEM_SPEC_ADDENDUM.md](./02_SYSTEM_SPEC_ADDENDUM.md)

字段级、伪代码级，照此可写代码。每条 DD 追溯到式样。状态字段以现行
`resilimes/state/model.py` 为准。与对照臂 `_Sim` 的字段对应关系单独列出，
供 48h 对拍使用。规则构造落在 `schedule`，不另设 dispatch / RTD 模块。

规模基线（实测）：family 106、机台 1,313、area 12、lot 2,156、
路线 10 条 242–583 步、recipe 741、PM 行 79、setup 边 177。

## 0. 现行契约与目标契约

| 对象 | 现行实现（2026-12-19） | 目标（第 1、2 册） |
|---|---|---|
| `ScheduleInput` | `meta`、`tools`、`lots`（含 `candidate_tool_ids`）、`setup_edges`、`diagnostics` | 加 `master_ref`、`fab_cut` 全量、`targets`、`carry_over` |
| `ScheduleOutput` | 八块已落地 | 同左 |
| `schedule()` | 水合 + 装表；全部 lot `unscheduled` / `construct_not_wired`；`DRAFT` | 规则构造写出双视图 |
| 默认约束表 | M02 / M03 / M09 / M12 | 按落地顺序加入其余硬行 |
| `validate_output` | hash、双射、区间、未排互斥 | 全量硬约束复算 |

新增字段保持 `scheduling.io/v2` 兼容：带默认值或可空。删改字段升 `v3`。

## 1. 输入断面（DD-IN-01..04）

### 1.1 现行 `ScheduleInput` 字段（DD-IN-01）

`resilimes/contracts/input.py`，全部 `@dataclass(frozen=True, slots=True)`。

| 类型 | 字段 | 说明 |
|---|---|---|
| `CutMeta` | `schema_version`、`snapshot_id`、`source_kind`、`as_of_ms`、`horizon_ms`、`exact_window_ms`、`lot_count`、`tool_count`、`family_count`、`total_wafers`、`input_hash` | `source_kind ∈ {mes_live, smt2020_synthetic, sample_synthetic, replay}` |
| `ToolCutEntry` | `tool_id`、`family_id`、`area_id`、`e10_state`、`unavailable_windows` | 窗口半开 `[starts_at_ms, ends_at_ms)` |
| `UnavailableWindowCut` | `instance_id`、`starts_at_ms`、`ends_at_ms`、`kind`、`semantics_flag` | `kind ∈ {pm, udt, eng, nst}` |
| `LotCutEntry` | `lot_id`、`product_id`、`route_id`、`family_id`、`step_id`、`sequence`、`logical_recipe_id`、`wafer_count`、`lifecycle`、`earliest_ready_at_ms`、`due_at_ms`、`value`、`order_class`、`priority_tier`、`candidate_tool_ids`、`process_time_ms`、`batch_min_lots`、`batch_max_lots`、`open_qtime_windows` | `candidate_tool_ids` 由 dataplat 整理（REQ-F-27） |
| `OpenQTimeCut` | `instance_id`、`origin_step_id`、`target_step_id`、`opened_at_ms`、`limit_ms`、`inherited`、`anchor_mode` | 默认 `END_TO_START` |
| `SetupEdgeCut` | `family_id`、`from_recipe_id`、`to_recipe_id`、`setup_ms` | 缺边不得填 0 冒充 |
| `CutDiagnostic` | `level`、`code`、`entity_id`、`detail` | `level ∈ {warning, exclusion, fatal}` |

`input_hash` = 规范 JSON（键排序、int64 毫秒、None 显式）的 SHA-256，由
`contracts.common.canonical_sha256` 计算。秒换算只走 `contracts.timebase`。

### 1.2 `CutBuilder` 现行算法（DD-IN-02）

`dataplat.cut.builder.build_schedule_input`：

1. `as_of_ms < 0` 或 `horizon_ms <= 0` → `CutValidationError(ERR_CUT_INVALID_TIMESTAMP)`。
2. 源时间戳与 `as_of_ms` 偏差超过 `max_freshness_skew_ms`（默认 60_000）→ `ERR_CUT_FRESHNESS_SKEW`。
3. 机台主键重复、窗口空区间 → Fatal。
4. lot 主键重复、`wafer_count < 1`、`family_id` 不在机台 family 集合、`candidate_tool_ids` 引用未知机台 → Fatal。
5. 可选核对 `expected_lot_count` / `expected_total_wafers`。
6. 按 `tool_id` / `lot_id` / setup 边排序后算 `input_hash`，返回不可变 `ScheduleInput`。

目标 7 步裁定见第 1 册 §1。水合不在本函数内。

### 1.3 SMT2020 适配（DD-IN-03）

`dataplat.adapters.smt2020_dataplat.build_smt2020_schedule_input`：

1. 展开 family 级 PM 日历到 `[as_of_ms, as_of_ms + horizon_ms)`，秒→毫秒走 `sec_to_ms`。
2. 每台机台写 `ToolCutEntry`；同 family 机台名排序后作为该 family 各 lot 的 `candidate_tool_ids`。
3. 继承开窗 Q-time 写入 `open_qtime_windows`。
4. 终态步（`step_idx >= len(route.family)`）跳过。其余 lot 现行一律 `lifecycle=WAITING`，`earliest_ready_at_ms = max(as_of_ms, release)`。
5. 换型边从 `fab.setup` 展开。
6. 调用 `build_schedule_input`，`source_kind="smt2020_synthetic"`。

目标：补齐第 1 册 §5 的位置、端口、载具、气体、完整搬送表。合成字段标明出处。

### 1.4 目标字段补齐顺序（DD-IN-04）

1. lot 四态、`pass_count`、hold 解挂时刻。
2. 机台 `running_loads`、`port_states`、E10 实态。
3. `targets`（plan / priority 引用）与 `carry_over`（冻结区）。
4. `master_ref` 与 `group_state_hash`。

## 2. 状态字段全清单（DD-STA-01）

新框架 `SchedulingState` 只含核心状态。统计移出为运行记录。配置不进快照。

### 2.1 现行核心字段

| 组 | 字段 | 类型 | 对照臂 `_Sim` |
|---|---|---|---|
| 全局 | `clock_ms` | int64 | `clock`（秒 float，边界换算） |
| 全局 | `seq` | int | `seq` |
| 全局 | `heap` | `tuple[SimEvent, ...]` | `heap` |
| 全局 | `facts` | `tuple[FactEntry, ...]` | 无；judge 只读事实面 |
| lot | `lot_id` / `family_id` / `step_id` / `sequence` | str / str / str / int | `lot_id` / family / step |
| lot | `lifecycle` | `Lifecycle` | waiting / on_tool / 搬运 / hold / finished 的归一 |
| lot | `ready_ms` / `entry_ms` | int64 | `ready` / `entry` |
| lot | `tool_id` / `dedicate_tool_id` | str \| None | `lot_tool` / `dedicate_tool`（-1 → None） |
| lot | `rework_count` / `finished_ms` / `due_ms` / `value` / `start_gen` | int / int64\|None / int64\|None / float / int | `rework` / `finished_at` / `due` / `value` / `start_gen` |
| Q-time | `target_step_id` / `origin_step_id` / `deadline_ms` / `limit_ms` / `inherited` / `gen` / `pending` | 见 `QTimeCoreState` | `cqt_at` / `cqt_from` / `deadline` / `cqt_limit` / `inherited` / `qgen` / `q_pending` |
| tool | `running_head` / `on_tool` / `tool_gen` / `tool_recipe` / `busy_until_ms` / `piece_started_ms` / `piece_proc_ms` / `wakes` / `is_down` | 见 `ToolCoreState` | `running` / `on_tool` / `tool_gen` / `tool_recipe` / `busy_until` / `piece_*` / `wakes` / downs |
| family | `queue` / `depth` / `idle_tools` | tuple | `queues` / `depth` / `idle` |

`FactEntry(namespace, key, value)` 现行命名空间：

| namespace | key | value |
|---|---|---|
| `pm` | `tool_id` | `tuple[TimeWindowRecord, ...]` |
| `m01_allow_tools` | `"{lot_id}:{step_id}"` | `candidate_tool_ids` |
| `m03_precedence` | `lot_id` | `PrecedenceRecord(prev_end_ms, transfer_ms)` |
| `m09_windows` | `lot_id` | `tuple[TimeLagWindowRecord, ...]` |
| `earliest_start` | `lot_id` | 缺省回落到 `lot.ready_ms` |
| `m12_due_ms` | `lot_id` | 缺省回落到 `lot.due_ms` |

### 2.2 水合（DD-STA-01b）

`state.hydrate.hydrate_from_cut(inp) -> SchedulingState`：

1. 机台：`e10_state ∈ {UDT, ENG, NST}` → `is_down=True`，否则进入 family `idle_tools`。PM 窗口写入 `facts["pm"]`。
2. lot：拷贝身份、lifecycle、`ready_ms`、due、value。若有开窗 Q-time，取第一条写入 `QTimeCoreState`，`deadline_ms = opened_at_ms + limit_ms`，并向 heap 推 `QDEADLINE`。
3. `WAITING` lot 进入 family 队列，`depth = len(queue)`。
4. 写入 M01 / M03 / M09 事实。
5. `check_invariants()` 后返回。

目标水合须按第 1 册四态放置 `IN_PROCESS` / `IN_TRANSIT` / `HELD`，不得把全部 lot 当成 WAITING。

### 2.3 不变量（DD-STA-01c，REQ-E-07）

每转移后可断言，现行 `SchedulingState.check_invariants` 已实现：

1. lot 恰处一态：`IN_PROCESS` 必须有合法 `tool_id` 且出现在该机台 `on_tool`；非在制不得带 `tool_id`；`IN_TRANSIT` 必须有 `ARRIVE`；`FINISHED` 必须有 `finished_ms`。
2. `depth[fam] ==` 该 family 中 `WAITING` 且 family 匹配的 lot 数。
3. `running_head is not None` 当且仅当 `on_tool` 非空；`lot.tool_id` 与 `on_tool` 互逆。
4. 开窗 Q-time ⇒ `deadline_ms > 0`。
5. heap 按 `(moment_ms, seq, kind, slot, gen)` 非递减，且 `moment_ms >= clock_ms`。

## 3. 事件与转移（DD-STA-02..08）

事件集与对照臂一致：`DONE / DOWN_START / DOWN_END / WAKE / ARRIVE / QDEADLINE / TICK`。
堆元素 `SimEvent(moment_ms, seq, kind, slot, gen)`，`seq` 单调递增作 tie-break，禁止同刻顺序依赖 dict 序。

| 编号 | 转移 | 伪代码要点 | 追溯 |
|---|---|---|---|
| DD-STA-02 | 落定 `apply_action` | 机台忙或停机则抛错；成员须可占用；关 Q-time 窗；出队 `depth-1`；`tool_gen+1`；更新 `running_head` / `on_tool` / `tool_recipe`；推 `DONE(finish, gen)`；`busy_until=finish` | SPEC-STA-02 |
| DD-STA-03 | 完成 `DONE` | `gen` 不符丢弃；`on_tool` 清空；逐成员 `finish_lot` | SPEC-STA-01/03 |
| DD-STA-04 | `finish_lot` | 开新 Q-time 窗；抽检跳步记 `SKIPPED`；末步记 finished；否则 `sequence+1`，搬送 1/3 分钟后推 `ARRIVE` | SPEC-STA-03/04 |
| DD-STA-05 | 到达 `ARRIVE` | `ready=now`、`lifecycle=WAITING`、入队 `depth+1`、唤醒该 family 空闲机台 | SPEC-STA-01 |
| DD-STA-06 | Q-time 截止 | `gen` 不符丢弃；waiting 中立即到期处理，否则 `pending=true`。可再清洗则回源头步；否则 hold 30 分钟后重入 | SPEC-STA-04 |
| DD-STA-07 | 停机 `DOWN_START` | 加工中 lot：已到完成时刻按完成，否则重做同工序；`tool_gen+1` 使原 `DONE` 过期 | SPEC-STA-05 |
| DD-STA-08 | tick / wake | tick 只刷新估计与快照，不直接开工；wake 触发选批：PM 内则推 PM 结束 wake；否则 `schedule` 选批→判定→apply | SPEC-STA-01 |

搬送时长：同 STNGRP 60_000 ms，跨 STNGRP 180_000 ms。换算不在 `state` 内另写一份。

确定性：随机只来自停机抽样（种子注入，窗口表在运行前生成为输入）；推进内无随机、无墙钟依赖。
快照 = `state.snapshot.snapshot_state` 规范 JSON；`restore_state` 后校验不变量。

## 4. 约束判定算法（DD-JDG-01..06）

```python
def check(action, state, table, *, short_circuit=False) -> Verdict:
    evidence, penalties = [], []
    for row in table.enabled_rows_sorted_by_k():
        if not row.scope.matches(action):
            continue
        result = MECHANISMS[row.mechanism].check(row, action, state)
        collect(result)
        if short_circuit and result is denied:
            break
    value = denied if any denied else unknown if any unknown else allowed
    return Verdict(value, evidence, penalties)
```

现行 `judge.registry.ConstraintRegistry` 已按启用行分发 M01/M02/M03/M09/M12。
`judge.table._MECHANISM_K_RANK` 现行顺序为 M01、M07、M02、M03、M04、M05、M10、M11、M08、M09、M06、M12。
设计阅读顺序以机制稿 §8 的 K 编号段为准；实现排序以表加载后的 K 序为准，同一输入必须稳定。

| 编号 | 机制判定要点 | 追溯 |
|---|---|---|
| DD-JDG-01 | M01：各来源集合交集；override 来源取最高 priority 者再交 intersect 来源；空集=denied，来源数据缺=unknown。候选清单已在断面时，查 `facts["m01_allow_tools"]` | SPEC-JDG-02/07/08 |
| DD-JDG-02 | M02：start≥各最早界；禁始窗/禁重叠窗按行声明语义；等号通过；PM 窗从 `facts["pm"]` 读取 | SPEC-JDG-07 |
| DD-JDG-03 | M03+M09：顺序 start≥prev_end+搬运；栈帧进出只许声明返回步；Q-time end-start≤limit 等号过，嵌套逐窗查 | SPEC-JDG-02 |
| DD-JDG-04 | M04+M10+M11：占用剖面区间树查任一时刻需求和≤容量，等号过；辅助资源个体 no-overlap + 库存 cumulative；搬运路线掩码 + 容量 | SPEC-JDG-07 |
| DD-JDG-05 | M05+M07+M08：setup/interval 不等式、耗材切换预留；绑定机台单元素掩码 + re-pin 条件；配对原子预留同 start | SPEC-JDG-02 |
| DD-JDG-06 | M06+M12：指示编译为 M01 来源或 M12 罚项，过期不生效；软罚不进掩码 | SPEC-JDG-04 |

表加载（DD-JDG-07，REQ-E-06）：未知机制、未知参数、悬空引用、硬行被关（SPEC-JDG-09）→ `ConstraintTableError`，拒绝运行。表版本 = 行内容 hash。

增量 vs 全量：规则构造热路径用增量判定；validator 全量复算（§6）。
两者共用机制函数，区别只在状态构建方式。一致性由 IT-04 采样对拍保证。

unknown 传播：任一行 unknown 且无 denied → 结果 unknown；证据保留全部 unknown 行。
unknown 不进占用剖面、不落定、不计数为违规，单独计 unknown 率。

## 5. 规则构造/求解内部（DD-SOL-01..05）

规则构造读 `ScheduleInput` + `SchedulingState` + `ConstraintRegistry`，写出 `ScheduleOutput`。
对照臂 `dispatch/select.py` 的选批顺序只作对拍参照，落地后由 `schedule` 写出计划。对拍通过前不改对照臂行为。

构造循环（DD-SOL-01）：

```text
state = hydrate_from_cut(inp)
table = table or default_constraint_table(inp)
while clock < as_of + horizon:
    弹出下一事件并 advance
    对每个空闲且非 down 的机台:
        1. 冻结区：若该机台有未履约 FROZEN load，锁定该 load
        2. 候选：family 队列中 waiting、ready_ms <= clock、tool 在 candidate_tool_ids
        3. 截断：深度超阈值时按廉价键截断，无条件捞回低松弛与开窗 Q-time lot
        4. mask = registry.mask(candidates)；仅 allowed 进入排序；unknown 单独计数
        5. 合批：同 recipe 凑批，成员可来自截断外同 recipe 队列；合批 Load 再 check
        6. 排序：OPEN_FEASIBLE（松弛升序）> OPEN_BREACHED 未 Hold > 普通批次
           同级内用 priority urgency 与换型、下游负荷
        7. 选中后 apply_action，同步写 ToolScheduleEvent 与 LotTimelineEvent
视界结束：未排 lot 写入 unscheduled，附 reason_code 与阻塞行 id
validate_output；失败则保持 DRAFT / 标 REJECTED
```

Q-time 起点工序调用与 `HardQtime.admit` 同口径的准入：`chain_in_wip + 1 <= release_caps`，并做下游剩余产能前瞻。

| 编号 | 设计 | 追溯 |
|---|---|---|
| DD-SOL-01 | 规则构造器按上述循环实现；过滤走判定接口 | SPEC-SOL-01/02 |
| DD-SOL-02 | CP-SAT：启发式暖启动→Top-K 瓶颈机群（默认 5）+ Q-time 链、exact 窗（默认 4h）int64 毫秒建模、合批 Load 固定成员优化指派与顺序、接缝回填重推、超时退暖启动 | SPEC-SOL-04/05 |
| DD-SOL-03 | RL mask：候选动作集逐个 check，denied/unknown 分维；特征抽取带缺失掩码；掩码全空降级规则 | SPEC-SOL-03 |
| DD-SOL-04 | 降级链：CP-SAT/RL 失败→规则；规则异常→FIFO/Q-time 安全规则；全部写 provenance | SPEC-SOL-04 |
| DD-SOL-05 | 时间预算与中断：求解器带 deadline 参数，超时返回当前最佳可行解或降级；单飞锁在 control 层，求解不被强杀 | SPEC-SOL-05 |

双视图同步写：每个生产 `ToolScheduleEvent` 的每个 `lot_members` 必须在对应 `lot_plans` 写一条同 `load_id` / 机台 / 腔体 / 起止 / `event_kind` 的生产段。跨位置补 `TRANSFER`。

现行 `schedule()` 在步骤「构造循环」之前返回。接通构造后删除 `construct_not_wired` 占位。

## 6. 输出+复算（DD-VAL-01..04）

| 编号 | 设计 | 追溯 |
|---|---|---|
| DD-VAL-01 | 输出结构沿用双视图；事件 kind 枚举、lot_members、reason_code 按第 2 册；provenance 带表版本 hash、停用行、fallback | SPEC-VAL-01/03 |
| DD-VAL-02 | validator 流程：①结构检查（hash、双射、字段相等、搬送衔接、unscheduled 互斥）；②从断面重建初始状态，按事件时间序逐个 apply 前先 check，denied/unknown 记违规/unknown 清单；③完整性（冻结缺失、必填步缺失、Q-time 视界末判定）；④KPI 独立重算与输出 metrics 比对 | SPEC-VAL-02/04 |
| DD-VAL-03 | 独立性边界：validator 不 import `schedule` 内部，也不复用规则构造的增量索引；状态重建用自己的慢速路径；共用仅机制语义函数与约束表。可调用 `state.hydrate` 做初始水合，但不得调用 `schedule.engine` | BD-07、REQ-F-24 |
| DD-VAL-04 | 报告：结论、违规清单、unknown 清单与率（按行拆分）、停用行、表 hash、KPI 重算值。格式为结构化对象 + 人读摘要 | SPEC-VAL-03 |

现行 `validate_output` 已实现 DD-VAL-02 的结构检查，错误码：
`ERR_VAL_INPUT_HASH`、`ERR_VAL_SNAPSHOT`、`ERR_VAL_INTERVAL`、`ERR_VAL_LOT_IDS`、
`ERR_VAL_DUP_TOOL_INSTANCE`、`ERR_VAL_DUP_LOT_INSTANCE`、`ERR_VAL_DUAL_VIEW_SET`、
`ERR_VAL_DUAL_VIEW_FIELDS`、`ERR_VAL_UNSCHEDULED_PLACED`。
`ValidationReport.ok` 要求 `issues` 为空且 `unknown_count == 0`。

对拍基线方法（REQ-F-20）：同 seeds 1–3、48h、resilimes 策略、
plan+hard 口径，与 `benchmark_ci_lock.json` 的 8 个 LOCK_KEYS 逐位
比对；数据文件 hash 与参数包 hash 先核对一致再比 KPI，口径不一致
的比对作废。7 天 kpi-baseline 与 plan 模式 71/486.7/82.12 历史
引用分开，不混口径。

## 7. 模块文件与落地顺序（DD-MOD-01）

| 模块 | 文件 | 职责 |
|---|---|---|
| contracts | `common.py` `input.py` `output.py` `timebase.py` | 契约、hash、时间换算 |
| dataplat | `cut/builder.py` `adapters/smt2020_dataplat.py` | 切断面 |
| judge | `protocol.py` `table.py` `registry.py` `defaults.py` `mechanisms/` | 判定 |
| state | `model.py` `hydrate.py` `transition.py` `events.py` `snapshot.py` `workspace.py` | 水合与推进 |
| schedule | `bootstrap.py` `engine.py` | 唯一入口 |
| validate | `output.py` | 独立复算 |

落地顺序（BD-10）：

1. 断面字段补齐到第 1 册目标（DD-IN-04）。
2. 默认表加入 M01 查表行；M04/M05/M07/M10/M11 按机制落地。
3. 规则构造写出双视图（DD-SOL-01）。
4. validate 全量硬约束复算（DD-VAL-02）。
5. simhost 48h 对拍。
6. 对拍通过后 console 改读 `ScheduleOutput`，撤对照臂第二套排程器。

## 8. 追溯

| DD | 式样 | 测试 |
|---|---|---|
| DD-IN-01..04 | SPEC-IN-01..05 | UT 契约往返、IT-01、ST-01 |
| DD-STA-01..08 | SPEC-STA-01..07 | UT-03/04/05、IT-05 |
| DD-JDG-01..07 | SPEC-JDG-01..10 | UT-01/02/06/07、IT-02/03/04 |
| DD-SOL-01..05 | SPEC-SOL-01..06 | IT-01/06、ST-01/04 |
| DD-VAL-01..04 | SPEC-VAL-01..06 | ST-03、AT-01 |
