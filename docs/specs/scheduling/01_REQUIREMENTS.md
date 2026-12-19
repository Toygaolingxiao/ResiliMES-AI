# 01 · 排程核心要件定义书（Requirements Definition）

> **状态（2026-12-19）**：模块边界以 [`docs/ARCHITECTURE.md`](../../ARCHITECTURE.md) 为准。契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集。新工作的约束基准是 12 机制 + 约束表。本文件是要件层规格，不表示规则 `schedule()` 已写出完整机台时间轴。G1 尚未按本稿重新评审。

- **文档编号**：`SCHED-RD-v1.2`
- **日期**：2026-12-19
- **状态**：设计稿（阶段 1：要件定义）
- **开发流程**：V-Model 10 阶段（本文件对应阶段 1，对应阶段 10 发布验收）
- **关联文档**：`docs/ARCHITECTURE.md`、`docs/design/CONSTRAINT_MECHANISMS.md`、`docs/design/DATA_SCHEMA.md`、`01_REQUIREMENTS_ADDENDUM.md`、GitHub Issue #138 / #170 / #176 / #177 / #202 / #207 / #211

---

## 1. 背景与目标

ResiliMES 是排程系统。一次排程的交付物是 `ScheduleOutput`。`what-next` / `where-next` 是这份计划的两个视图，供 Gantt 和复算使用。

现行评价路径仍直接读写仿真器内部状态，排程核尚未写出完整机台时间轴。本阶段要明确排程核心的业务目标与边界：

| 编号 | 目标 | 验证标准 |
|---|---|---|
| **`GOAL-01`** | **建立自洽、可复现的初始断面裁定流程** | 每次排程前，`dataplat` 把状态整理成一份不可变、带哈希校验的 `ScheduleInput`。在途批次不得被当成已到达队列；正在加工的批次不得被抢占；脏数据不得进入求解。`schedule` 只读 `ScheduleInput`，不耦合现场实时流。 |
| **`GOAL-02`** | **提供 `what-next` 与 `where-next` 双视角输出** | `ScheduleOutput` 同时输出机台视角的作业队列（`what-next`）和批次视角的流向计划（`where-next`），两者数据严格一致，供 Gantt、复算和二次搬送统计使用。 |
| **`GOAL-03`** | **支持多种排程解法平等接入与同台对照** | 同一套 `ScheduleInput -> ScheduleOutput` 接口同时支持：规则/启发式、全厂启发式 + 瓶颈/Q-time 精确优化（CP-SAT）、以及带硬约束动作掩码和软加权的深度强化学习（DRL）全厂解法。三类解法都走 `schedule()`。 |
| **`GOAL-04`** | **以 Q-time 作为不可突破的硬约束底线** | 任何新排程方案在开发集上必须满足 **Q-time 违规次数 ≤ 默认基线**，在此前提下再比较准时率、吞吐量、周期时间与多目标 Pareto 前沿。 |
| **`GOAL-05`** | **便于向真实工厂演进，且不影响现有基线** | 数据模型以 `scheduling.io/v2` 为主并完整吸收 `catalog.py` v1 字段，以 SMT2020 为基准适配、兼容 Sample 车间，预留外部 ID、SEMI E10 设备状态和主数据版本号。对拍完成前，默认评价路径及既有回归测试结果保持逐位不变。 |

---

## 2. 范围界定（Scope）

### 2.1 本期纳入（v1 In-Scope）
- **`SCOPE-IN-01` 覆盖范围与解法**：断面覆盖全厂所有机群（SMT2020 为 106 个机群 / 1,313 台机台 / 2,156+ 在制批次）。支持全厂启发式 + Top-K 瓶颈/Q-time 精确求解，也支持带硬约束掩码与软加权的 DRL 独立输出全厂排程。
- **`SCOPE-IN-02` 交付形态**：纯 Python 排程核心（`contracts`、`dataplat`、`judge`、`state`、`schedule`、`validate`）、SMT2020 仿真孪生合成适配器、离线断面录制与回放工具，以及可供解释与可视化模块直接读取的 `ScheduleOutput`。
- **`SCOPE-IN-03` 数据源**：以 SMT2020 真实字段为基础，通过显式合成适配器补齐位置、端口、载具、换型边与搬送路径（标明 `synthetic` 出处），兼容 Sample 车间（`domain/models.py`），并预留外部 ID、SEMI E10 设备状态和主数据版本号字段。
- **`SCOPE-IN-04` 滚动重排**：`schedule` 仅基于不可变快照 `ScheduleInput` 生成滚动计划 `ScheduleOutput`。工厂事实变化、周期到达或人工要求时，重新切断面并再排一次。`what-next` / `where-next` 是计划视图。

### 2.2 本期不纳入（v1 Out-of-Scope，留待 v1.1 / v2）
- **`SCOPE-OUT-01`**：独立部署的高可用 HTTP `what-next` / `where-next` 在线服务。v1 只把这两个视图放在 `ScheduleOutput` 里。不设独立 dispatch / RTD 模块。
- **`SCOPE-OUT-02`**：操作员排班池（Operator Pool）人数限制。
- **`SCOPE-OUT-03`**：物料与化学品的实时扣减及缺料挂起（Material / BOM）。
- **`SCOPE-OUT-04`**：AMHS 搬运小车逐车调度与轨道拥堵仿真模型（v1 支持路径级搬送时长、禁止搬送路径与并行搬送容量上限 `capacity_limit`，并在 `where-next` 中输出 `TRANSFER` 段与目标机台；物理 Port 指派与 `RESERVED` 锁口归 MCS）。
- **`SCOPE-OUT-05`**：真实工厂 SAP PP 或第三方 MES 的私有字段，以及 Kafka / SECS-GEM 实时消息接入。

---

## 3. 功能要件（Functional Requirements）

### 3.1 初始断面裁定
| 编号 | 要件说明 | 优先级 |
|---|---|---|
| **`REQ-F-01`** | **统一时间基准与分级视界**：运行态时间戳与时长统一采用相对 `epoch_utc` 的 `int64` 毫秒（`*_ms`）；版本号采用 `YYYYMMDDHHMMSS_mmm`，辅以全厂 `input_hash` 与机群 `group_state_hash`。秒、毫秒、微秒只在 `contracts.timebase` 换算。全厂排程视界默认 **`24h`（`86_400_000 ms`）**（可配 `24h–72h`）；瓶颈 CP-SAT 精确求解子窗默认 `4h–8h`（直接使用 `int64` 毫秒建模）；冻结区默认 `max_loads = 2`（兼容字段名 `max_lots`，合批算 1 个 Load）或 `max_ms = 1_800_000`（30 分钟），先到为准。 | 必须 |
| **`REQ-F-02`** | **批次物理四态互斥 + 正交返工属性**：每个活跃批次在断面中必须归入唯一物理执行态：`IN_PROCESS`（在制）、`IN_TRANSIT`（在途）、`WAITING`（待加工）、`HELD`（挂起）；终态批次（完工/出货/入库）按 M01 `eligibility.lot_lifecycle` 在断面裁定阶段剔除。返工作为正交属性（`is_in_rework`、`pass_count`、`rework_count`、`rework_limit`、`flow_stack`）表达，使正在返工路线加工或在途的批次仍保留准确物理态；待返工处置暂停时为 `lifecycle="HELD"` + `hold_status="REWORK_HOLD"`。`IN_PROCESS` 锁定当前机台/腔体直至预计完工释放，不得抢占；`IN_TRANSIT` 在 `earliest_ready_at_ms` 前不可开工，但可参与前瞻排程和合批等待判断；带视界内定时解挂时刻（`hold_release_at_ms < as_of_ms + horizon_ms`）的 `HELD` 批次按 M02 `window.hold` 保留为可排对象，以 `earliest_ready_at_ms = max(as_of_ms, hold_release_at_ms)` 参与前瞻排程，仅无限期或视界外解挂的 `HELD` 批次移出可排集合。 | 必须 |
| **`REQ-F-03`** | **冻结区继承与 8 类显式解冻**：存在上一版有效计划时，自动移除已开工或已完工的冻结项，逐条核验其余冻结项。若触发 `tool_down`、`pm`、`qtime_emergency`、`hot_lot`、`hold`、`eligibility`、`manual_override`（外部人工有效指令覆盖）、`other` 8 类原因之一，必须显式解冻并写入 `UnfreezeEvent`，其余保持锁定。 | 必须 |
| **`REQ-F-04`** | **设备状态与可用日历**：设备状态采用 SEMI E10 六态（`PRD / SBY / SDT / UDT / ENG / NST`），细到腔体/炉管子单元 `unit_id` 记录在制 `running_loads[]`（含各槽位释放时刻 `free_at_ms`）及 `SBY` 上一炉的 `recipe` 与工艺气体（未知为 `None`）、当前挂载辅助资源、装卸口实时状态 `port_states[]`，以及窗口内按时间排序合并后的不可用区间 `unavailable_windows`（PM 与停机）。 | 必须 |
| **`REQ-F-05`** | **Q-time 三态判定与告警**：窗口内相关的 Q-time 窗口必须分为三类：`OPEN_FEASIBLE`（已开始计时且仍有机会满足，作为硬约束）、`OPEN_BREACHED`（断面时刻已无法挽回，**任意硬窗违约立即触发告警**；未被 Hold 时仍作为合法排程对象保留流转，优先级严格排在所有 `OPEN_FEASIBLE` 硬窗口之后、普通批次之前）、`UPCOMING_CHAIN`（窗口内即将打开的单窗、嵌套、链式或重叠约束），并汇总每条 `chain_id` 当前在链内的批次数量。 | 必须 |
| **`REQ-F-06`** | **次级资源与机群在制汇总**：通过只读主数据缓存按需查询机台资格与禁用（扣除 `inhibit`、应用例外与专用机台限制），并在断面阶段汇总光罩等辅助资源占用与换装时间，以及各机群当前的在线机台数、在制/在途/排队数、折算合批后的排队工时、扣除 PM 的瓶颈负荷比和目标在制数。候选机台清单由 `dataplat` 在切断面时整理完成（见补遗 REQ-F-27）。 | 必须 |
| **`REQ-F-07`** | **接收上游计划与优先度**：通过只读基线引用接入 plan `PlanningBaseline`（`planning_baseline_hash` 与全路线 `step_due` 缓存，不在每 5 分钟断面重复拷贝全路线 300–580 步；5 分钟断面仅放当步/近窗 `step_due_ms`，并按 `step_due_ms - standard_tact_ms` 派生 `latest_start_ms`）、priority `PriorityView`（`band`、`urgency_key`、人工覆盖及过期时间）、入口在制上限 `release_caps` 以及带版本号和哈希的 `WeightProfile`。 | 必须 |

### 3.2 双视角输出（`what-next` & `where-next`）
| 编号 | 要件说明 | 优先级 |
|---|---|---|
| **`REQ-F-08`** | **`what-next`（机台作业时间轴）**：按机台（及独立腔体/炉管 `unit_id`）输出有序的 `ToolScheduleEvent` 列表（覆盖 `IN_PROCESS / FROZEN / PLANNED / SETUP / PM / DOWN / BLOCKED`），生产事件包含 `load_id`、`lot_members`（按批记录 `{lot_id, step_id, sequence, pass_count}`，支持跨产品/跨工序同 recipe 合批）、`lot_ids`、`logical_recipe_id`、`starts_at_ms`、`ends_at_ms`、`aux_resource_ids`、组批/插队标注与 `reason_code`。 | 必须 |
| **`REQ-F-09`** | **`where-next`（批次流向计划）**：按批次输出视界内的有序轨迹 `lot_plans[]`（`LotTimelineEvent` 列表，覆盖生产段、`SKIPPED` 与 `TRANSFER`），写明下一站目标机台/腔体/机群、承诺级别（`EXECUTING / LOCKED / ADVISORY`）、预计到达及开工/完工时间、搬送优先级，以及物理二次搬送标记（含原因码）与违规改派标记。 | 必须 |
| **`REQ-F-10`** | **双视图一致性校验**：`validate` 必须核对 `what-next` 与 `where-next` 严格一致——机台时间轴里排到的每一个生产实例 `(lot_id, step_id, pass_count)`，必须和 `lot_plans` 里的目标机台、腔体、`load_id`、计划起止时间、事件类型完全对应（支持返工重入同一步）。 | 必须 |
| **`REQ-F-11`** | **Q-time 审计与未排清单**：输出每个活跃及视界内打开 Q-time 窗口的预测松弛与审计状态（`SAFE / AT_RISK / VIOLATED_NEW / BREACHED_AT_CUT / HELD / LIVE_AT_HORIZON`），以及所有未排入窗口的批次实例 `(lot_id, step_id, pass_count)` 及其具体原因码与阻塞约束行 id。 | 必须 |
| **`REQ-F-12`** | **变更对比、计划变动率与决策出处**：输出相对上一版计划的近期窗口变动率 `nervousness`（基于公共待排交集与 Kendall-tau）、全视界变动率、物理二次搬送次数、解冻数、外置统一评分 `objective_value`、预期 KPI，以及符合 explain 三档证据规范（`recorded / attributed / unknown`，与 `resilimes/optimize/explain_bridge.py` 统一）的求解来源、退回原因、求解耗时/gap、权重哈希和绑定约束。 | 必须 |

### 3.3 多解法接入与约束优先原则
| 编号 | 要件说明 | 优先级 |
|---|---|---|
| **`REQ-F-13`** | **统一无状态排程接口**：所有排程解法统一实现 `schedule(ScheduleInput) -> ScheduleOutput`，求解期间仅读取不可变 `ScheduleInput` 与共享只读缓存，禁止访问仿真器 `_Sim`、实时流或外部可变状态。 | 必须 |
| **`REQ-F-14`** | **平等支持三类解法**：架构原生支持以下三类解法，并可在同一批离线断面上公平对照：<br>1) 规则 / 多目标启发式；<br>2) 全厂启发式 + Top-K（默认 5 个在线可用）瓶颈机群/Q-time 链精确优化（CP-SAT `int64` 毫秒子窗分解）；<br>3) **带硬约束动作掩码与软加权的 DRL 独立全厂解法**（基于候选级/置换不变打分网络驱动前推构造或动态调权，非法及必然违反硬 Q-time 的动作在输出前被掩码屏蔽，无可用动作时退回规则基线）。 | 必须 |
| **`REQ-F-15`** | **硬约束优先与 Pareto 分析**：方案评选采用字典序——先检查 Q-time 违规 ≤ 默认基线，再比较准时率、吞吐量与周期时间；同时保留多目标 Pareto 前沿分析数据。 | 必须 |

### 3.4 滚动重排
| 编号 | 要件说明 | 优先级 |
|---|---|---|
| **`REQ-F-16`** | **周期与事件混合触发及防风暴**：支持默认每 `300_000 ms`（5 分钟）周期重排，并支持 `expiry`、`tool_down`、`qtime_slack`（边沿触发）、`deviation_burst`（自上次触发后增量计数）、`wip_cap`、`manual` 6 类事件触发重排；控制器采用单飞锁避免并发重入风暴。触发条件是周期、故障、人工，不是每一次机台完工。 | 必须 |
| **`REQ-F-17`** | **计划有效期与变动抑制**：`ScheduleOutput` 带有有效期 `valid_until_ms`（默认 `issued_at_ms + 900_000`）和 `input_hash`。重排产生新计划时，若相对上一版在近期窗口内的计划变动率 `nervousness > 0.4`，仅当外置统一评分净改善达到 `min_improve`（默认相对改善 `>= 2%` 且新 Q-time 违规严格不增加）并通过硬约束校验时才替换旧计划；拒收时旧版按 `max(valid_until_ms, as_of_ms + 300_000)` 续期（上限 `max_renewals = 3`），避免计划摇摆与有效期滚雪球。 | 必须 |
| **`REQ-F-18`** | **计划视图与重排**：排程不感知求解期间的工厂实时变化。`what-next` / `where-next` 从有效 `ScheduleOutput` 读出。现场事实变化、计划过期或人工要求时，重新切断面并再排一次。 | 必须 |

补遗续编 REQ-F-19..27，见 [01_REQUIREMENTS_ADDENDUM.md](./01_REQUIREMENTS_ADDENDUM.md)。

---

## 4. 物理约束要件（Constraint Requirements）

v1 的约束判定语义统一以 [CONSTRAINT_MECHANISMS.md](../../design/CONSTRAINT_MECHANISMS.md) 为准。所有约束校验共同遵守 4 条基础规则：
1. **三值可行性**：候选判定返回 `allowed`、`denied` 或 `unknown`。缺失主数据不得静默按 `allowed` 放行；生产排程将 `unknown` 按 `denied` 处理，并在报告中单独计数。
2. **半开区间 `[start, end)`**：加工、PM 与资源占用统一按半开区间计算，前一事件在 `t` 结束与后一事件在 `t` 开始不算重叠。
3. **重复实例带 `instance_id` / `pass_count`**：返工、分支、Q-time 窗口、PM 周期等重复发生的约束与工序必须带独立实例标识，不得只检查首次出现。
4. **统一可行性判定口径**：规则构造、启发式、CP-SAT、DRL 动作掩码与独立校验器对同一状态下的同一候选动作必须给出一致判定。

v1 必须完整建模并在输入/输出校验器中强制核对以下 **10 类物理约束**。每类对应机制与约束表行，精确边界见第 3 册：

| 编号 | 约束类别 | 对应机制 | 校验规则 |
|---|---|---|---|
| **`REQ-C-01`** | **设备 E10、多腔并行与端口容量** | M01 `eligibility.tool_mode`、M04 `capacity.parallel_batch` | 机台 `e10_state ∈ {PRD, SBY}` 且非排除端口；单腔/单管 `(tool_id, unit_id)` 同一时刻最多加工 1 个 Load，整机 `tool_id` 同时加工 Load 数 `<= max_parallel_count`（默认 `1`）；任何 Load 不得与 `unavailable_windows` 重叠；`IN_PROCESS` 不可抢占；冻结区 FOUP 数 `<= 可用进料端口数 + internal_carrier_buffer_capacity`。 |
| **`REQ-C-02`** | **工序先后与搬送时间** | M02 `window.hold` / `window.release`、M03 `route.order_skip` / `route.rework_return` | 同一批次的后道工序开工不得早于前道完工 + 搬送时间；`IN_TRANSIT` 批次不得早于 `earliest_ready_at_ms` 开工；返工遵循 `rework_rules` 入口/返回顺序。 |
| **`REQ-C-03`** | **冻结区遵守** | 数据层初始条件（冻结占用，不进约束表） | 通过核验继承下来的 `frozen_loads` 不得被随意改派，仅允许按 **8 类原因**（含 `manual_override`）显式解冻，或按既有规则进行合法插队（`hot_insert` / `qtime_insert`）。 |
| **`REQ-C-04`** | **Q-time 三态硬约束** | M09 `timelag.qtime` | `OPEN_FEASIBLE` 的硬窗口不得产生新违规（`VIOLATED_NEW = 0`）；`UPCOMING_CHAIN` 遵守时间差上限及入口在制上限 `release_caps`；`OPEN_BREACHED` 触发告警，未 Hold 时仍作为合法排程对象流转，优先级严格低于所有 `OPEN_FEASIBLE` 硬窗口、高于普通批次。 |
| **`REQ-C-05`** | **PM 日历不跨越** | M02 `window.planned_pm` | 任何生产或换型事件须遵守维护窗口声明的 `semantics_flag`（默认 `no_overlap_window`，不得与固定 PM 窗口重叠）。 |
| **`REQ-C-06`** | **机台资格、禁用、气体与号机记忆** | M01 `eligibility.qualification` / `eligibility.inhibit`、M05 `tool_state.consumable`、M07 `dedication.linked_steps` | 分配机台及腔体必须通过 `tool_recipe_capability`、气体能力、`remembered_tools` 号机记忆与 `inhibit_rules`（完整支持 8 种键型及 `sub_lot_type`）/`inhibit_exceptions` 综合判定（返回 `allowed`）。候选机台清单由 `dataplat` 整理后写入断面；`judge` 只查表。当号机记忆指向的机台处于 `UDT / ENG / NST` 或不可用时长超过 `repin_down_threshold_ms`（默认 `0 ms`）时，允许按 M07 改绑同机群可用合格机台并记录改绑证据。 |
| **`REQ-C-07`** | **顺序相关换型（Setup）与间隔（Interval）** | M05 `tool_state.setup` | 相邻 Load 须同时计入前序工艺间隔 `interval_time_ms`（非零时生成 `event_kind="BLOCKED", reason_code="process_interval"` 块紧接前序完工）与换型时间 `setup_ms`（recipe 变化时查 `setup_times`，首单结合机台子单元 `last_logical_recipe_id` 判断，非零时生成独立 `SETUP` 块紧接后序开工），满足 `next.starts_at_ms >= prev.ends_at_ms + interval_time_ms(prev) + setup_ms(prev, next)`；缺换型边判 `unknown`（生产按 `denied` 处理，绝不默认放行）。 |
| **`REQ-C-08`** | **炉管合批（Batch）** | M04 `batch.lot_limit` / `batch.wafer_limit` | 同一批次 Load 内所有 Lot 的 recipe 必须相同、数量满足 `batch_min_lots <= len(lot_ids) <= max_batch_lots` 且 `sum(wafer_count) <= max_batch_wafers`（`route_steps` 可覆盖工序级上下限；达到最大等待时间仍不满批开炉须标注 `min_not_met`），开工不早于组内最晚就绪时间。 |
| **`REQ-C-09`** | **辅助资源 / 光罩互斥与挂载上限** | M10 `aux.*` | 同一物理 `aux_resource_id` 同一时刻最多在 1 台机台上使用；跨机台换装计入 `mount_ms`；任一时刻机台同时挂载数 `<= tools.aux_inventory_capacity`。 |
| **`REQ-C-10`** | **路径级搬送能力与禁行** | M11 `transfer.route_deny` / `transfer.capacity` | 批次跨位置移动不得使用 `is_prohibited=true` 的路径，且同一路径同时在途批次数不得超过 `capacity_limit`；缺路径边判 `unknown`（生产按 `denied` 处理）。 |

补遗续编 REQ-C-11..15，见 [01_REQUIREMENTS_ADDENDUM.md](./01_REQUIREMENTS_ADDENDUM.md)。

---

## 5. 异常与降级要件（Exception & Degradation Requirements）

| 编号 | 异常情况 | 系统处理规则 |
|---|---|---|
| **`REQ-E-01`** | **断面时刻已违约的 Q-time（`OPEN_BREACHED`）** | 任意硬窗进入 `OPEN_BREACHED` 时立即记录告警诊断码 `WARN_CUT_QTIME_BREACHED` 并在 `qtime_audit` 标为 `BREACHED_AT_CUT`。默认模式（`soft_penalty`）：只要批次未被 Hold，继续作为合法排程对象流转，不送入精确求解器硬约束（避免整厂无解），但仍保持同批次其余 `OPEN_FEASIBLE` 子窗为硬约束，且调度优先级严格低于所有 `OPEN_FEASIBLE` 硬窗口、高于普通批次；通过 `CutConfig` 可切换为 `auto_hold` 模式（任意硬窗违约自动转 `HELD` 等待工艺处置）。 |
| **`REQ-E-02`** | **未知修复时间的故障停机（UDT）** | 拿不到预计修复时间（ETR）时，按保守原则将该机台在整段视界 `[as_of_ms, as_of_ms + horizon_ms)` 内标记为不可用，并记录 `WARN_CUT_UDT_UNKNOWN_ETR`。 |
| **`REQ-E-03`** | **在制完工上报延迟** | `IN_PROCESS` 的预计完工时刻早于 `as_of_ms` 时，不产生负剩余时间，按 `as_of_ms + overrun_grace_ms`（默认 `60_000 ms`）估算释放时刻并记 `WARN_CUT_IN_PROCESS_OVERDUE`；若连续逾期超过 `max_overdue_ms`（默认 `1_800_000 ms`），额外记录 `WARN_CUT_IN_PROCESS_STALLED` 提示人工核查。 |
| **`REQ-E-04`** | **脏数据三级处置** | - **Warning**：可安全补算或告警的异常（如 plan 基线缺个别新释放批次按自带交期补算、priority 人工覆盖已过期、`IN_PROCESS` 预计完工逾期、`UDT` 缺 ETR 保守锁定、已开 Q-time 进入 `OPEN_BREACHED`），按显式规则处理并记录告警码；**缺失硬约束主数据（如换型边、搬送路径、气体定义）不属于 Warning，必须判 `unknown` 并在生产按 `denied` 拦截**；<br>- **Exclusion**：单个批次不可排（如无限期或视界外解挂的 `HELD`、无合格机台 `no_eligible_tool`、关键主数据缺失导致 `unknown_constraint`），移出可排集合并写明原因；<br>- **Fatal**：全局状态矛盾（同一批次同时在两台机台 `IN_PROCESS`、步骤号越界、时间出现 NaN 或负区间、位置树成环、主键重复），拒绝生成断面，继续沿用上一版有效计划。 |
| **`REQ-E-05`** | **求解超时、无解或运行异常** | CP-SAT 超时/无解，或 DRL 动作全部被约束掩码拦截、运行抛错时，自动退回启发式/默认规则基线，并在 `PlanProvenance` 写明 `source="fallback"` 及 `fallback_reason`，不中断运行。 |

---

## 6. 非功能要件（Non-Functional Requirements）

| 编号 | 类别 | 具体要求 |
|---|---|---|
| **`REQ-NF-01`** | **计算耗时上限** | 在基准机器（i7-12700K CPU）上，针对 SMT2020 全厂 `24h` 滚动视界（CP-SAT 精解子窗 `4h–8h`）：<br>- 断面构建（`CutBuilder`）：`< 100 ms`（通过只读主数据缓存与基线缓存引用避免重复拷贝全路线）；<br>- 启发式或 DRL 全厂 `24h` 排程：Python 参考实现 `< 2.0 s`（迁 Rust 后端后目标 `< 500 ms`）；<br>- 瓶颈 CP-SAT 子窗求解：`< 2.0 s`（硬时限可配置）。 |
| **`REQ-NF-02`** | **确定性与离线重放** | 同一份 `ScheduleInput` JSON、同一只读主数据/基线版本、同一排程器配置与随机种子，输出逐位一致的 `ScheduleOutput` 与 `input_hash`；任意一次排程均可落盘并离线重放。 |
| **`REQ-NF-03`** | **缺失值与零值分离** | 所有数值与约束字段严格区分 `None`（无此约束或未知）与 `0` / `0.0`（正好到期或为零），不允许混用。 |
| **`REQ-NF-04`** | **既有基线零漂移** | 默认未开启新排程器时，`pytest`（`plan` 与 `strict_qtime` 双模式）、7 天 `kpi-baseline` 及 48 小时 `benchmark_ci_lock.json` 必须全部通过且 KPI 逐位不变。锁定数字：71 条可避免 Q-time 违规、29/29/13、486.7 完工、82.12% 准时、48h 118/280。 |
| **`REQ-NF-05`** | **单向依赖边界** | 新核模块不得反向导入 `resilimes.smt.simulate`（仅 `dataplat/adapters/` 允许单向适配）；`resilimes.explain` 保持独立可安装，不得反向依赖 `schedule` 或 `optimize`。生产包在对拍完成前不得导入新核。 |
| **`REQ-NF-06`** | **代码规范与安全** | `ruff check`、`ruff format --check`、`mypy` 全部通过；断面文件和日志中不得出现任何环境变量密钥或令牌；公开文档与代码不得包含旧源系统专有标识。 |
| **`REQ-NF-07`** | **实验种子管理** | 算法开发与调参只使用开发种子 `1–5`（RL 训练仅用 `3–5`）；严禁使用保留种子 `6–8` 和已曝光/已使用的留出种子 `9–18`。 |

---

## 7. 发布验收标准（阶段 10 验收条件）

| 编号 | 验收项 | 对应要件 |
|---|---|---|
| **`ACC-01`** | 需求、设计、场景与测试用例的追溯矩阵（RTM）覆盖率达到 100%，各阶段文档均已评审定稿。 | 全部 `REQ-*` |
| **`ACC-02`** | `ScheduleInput` 与 `ScheduleOutput` 单元测试及属性测试 100% 通过（涵盖 JSON 往返、哈希稳定性、`what-next`/`where-next` 双射一致性（含返工重入）、**10 类物理约束校验**、三级异常处理）。 | `REQ-F-01~12`, `REQ-C-01~10`, `REQ-E-01~05` |
| **`ACC-03`** | SMT2020 影子断面合成适配器在 24h 全厂 5 分钟节拍上全部通过 `validate_input()`，单次断面构建平均耗时 `< 100 ms`。 | `REQ-NF-01`, `REQ-NF-02` |
| **`ACC-04`** | 默认路径双模式测试（`plan` / `strict_qtime`）、7 天 `kpi-baseline` 与 48 小时 `benchmark_ci_lock` 逐位零漂移，`ruff` 与 `mypy` 全通过。 | `REQ-NF-04`, `REQ-NF-05`, `REQ-NF-06` |
| **`ACC-05`** | 至少一种基于标准契约的 opt-in 滚动排程器跑通开发种子 `1–5` 的 24h 全流程统合测试，满足 Q-time 违规 ≤ 默认基线，并产出可供 explain 读取的离线重放包。 | `GOAL-03`, `GOAL-04`, `REQ-F-13~18` |

补遗验收锚点：REQ-F-19 全链、REQ-F-20 48h 对拍、REQ-F-24 独立复算。对拍未通过前，不得把 `schedule()` 写成已交付的工厂排程器。
