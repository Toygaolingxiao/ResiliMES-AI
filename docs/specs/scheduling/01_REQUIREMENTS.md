# 01 · 排程核心要件定义书（Requirements Definition）

- **文档编号**：`SCHED-RD-v1.0`
- **日期**：2026-12-13
- **状态**：待评审确认（阶段 1：要件定义）
- **分支**：`feat/scheduling-io-contract`
- **开发流程**：V-Model 10 阶段（本文件对应阶段 1，对应阶段 10 发布验收）
- **关联文档**：`docs/PRODUCT_ARCHITECTURE.md`、`docs/ARCHITECTURE_LAYERS.md`、`docs/design/OPTIMIZATION_ARCHITECTURE.md`、`docs/design/CONSTRAINT_SEMANTICS.md`、GitHub Issue #138 / #170 / #176 / #177 / #202 / #207

---

## 1. 背景与目标

目前 ResiliMES-AI 的排程与优化代码直接读写仿真器 `_Sim` 的内部数组，缺少统一的初始状态快照和标准的输入/输出接口。这导致几个实际问题：不同算法各自读取零散字段、Q-time 违规无法控制、排程过程难以复现，也无法脱离仿真器独立运行。

本阶段要明确 v1 排程核心的业务目标与边界：

| 编号 | 目标 | 验证标准 |
|---|---|---|
| **`GOAL-01`** | **建立自洽、可复现的初始断面裁定流程** | 每次排程前，先把实时状态整理成一份不可变、带哈希校验的 `ScheduleInput`，避免在途批次被误当成已到达队列、避免抢占正在加工的批次、避免脏数据导致求解失败。 |
| **`GOAL-02`** | **提供 `what-next` 与 `where-next` 双视角输出** | `ScheduleOutput` 同时输出机台视角的作业队列（`what-next`）和批次视角的流向计划（`where-next`），两者数据严格一致，既供实时派工使用，也能减少二次搬送并方便单批次追踪。 |
| **`GOAL-03`** | **支持多种排程解法平等接入与同台对照** | 同一套 `ScheduleInput -> ScheduleOutput` 接口同时支持：规则/启发式、全厂启发式 + 瓶颈/Q-time 精确优化（CP-SAT）、以及带硬约束动作掩码和软加权的深度强化学习（DRL）全厂解法。 |
| **`GOAL-04`** | **以 Q-time 作为不可突破的硬约束底线** | 任何新排程方案在开发集上必须满足 **Q-time 违规次数 ≤ 默认基线**，在此前提下再比较准时率、吞吐量、周期时间与多目标 Pareto 前沿。 |
| **`GOAL-05`** | **便于向真实工厂演进，且不影响现有基线** | 数据模型以 SMT2020 真实字段为基础，兼容 Sample 车间，预留外部 ID 和主数据版本号；默认派工路径及既有回归测试结果保持逐位不变。 |

---

## 2. 范围界定（Scope）

### 2.1 本期纳入（v1 In-Scope）
- **`SCOPE-IN-01` 覆盖范围与解法**：断面覆盖全厂所有机群（SMT2020 为 106 个机群 / 1,313 台机台 / 2,156+ 在制批次）。支持全厂启发式 + Top-K 瓶颈/Q-time 精确求解，也支持带硬约束掩码与软加权的 DRL 独立输出全厂排程。
- **`SCOPE-IN-02` 交付形态**：纯 Python 排程核心库（`resilimes/scheduling/`）、SMT2020 仿真孪生适配器、离线断面录制与回放工具，以及可供 P5 解释与可视化模块直接读取的输出格式。
- **`SCOPE-IN-03` 数据源**：以 SMT2020 真实字段为基础，兼容 Sample 车间（`domain/models.py`），并预留外部 ID、SEMI E10 设备状态和主数据版本号字段。
- **`SCOPE-IN-04` P2 与 P3 联动**：在代码库和仿真孪生中实现 P2 滚动计划 → P3 优先按队首派工、现场异常时按本地规则改派并记录 9 类偏离原因码、偏离过多时触发重排的完整反馈回路。

### 2.2 本期不纳入（v1 Out-of-Scope，留待 v1.1 / v2）
- **`SCOPE-OUT-01`**：P3 独立部署的高可用 HTTP `what-next` / `where-next` 在线服务（主备切换、跨进程分布式幂等队列）。v1 的接口设计须为其做好准备。
- **`SCOPE-OUT-02`**：操作员排班池（Operator Pool）人数限制。
- **`SCOPE-OUT-03`**：物料与化学品的实时扣减及缺料挂起（Material / BOM）。
- **`SCOPE-OUT-04`**：AMHS 搬运小车逐车调度与轨道拥堵仿真模型（v1 支持路径级搬送时长、禁止搬送路径与并行搬送容量上限 `capacity_limit`，并在 `where-next` 中输出 `TRANSFER` 段与目标端口）。
- **`SCOPE-OUT-05`**：真实工厂 SAP PP 或第三方 MES 的私有字段，以及 Kafka / SECS-GEM 实时消息接入。

---

## 3. 功能要件（Functional Requirements）

### 3.1 初始断面裁定
| 编号 | 要件说明 | 优先级 |
|---|---|---|
| **`REQ-F-01`** | **统一时间基准与分级视界**：运行态时间戳与时长统一采用相对 `epoch_utc` 的 `int64` 毫秒（`*_ms`）；版本号采用 `YYYYMMDDHHMMSS_mmm`，辅以全厂 `input_hash` 与机群 `group_state_hash`。全厂排程视界默认 **`24h`**（可配 `24h–72h`）；瓶颈 CP-SAT 精确求解子窗默认 `4h–8h`；冻结区默认 `2 loads` 或 `30 min`（先到为准）。 | 必须 |
| **`REQ-F-02`** | **批次五态互斥判定**：每个活跃批次在断面中必须归入唯一状态：`IN_PROCESS`（在制）、`IN_TRANSIT`（在途）、`WAITING`（待加工）、`HELD`（挂起）、`REWORK`（返工）。`IN_PROCESS` 锁定当前机台直至预计完工释放，不得抢占；`IN_TRANSIT` 在预计到达时刻 `earliest_ready_at_ms` 之前不可开工，但可参与前瞻排程和合批等待判断。 | 必须 |
| **`REQ-F-03`** | **冻结区继承与 8 类显式解冻**：存在上一版有效计划时，自动移除已开工或已完工的冻结项，逐条核验其余冻结项。若触发 `tool_down`、`pm`、`qtime_emergency`、`hot_lot`、`hold`、`eligibility`、`manual_override`（外部人工有效指令覆盖）、`other` 8 类原因之一，必须显式解冻并写入 `UnfreezeEvent`，其余保持锁定。 | 必须 |
| **`REQ-F-04`** | **设备状态与可用日历**：设备状态采用 SEMI E10 六态（`PRD / SBY / SDT / UDT / ENG / NST`），记录当前及 `SBY` 上一炉的 `recipe` 与工艺气体（未知为 `None`）、当前挂载辅助资源、机台释放时刻 `free_at_ms`，以及窗口内按时间排序合并后的不可用区间 `unavailable_windows`（PM 与停机）。 | 必须 |
| **`REQ-F-05`** | **Q-time 三态判定**：窗口内相关的 Q-time 窗口必须分为三类：`OPEN_FEASIBLE`（已开始计时且仍有机会满足，作为硬约束）、`OPEN_BREACHED`（断面时刻已无法挽回，单独列出以免求解器报整厂无解）、`UPCOMING_CHAIN`（窗口内即将打开的单窗、嵌套、链式或重叠约束），并汇总每条 `chain_id` 当前在链内的批次数量。 | 必须 |
| **`REQ-F-06`** | **次级资源与机群在制汇总**：通过只读主数据缓存按需查询机台资格与禁用（扣除 `inhibit`、应用例外与专用机台限制），并在断面阶段汇总光罩等辅助资源占用与换装时间，以及各机群当前的在制数、排队工时、瓶颈负荷比和目标在制数（解决此前下游饥饿因子恒为 0 的问题）。 | 必须 |
| **`REQ-F-07`** | **接收上游计划与优先度**：显式读入 P1 `PlanningBaseline`（`step_due`、`latest_start` 及基线哈希）、P4 `PriorityView`（`band`、`urgency_key`、人工覆盖及过期时间）、入口在制上限 `release_caps` 以及带版本号和哈希的 `WeightProfile`。 | 必须 |

### 3.2 双视角输出（`what-next` & `where-next`）
| 编号 | 要件说明 | 优先级 |
|---|---|---|
| **`REQ-F-08`** | **`what-next`（机台作业时间轴）**：按机台输出有序的 `ToolScheduleEvent` 列表（覆盖 `IN_PROCESS / FROZEN / PLANNED / SETUP / PM / DOWN / BLOCKED`），生产事件包含 `load_id`、`lot_ids`、`step_id`、`logical_recipe_id`、`starts_at_ms`、`ends_at_ms`、`aux_resource_ids`、组批/插队标注与 `reason_code`。 | 必须 |
| **`REQ-F-09`** | **`where-next`（批次流向计划）**：按批次输出窗口内的流向计划（`LotRoutePlan`），写明下一站目标机台/机群、是否冻结归属、预计到达及开工/完工时间、搬送优先级（如 Q-time 直达或进缓冲），以及相比上一版是否更换了目标机台（用于统计和控制二次搬送）。 | 必须 |
| **`REQ-F-10`** | **双视图一致性校验**：输出校验器必须核对 `what-next` 与 `where-next` 完全一致——机台队列里排到的每一个 `(lot, step)`，必须和批次流向表里的目标机台、计划时间、冻结标记完全对应。 | 必须 |
| **`REQ-F-11`** | **Q-time 审计与未排清单**：输出每个活跃及未来 Q-time 窗口的预测松弛与状态（`SAFE / AT_RISK / VIOLATED_NEW / BREACHED_AT_CUT / HELD`），以及所有未排入窗口的批次及其具体原因码。 | 必须 |
| **`REQ-F-12`** | **变更对比、计划变动率与决策出处**：输出相对上一版计划的变动率 `nervousness`、改派批次数、解冻数、预期 KPI，以及符合 P5 三档证据规范（`recorded / attributed / unknown`）的求解来源、退回原因、求解耗时/gap、权重哈希和绑定约束。 | 必须 |

### 3.3 多解法接入与约束优先原则
| 编号 | 要件说明 | 优先级 |
|---|---|---|
| **`REQ-F-13`** | **统一无状态排程接口**：所有排程解法统一实现 `Scheduler.schedule(ScheduleInput) -> ScheduleOutput`，求解期间禁止访问仿真器 `_Sim` 或外部可变状态。 | 必须 |
| **`REQ-F-14`** | **平等支持三类解法**：架构原生支持以下三类解法，并可在同一批离线断面上公平对照：<br>1) 规则 / 多目标启发式；<br>2) 全厂启发式 + Top-K 瓶颈机群/Q-time 链精确优化（CP-SAT 分解）；<br>3) **带硬约束动作掩码与软加权的 DRL 独立全厂解法**（基于候选级/置换不变打分网络驱动前推构造或动态调权，非法及必然违反硬 Q-time 的动作在输出前被掩码屏蔽，无可用动作时退回规则基线）。 | 必须 |
| **`REQ-F-15`** | **硬约束优先与 Pareto 分析**：方案评选采用字典序——先检查 Q-time 违规 ≤ 默认基线，再比较准时率、吞吐量与周期时间；同时保留多目标 Pareto 前沿分析数据。 | 必须 |

### 3.4 滚动重排与 P2 / P3 分工
| 编号 | 要件说明 | 优先级 |
|---|---|---|
| **`REQ-F-16`** | **周期与事件混合触发**：支持默认每 `300s`（5 分钟）周期重排，并支持 `expiry`、`tool_down`、`qtime_slack`、`deviation_burst`、`wip_cap`、`manual` 6 类事件触发立即重排。 | 必须 |
| **`REQ-F-17`** | **计划有效期与变动抑制**：`ScheduleOutput` 带有有效期 `valid_until`（默认 `issued_at + 900s`）和 `snapshot_hash`。重排产生新计划时，若相对上一版的计划变动率 `nervousness > 0.4`，仅当目标净改善超过 `min_improve` 且通过硬约束校验时才替换旧计划，避免计划反复摇摆。 | 必须 |
| **`REQ-F-18`** | **P3 优先跟计划 + 现场否决权**：在计划有效期内，P3 优先执行 `what-next` 队首（并参考 `where-next` 减少二次搬送）；若现场不满足执行条件（未到达、机台突停、跨 PM、违反硬 Q-time、机台失格等），P3 有权改派并按本地规则执行，同时记录 9 类偏离原因码。计划过期或缺失时，P3 独立按本地规则运行，不停线。 | 必须 |

---

## 4. 物理约束要件（Constraint Requirements）

v1 的约束判定语义统一以 [CONSTRAINT_SEMANTICS.md](../../design/CONSTRAINT_SEMANTICS.md) 为准，所有约束校验共同遵守 4 条基础规则：
1. **三值可行性**：候选判定返回 `allowed`、`denied` 或 `unknown`。缺失主数据不得静默按 `allowed` 放行；生产排程/派工将 `unknown` 按 `denied` 处理，并在报告中单独计数。
2. **半开区间 `[start, end)`**：加工、PM 与资源占用统一按半开区间计算，前一事件在 `t` 结束与后一事件在 `t` 开始不算重叠。
3. **重复实例带 `instance_id`**：返工、分支、Q-time 窗口、PM 周期等重复发生的约束必须带独立 `instance_id`，不得只检查首次出现。
4. **统一可行性判定口径**：规则派工、启发式、CP-SAT、DRL 动作掩码与独立校验器对同一状态下的同一候选动作必须给出一致判定。

v1 必须完整建模并在输入/输出校验器中强制核对以下 **10 类物理约束**：

| 编号 | 约束类别 | 校验规则 |
|---|---|---|
| **`REQ-C-01`** | **设备 E10 可用性与不重叠** | 同一机台同一时刻最多加工 1 个 Load；任何 Load 不得与 `unavailable_windows` 重叠；`IN_PROCESS` 不可抢占。 |
| **`REQ-C-02`** | **工序先后与搬送时间** | 同一批次的后道工序开工不得早于前道完工 + 搬送时间；`IN_TRANSIT` 批次不得早于 `earliest_ready_at_ms` 开工。 |
| **`REQ-C-03`** | **冻结区遵守** | 通过核验继承下来的 `frozen_loads` 不得被随意改派，仅允许按 7 类原因显式解冻，或按既有规则进行合法插队（`hot_insert` / `qtime_insert`）。 |
| **`REQ-C-04`** | **Q-time 三态硬约束** | `OPEN_FEASIBLE` 的硬窗口不得产生新违规（`VIOLATED_NEW = 0`）；`UPCOMING_CHAIN` 遵守时间差上限及入口在制上限 `release_caps`；`OPEN_BREACHED` 单独标记处理。 |
| **`REQ-C-05`** | **PM 日历不跨越** | 任何 Load 的计划起止时间不得跨越固定 PM 的开始时间。 |
| **`REQ-C-06`** | **机台资格与禁用** | 分配机台必须通过 `tool_recipe_capability`、气体能力、号机记忆与 `inhibit_rules`/`inhibit_exceptions` 综合判定（返回 `allowed`）。 |
| **`REQ-C-07`** | **顺序相关换型（Setup）** | 相邻 Load 的 recipe 变化时须计入换型时间 `setup_ms`（首单结合机台子单元 `last_logical_recipe_id` 判断），并生成独立 `SETUP` 时间块占用机台。 |
| **`REQ-C-08`** | **炉管合批（Batch）** | 同一批次 Load 内所有 Lot 的 recipe 必须相同、数量满足 `[batch_min, batch_max]`（达到最大等待时间仍不满批开炉须标注 `min_not_met`），开工不早于组内最晚就绪时间。 |
| **`REQ-C-09`** | **光罩（Reticle）互斥** | 同一物理 `reticle_id` 同一时刻最多在 1 台光刻机上使用；跨机台换装计入 `mount_ms`。 |
| **`REQ-C-10`** | **路径级搬送能力与禁行** | 批次跨位置移动不得使用 `is_prohibited=true` 的路径，且同一路径同时在途批次数不得超过 `capacity_limit`。 |

---

## 5. 异常与降级要件（Exception & Degradation Requirements）

| 编号 | 异常情况 | 系统处理规则 |
|---|---|---|
| **`REQ-E-01`** | **断面时刻已违约的 Q-time（`OPEN_BREACHED`）** | 默认策略（模式 A）：允许继续流转，标为 `OPEN_BREACHED` 并施加高额软罚，不作为硬约束送入精确求解器（避免整厂无解）；通过 `CutConfig` 可切换为模式 B（自动转为 `HELD` 等待工艺处置）。 |
| **`REQ-E-02`** | **未知修复时间的故障停机（UDT）** | 拿不到预计修复时间（ETR）时，按保守原则将该机台在整段视界 `[as_of_ms, as_of_ms + horizon_ms)` 内标记为不可用，并记录 `WARN_CUT_UDT_UNKNOWN_ETR`。 |
| **`REQ-E-03`** | **在制完工上报延迟** | `IN_PROCESS` 的预计完工时刻早于 `as_of_ms` 时，不产生负剩余时间，按 `as_of_ms + overrun_grace_ms`（默认 `60_000 ms`）估算释放时刻，并记录 `WARN_CUT_IN_PROCESS_OVERDUE`。 |
| **`REQ-E-04`** | **脏数据三级处置** | - **Warning**：可安全补齐（如缺一条换型边取默认值、基线略过期），自动修正并记录；<br>- **Exclusion**：单个批次不可排（如已挂起 `HELD`、无合格机台 `no_eligible_tool`），移出可排集合并写明原因；<br>- **Fatal**：全局状态矛盾（同一批次同时在两台机台 `IN_PROCESS`、步骤号越界、时间出现 NaN），拒绝生成断面，继续沿用上一版有效计划或退回 P3 本地规则。 |
| **`REQ-E-05`** | **求解超时、无解或运行异常** | CP-SAT 超时/无解，或 DRL 动作全部被约束掩码拦截、运行抛错时，自动退回启发式/默认规则基线，并在 `PlanProvenance` 写明 `source="fallback"` 及 `fallback_reason`，不中断运行。 |

---

## 6. 非功能要件（Non-Functional Requirements）

| 编号 | 类别 | 具体要求 |
|---|---|---|
| **`REQ-NF-01`** | **计算耗时上限** | 在基准机器（i7-12700K CPU）上，针对 SMT2020 全厂 `24h` 滚动视界（CP-SAT 精解子窗 `4h–8h`）：<br>- 断面构建（`CutBuilder`）：`< 100 ms`；<br>- 启发式或 DRL 全厂 `24h` 排程：Python 参考实现 `< 2.0 s`（迁 Rust 后端后目标 `< 500 ms`）；<br>- 瓶颈 CP-SAT 子窗求解：`< 2.0 s`（硬时限可配置）。 |
| **`REQ-NF-02`** | **确定性与离线重放** | 同一份 `ScheduleInput` JSON、同一排程器配置与随机种子，输出逐位一致的 `ScheduleOutput` 与 `snapshot_hash`；任意一次排程均可落盘并离线重放。 |
| **`REQ-NF-03`** | **缺失值与零值分离** | 所有数值与约束字段严格区分 `None`（无此约束或未知）与 `0.0`（正好到期或为零），不允许混用。 |
| **`REQ-NF-04`** | **既有基线零漂移** | 默认未开启新排程器时，`pytest`（`plan` 与 `strict_qtime` 双模式）、7 天 `kpi-baseline` 及 48 小时 `benchmark_ci_lock.json` 必须全部通过且 KPI 逐位不变。 |
| **`REQ-NF-05`** | **单向依赖边界** | `resilimes.scheduling` 核心代码不得反向导入 `resilimes.smt.simulate`（仅 `adapters/` 目录允许单向适配）；`resilimes.explain` 保持独立可安装，不得反向依赖 `scheduling` 或 `optimize`。 |
| **`REQ-NF-06`** | **代码规范与安全** | `ruff check`、`ruff format --check`、`mypy` 全部通过；断面文件和日志中不得出现任何环境变量密钥或令牌。 |
| **`REQ-NF-07`** | **实验种子管理** | 算法开发与调参只使用开发种子 `1–5`（RL 训练仅用 `3–5`）；严禁使用保留种子 `6–8` 和已曝光/已使用的留出种子 `9–18`。 |

---

## 7. 发布验收标准（阶段 10 验收条件）

| 编号 | 验收项 | 对应要件 |
|---|---|---|
| **`ACC-01`** | 需求、设计、场景与测试用例的追溯矩阵（RTM）覆盖率达到 100%，各阶段文档均已评审定稿。 | 全部 `REQ-*` |
| **`ACC-02`** | `ScheduleInput` 与 `ScheduleOutput` 单元测试及属性测试 100% 通过（涵盖 JSON 往返、哈希稳定性、`what-next`/`where-next` 一致性、9 类物理约束校验、三级异常处理）。 | `REQ-F-01~12`, `REQ-C-01~09`, `REQ-E-01~05` |
| **`ACC-03`** | SMT2020 影子断面适配器在 24h 全厂 5 分钟节拍上全部通过 `validate_input()`，单次断面构建平均耗时 `< 100 ms`。 | `REQ-NF-01`, `REQ-NF-02` |
| **`ACC-04`** | 默认路径双模式测试（`plan` / `strict_qtime`）、7 天 `kpi-baseline` 与 48 小时 `benchmark_ci_lock` 逐位零漂移，`ruff` 与 `mypy` 全通过。 | `REQ-NF-04`, `REQ-NF-05`, `REQ-NF-06` |
| **`ACC-05`** | 至少一种基于标准契约的 opt-in 滚动排程器跑通开发种子 `1–5` 的 24h 全流程统合测试，满足 Q-time 违规 ≤ 默认基线，并产出可供 P5 读取的离线复演包。 | `GOAL-03`, `GOAL-04`, `REQ-F-13~18` |
