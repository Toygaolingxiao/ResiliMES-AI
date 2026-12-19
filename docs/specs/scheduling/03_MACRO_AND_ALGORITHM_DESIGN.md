# 03B · 全厂宏观运转与排程算法基本设计（Macro Operation & Scheduling Algorithms）

> **状态（2026-12-19）**：模块边界以 [`docs/ARCHITECTURE.md`](../../ARCHITECTURE.md) 为准。本文件补齐阶段 1–3 在 **全厂宏观流动控制（Macro）**、**具体排程算法逻辑（Rule / Batch / CP-SAT）** 与 **Macro–Micro 分层 DRL 架构** 上的设计空白，作为 [03_BASIC_DESIGN.md](./03_BASIC_DESIGN.md) 与 [03_BASIC_DESIGN_ADDENDUM.md](./03_BASIC_DESIGN_ADDENDUM.md) 的配套设计。约束层一律采用 `M01–M12` 机制与可配置约束表。`what-next` / `where-next` 是 `ScheduleOutput` 的两个视图。

- **文档编号**：`SCHED-MA-v1.0`（契约版本 `scheduling.io/v2`）
- **日期**：2026-12-19
- **关联文档**：[ARCHITECTURE.md](../../ARCHITECTURE.md)、[01_REQUIREMENTS.md](./01_REQUIREMENTS.md)、[03_BASIC_DESIGN.md](./03_BASIC_DESIGN.md)、[03_BASIC_DESIGN_ADDENDUM.md](./03_BASIC_DESIGN_ADDENDUM.md)、[04_DETAIL_DESIGN.md](./04_DETAIL_DESIGN.md)、[CONSTRAINT_MECHANISMS.md](../../design/CONSTRAINT_MECHANISMS.md)

---

## 1. 全厂宏观运转模型（Macro Multi-Timescale Operation）

半导体晶圆厂（SMT2020 基准：106 个机群、1,313 台机台、12 个区域、2,156+ 在制批次、242–583 步重入工艺路线）的排程不是孤立的“机台前挑 lot”，而是**四层时间尺度耦合的反馈控制系统**：慢层定目标与容量边界，快层消化现场随机扰动并把实际执行偏差回传慢层。

### 1.1 四层时间尺度运转总图

```mermaid
flowchart TB
    subgraph L0["日 / 周级: plan 长期计划"]
        P1["交期承诺 + 投料基线 + 全路线 step_due"]
    end

    subgraph L1["小时 / 班次级: priority + 宏观流控"]
        P4["priority PriorityView (急缓档位 + 人工覆盖)"]
        REL["投料控制 (虚拟负荷 / 防瓶颈饥饿)"]
        WIP["全厂 WIP 剖面平衡 + 动态瓶颈 DBR 标定"]
    end

    subgraph L2["5 分钟 / 事件级: schedule 短期滚动排程"]
        CUT["CutBuilder (7 步不可变断面)"]
        ENG["judge (M01-M12 统一三值判定)"]
        SOL["schedule (Rule / Hybrid CP-SAT / 分层 DRL)"]
        VAL["独立 validate + 外置评分 + 8 场景状态机"]
    end

    subgraph L3["计划视图"]
        VIEW["ScheduleOutput: what-next / where-next"]
        MCS["TRANSFER 段与目标机台"]
    end

    P1 -->|"step_due 缓存 + 投料池"| P4
    P1 -->|"投料计划"| REL
    P4 -->|"band + urgency_key"| CUT
    REL -->|"放行许可 + release_caps"| CUT
    WIP -->|"Top-K 瓶颈 + target_wip + 饥饿偏差"| CUT
    CUT --> SOL
    ENG --> SOL
    SOL --> VAL
    VAL -->|"ACTIVE 双视图计划 (带有效期)"| VIEW
    VAL -->|"锁定搬送计划"| MCS
    VIEW -->|"计划过期 / tool_down / 人工重排"| CUT
    HOSTFB["simhost 实绩汇总"] -->|"交期缺口/瓶颈漂移"| WIP
    WIP -->|"班次/日级交期缺口与产能偏差"| P1
```

### 1.2 各层运转节拍与防震荡机制

| 层级 | 触发节拍 | 决策对象 | 防震荡机制（避免上下层互打） |
|---|---|---|---|
| **plan 长期计划** | 每日 1 次（重大产能变动重算） | 投料池、全路线 `step_due` | 只接收日/班次级汇总缺口，不响应分钟级抖动 |
| **priority 优先度** | 随 plan 更新 + 人工事件覆盖 | `band`、`urgency_key`、人工覆盖 | 人工覆盖强制带 `override_expires_at_ms`，到期自动回退 |
| **宏观流控** | 每 30 分钟或每班次（可配与 schedule 同步计算） | 新投片放行许可、各机群 `target_wip`、Top-K 动态瓶颈集合 | 瓶颈进入/退出采用**滞回带（Hysteresis）**，禁止 5 分钟来回翻标签 |
| **schedule 短期排程** | 每 5 分钟 tick + 6 类事件触发 | 24h 全厂双视图计划（前 30 分钟 / 2 Load 冻结） | 单飞锁 + 15s/60s 合并冷却 + 近期 4h `nervousness > 0.4` 须净改善 `>= 2%` 才替换 |
| **计划视图** | 随计划发布 | `what-next` 与 `where-next` | 只读 ScheduleOutput；事实变化时重新切断面再排 |

### 1.3 三类典型大扰动的端到端跨层运转剧本

1. **剧本 A：瓶颈光刻机突发长时宕机（如 MTTR 约 11.8h）**
   - `t = 0`：机台进入 `UDT`，在制批次按 `DD-STA-07` 转 30 分钟返工 `HELD`；宿主上抛 `tool_down` 事件。
   - `t + 15 s`（`schedule` 事件触发）：合并窗口结束，`CutBuilder` 切出新断面（该机台在 ETR 未知时锁定整窗不可用，解冻原冻结项并记 `UnfreezeEvent(reason="tool_down")`）；`trigger_reason = "tool_down"` 跳过 `nervousness` 拦截，重算全厂 24h 计划并在 Top-K 瓶颈机群上跑 `4h` CP-SAT 重新分配负荷。
   - `t + 30 min`（宏观流控）：光刻机群有效产能下降导致负荷比 $\rho_g$ 上升，宏观流控收紧流经该机群产品的投片放行节拍（防前端盲目投料把 WIP 堆死在光刻前），并把预计交期缺口记入 `ScheduleFeedback` 供次日 `plan` 重算。
2. **剧本 B：高优急单 / Hot Lot 插入**
   - `priority` 下发带有效期的 `HOT/VIP` 覆盖；`schedule` 在下一次 5 分钟节拍（或 `manual` 触发）重排，允许合法插队（`hot_insert`），合批炉管启用较短的 `hot_batch_wait_ms`；但**严禁以牺牲已有 `OPEN_FEASIBLE` 硬 Q-time 为代价**（硬 Q-time 优先序仍高于普通 Hot 软加权）。
3. **剧本 C：某条 Q-time 链下游积压爆仓**
   - 当链在制突破 `release_caps[chain_id]` 或任一 `OPEN_FEASIBLE` 窗松弛跌破 `600_000 ms`，边沿触发 `wip_cap / qtime_slack`；`schedule` 起点准入前瞻（`M09` shield）主动暂停该链新批入链，同时在下游目标机群将 `OPEN_FEASIBLE` 提至最高优先级清空积压；若仍出现不可挽回违约（`OPEN_BREACHED`），立即发告警并按三级序降到 `OPEN_FEASIBLE` 之后流转，杜绝连锁雪崩。

### 1.4 工厂多系统全景集成架构（ERP / PLM / MES / EAP / AMHS / APS）

为避免真实工厂常见的“ERP、排程器、现场表格各自维护一套计划”的冲突，以下全景架构明确 ResiliMES 排程核心与工厂外围各系统的上下游数据流与单一正本归属：

```mermaid
flowchart LR
    subgraph Upstream["计划与工程主数据层"]
        DEM["需求预测 / 订单管理"]
        ERP["ERP / PP (正本: 订单数量与粗日程)"]
        PLM["PLM (正本: 产品 / BOM / 标准路线)"]
        PMM["设备保全 / QM (保养日历 / 品质放行)"]
    end

    subgraph ResiliMES["ResiliMES 排程核心"]
        P1["plan (日/周基线 + 投料池)"]
        P4["priority (急缓档位 + 人工覆盖)"]
        P2["schedule (正本: 有限能力机台顺序与起止时刻)"]
        VIEW["ScheduleOutput 计划视图 what-next / where-next"]
        P5["explain 与四维 KPI 看板"]
    end

    subgraph ShopFloor["现场执行与物流层"]
        MES["MES (正本: 实绩 / 进度 / 在制 / Hold)"]
        EAP["EAP / SECS-GEM (设备 E10 状态 / 端口态)"]
        AMHS["WMS / AMHS (在库 / 载具 / 搬送)"]
    end

    DEM -->|"需求与交期"| ERP
    PLM -->|"路线 / 配方 / 标准工时"| ERP
    PLM -->|"路线与约束主数据"| P2
    PMM -->|"PM 日历 / 品质放行"| P2
    ERP -->|"制造订单 / 投料计划"| P1
    P1 -->|"step_due 缓存 + 投料池"| P4
    P4 -->|"PriorityView"| P2
    P2 -->|"带有效期 ScheduleOutput"| VIEW
    VIEW -->|"计划视图 / TRANSFER 段"| MES
    MES <-->|"作业指示 / 设备实绩"| EAP
    MES <-->|"在库与搬运状态"| AMHS
    MES -->|"同时间点在制与设备快照 (事件/分钟)"| P2
    P2 -->|"日程变更与交期缺口反馈"| ERP
    P2 -->|"重放包与归因证据"| P5
    MES -->|"实绩与偏离统计"| P5
```

### 1.5 单一正本（System of Record）、主数据补正边界与同步照合

1. **按粒度划分单一正本（绝不双头写）**：
   | 业务域 / 粒度 | 单一正本（System of Record） | 协同系统职责 |
   |---|---|---|
   | 需求预测、制造订单数量与粗日程 | ERP / PP（及 plan） | schedule 仅提出日程变更建议，不擅自改订单数量 |
   | 产品、BOM、标准工艺路线 | PLM / 主数据管理 | schedule / MES 只读引用版本号 |
   | 有限能力机台顺序、起止时刻与换型矩阵 | schedule | MES / MCS 按计划视图执行；物理 Port 指派归 MCS |
   | 现场作业执行、批次实绩、在制与设备 E10 状态 | MES / EAP | schedule 仅消费不可变快照，不回写实绩 |
2. **主数据“正本 vs 排程侧补正”边界**：
   - 工艺路线、标准工时、换型矩阵的正式正本在 PLM / ERP / MES；但排程侧常需临时补正（如换型边补齐、合成适配器或站点配置）。
   - 所有排程侧补正必须显式标注 `source_kind`（如 `site_override` / `synthetic`）与有效期，纳入 `MasterDataRegistry` 审计，定期与主数据正本对账并按审批流程还原，防止两套主数据越跑越漂。
3. **同时间点成组同步与三项照合（`CutBuilder` 接入校验）**：
   - **同时间点原则**：制造订单状态、在制批次（WIP）与设备状态必须取同一 `as_of_ms` 成组进入断面（时间点错位会直接导致交期评估与可用产能失真）。
   - **接入三项照合**：每次同步进入 `CutBuilder` 前，核验 **件数（lot/tool 行数一致）**、**合计（总片数与在制汇总一致）**、**鲜度（各上游源时间戳与 `as_of_ms` 偏差 `<= max_skew_ms`）**；任一项越界即记告警或拒绝生成断面，按既定重送/回退手续处理，不带脏快照进入求解。

### 1.6 异常响应 4 级分层、重排发动权与四维并行评测

真实产线不能把所有异常都交给全自动全厂重排。系统按扰动影响半径将响应分为 4 级，并在 `RollingControllerStateMachine` 中提供可选的重排发动权开关：

| 响应层级 | 影响范围 | 执行动作 | 重排发动权 | 对应系统机制 |
|---|---|---|---|---|
| **L1 吸收** | 轻微延迟、单批到达小幅抖动 | 靠机群缓冲与在制吸收，**不改当前计划** | 自动（现场） | 现场消化 + 近期 `nervousness <= 0.4` 抑制 |
| **L2 局所自动重排** | 局部机台小修、一般偏离 | 仅在**冻结区外**重排顺序或改派同机群机台 | 自动（schedule） | `RollingController` 常规滚动生效（`DRAFT -> ACTIVE`） |
| **L3 承认重排** | 影响跨入冻结区、长时瓶颈宕机或导致关键订单交期变动 | schedule 自动算出候选计划与影响对比，进入 **`PENDING_APPROVAL`** 态，经计划担当确认影响范围后生效 | 人工确认（仿真/实验可设 `auto_approve=true`） | `RollingControllerStateMachine` 可选审批态 + `PlanDiff` 影响摘要 |
| **L4 主计划重算** | 产能缺口超出短期排程调节能力 | 调整订单交期、优先度或投料数量 | 计划部门 / plan / ERP | `ScheduleFeedback.due_shortfall_lots` 上报 plan 重算 |

**并行运行（Shadow Run）与四维 KPI 评测框架**：上线前及算法对照期，采用“新旧计划同快照并行运行、逐项记录差异原因”的验证方式，固定四维评估口径（在 Q-time 硬约束不恶化的前提下同表汇报）：
1. **交期**：视界内准时率（`on_time_pct`）、迟到批次数与加权迟到时间；
2. **计划稳定性**：单位周期重排次数、近期 4h `nervousness`、物理二次搬送率；
3. **现场操作负荷**：计划偏离率、人工改派与手修正次数；
4. **在制与周期**：平均在制（WIP）、制造周期时间（`cycle_time_h`）与日产出。

---

## 2. Macro 宏观流动与在制控制（L1 投料 + WIP 平衡 + DBR 瓶颈保护）

### 2.1 动态瓶颈识别与滞回保护（Moving Bottleneck DBR）

在重入晶圆厂中，瓶颈会随产品组合与机台 PM/宕机漂移。每轮重排在断面第 6 步对每个在线机群（`up_tool_count > 0`）计算扣除 PM 后的有效负荷比：

$$\rho_g = \frac{W_g^{\text{queue}} + \alpha \cdot W_g^{\text{inbound}}(H_{\text{look}})}{C_g^{\text{avail}}(H_{\text{look}})}$$

其中：
- $W_g^{\text{queue}}$：机群 $g$ 当前等待与在途队列折算合批后的标准加工总工时（ms）；
- $W_g^{\text{inbound}}(H_{\text{look}})$：未来前瞻窗 $H_{\text{look}}$（默认 `4h`）内上游 1–3 步预计流入机群 $g$ 的折算工时，$\alpha \in [0, 1]$ 默认 `0.5`；
- $C_g^{\text{avail}}(H_{\text{look}})$：机群 $g$ 在 $H_{\text{look}}$ 内全部在线机台扣除 `SDT / UDT / ENG / NST` 不可用区间后的总有效机时（ms）。

**滞回标定规则（防瓶颈集合抖动）**：
- 若机群 $g$ 上一轮不是瓶颈：仅当 $\rho_g \ge \rho_{\text{enter}}$（默认 `0.85`）进入候选瓶颈池；
- 若机群 $g$ 上一轮已是瓶颈：仅当 $\rho_g \le \rho_{\text{exit}}$（默认 `0.75`）才退出候选池；
- 从候选池按 $(\rho_g \text{ 降序}, W_g^{\text{queue}} \text{ 降序}, \text{family\_id 字典序})$ 取前 **Top-K（默认 `K = 5`）** 作为本轮瓶颈集合 $\mathcal{B}$，既送入 `HybridCpSatScheduler` 做精确优化，也作为 L1 投料与下游拉动的目标。

### 2.2 全厂 WIP 剖面平衡与下游饥饿/拥堵拉动项

为每个机群 $g$ 维护目标在制工时 $W_g^*$（默认由基线产能与目标缓冲时长计算：$W_g^* = \text{up\_tool\_count}_g \times B_g$，瓶颈机群缓冲 $B_g$ 默认 `2.0 h` 以防饥饿，非瓶颈默认 `0.75 h` 以控周期时间）。定义归一化 WIP 偏差：

$$\Delta W_g = \operatorname{clip}\!\left(\frac{W_g^{\text{queue}} - W_g^*}{\max(W_g^*, 1)},\ -1.0,\ +2.0\right)$$

- $\Delta W_g < 0$ 表示下游机群 $g$ **面临饥饿**（越接近 `-1.0` 越急需喂料）；
- $\Delta W_g > 0$ 表示下游机群 $g$ **已经拥堵**（上游继续猛推只会拉长等待与 Q-time 风险）。

上游工序选择候选批次 $i$（其下一站目标机群为 $g_{\text{next}}(i)$）时，将 $\Delta W_{g_{\text{next}}(i)}$ 直接纳入软评分拉动项：优先加工流向饥饿瓶颈的批次，暂缓流向已拥堵机群的非紧急批次。

### 2.3 L1 投料控制（Workload-Regulated Release）

针对等待放行的投片池（`lot_releases`），在默认透传模式之外提供 **Workload-Regulated（虚拟瓶颈负荷控制）** 策略（对应 `#170` L1，默认 opt-in，不影响既有基线）：
- 记产品 $p$ 全路线消耗各瓶颈机群 $g \in \mathcal{B}$ 的标准工时向量为 $L_{p,g}$；
- 当且仅当对所有瓶颈机群 $g \in \mathcal{B}$，当前在制在途累计待加工瓶颈工时 $V_g$ 满足 $V_g < V_g^{\text{cap}}$（目标工作负荷上限）或存在高优急单豁免时，放行下一批投片；否则推迟至下一次放行检视点，避免盲目投片导致全厂进入高 WIP、长 CT 的拥堵区。

---

## 3. Micro 具体排程算法基本设计

### 3.1 强规则排程器（`RuleScheduler`）完整 8 步决策管道

`RuleScheduler` 在 `StateWorkspace` + `ConstraintEngine`（`M01–M12`）上实现两档模式：
- **基础强规则模式**：在 `schedule` 内按 `G0–G7` 管道构造全厂计划。选批顺序与对照臂 [resilimes/dispatch/select.py](../../../resilimes/dispatch/select.py) 对拍可比；全部硬过滤走 `ConstraintEngine.check()`，不保留私有约束副本；
- **宏观增强模式（opt-in）**：在 `G6` 排序键中叠加 §2.2 的下游 WIP 饥饿/拥堵拉动项 $\Delta W_{g_{\text{next}}}$ 与 `M12` 软优先级罚分。

| 管道阶段 | 职责 | 对应机制 / 规则 |
|---|---|---|
| `G0` 冻结区过滤 | 若当前机台存在未履约 `FROZEN` 负荷，直接锁定该负荷；非冻结批次不得抢占（合法 `hot_insert / qtime_insert` 除外） | `M02` 固定区间 + `M04` 占用 |
| `G1` 就绪过滤 | 过滤 `earliest_ready_at_ms > now_ms`（含放行、在途、定时解挂 `hold_release_at_ms`）；全未就绪时返回最早 `wake_at_ms` | `M02` `earliest_start` |
| `G2` 候选截断与救援 | 队列深度超过阈值时按廉价键截断至 `candidate_cap`，同时无条件捞回低松弛批次与处于活跃 Q-time 窗内的批次 | 性能预算（`REQ-NF-08`） |
| `G3–G5` 统一三值硬过滤 | 批量调用 `ConstraintEngine.mask(candidates, state)`，一次性完成 `M01` 资格/禁用、`M02` PM 不跨越、`M03` 路线顺序与栈、`M04` 容量、`M05` 间隔/换型、`M07` 号机记忆及停机改绑、`M09` Q-time 截止与下游 EDF 起点准入、`M10` 光罩、`M11` 搬送；仅 `allowed` 进入后续排序，`unknown` 单独计数 | `M01–M11` 统一三值判定 |
| `G6` 合批与单件仲裁 | 若机台支持合批（`is_batch_tool`），按 §3.2 构造候选 Load（可跨产品/跨工序同 recipe 凑批，成员可取自截断外同 recipe 队列），对合批 Load 做联合 `ConstraintEngine.check()`，并与最优单件比较排序键 | `M04` 批上限 + §3.2 合批策略 |
| `G7` 三级硬优先序裁决 | 严格保证最终胜出者遵守三级优先序：**① `OPEN_FEASIBLE` 硬 Q-time（按剩余松弛升序） > ② `OPEN_BREACHED`（未 Hold 尽快流转） > ③ 普通批次**；同级内按分层排序键决胜 | `M09` + `M12` 软目标 |

**同级排序复合打分（`Score(i, m)`，越小越优先）**：

$$\text{Score}(i, m) = w_{\text{due}} \cdot \widetilde{\text{slack}}_i + w_{\text{setup}} \cdot \widetilde{\text{setup}}_{i,m} + w_{\text{wip}} \cdot \Delta W_{g_{\text{next}}(i)} + w_{\text{risk}} \cdot \text{risk}_i + \sum_{r \in \text{M12}} \text{penalty}_r(i, m)$$

其中各项均经基准尺度无量纲化，权重向量 $w$ 来自带版本号和哈希的 `WeightProfile`，支持静态配置或由 §4 的 Macro DRL 动态调节。

### 3.2 炉管合批等待与开炉策略（Batch Formation Policy）

对同 `logical_recipe_id` 的候选队列 $Q_r$（允许跨产品、跨 `step_id`，以 `lot_members` 保留逐批工序信息）：
1. **有效上下限**：$B_{\min} = \max(\text{step.batch\_min\_lots}, \text{tool.batch\_min\_lots})$，$B_{\max} = \min(\text{step.batch\_max\_lots}, \text{tool.max\_batch\_lots})$，同时受 `sum(wafer_count) <= max_batch_wafers` 约束。
2. **立即开炉条件（满足任一即开炉）**：
   - 满批：$|Q_r^{\text{ready}}| \ge B_{\max}$ 或总片数已达 `max_batch_wafers`；
   - 紧迫覆盖：组内存在 `OPEN_FEASIBLE` 硬 Q-time 批次且继续等待 $\Delta t$ 会使松弛低于安全阈值，或存在 `HOT/VIP` 批次且等待已达 `hot_batch_wait_ms`；
   - 达最大等待：队首已等时长 $\ge \text{batch\_max\_wait\_ms}$（满足 $B_{\min}$ 标 `"max_wait_ship"`，未满 $B_{\min}$ 标 `"min_not_met"`）；
   - 无可凑来料：根据 `inproc` 预测，未来 `batch_max_wait_ms` 内无同 recipe 在途/即将完工批次可到达。
3. **继续等待条件**：以上均不满足且预计在 `batch_max_wait_ms` 内有同 recipe 批次到达，则挂载精确 `WAKE` 事件到预计到达时刻或最大等待截止时刻（取较小者），不空耗 CPU。

### 3.3 瓶颈 `int64` 毫秒 CP-SAT 精确子问题数学模型（`HybridCpSatScheduler`）

在 `HeuristicScheduler` 产出全厂 `24h` 暖启动解后，针对 §2.1 选出的 Top-K 瓶颈机群 $\mathcal{B}$ 及关联 Q-time 链，在子窗 $[t_0, t_0 + H_{\text{exact}})$（默认 $H_{\text{exact}} = 14\_400\_000\text{ ms} = 4\text{ h}$）内**直接用 `int64` 毫秒**建立 CP-SAT 模型：

1. **集合与固定对象**：
   - 待优化 Load 集合 $\mathcal{J}$：窗内落入 $\mathcal{B}$ 的所有非在制 Load（v1 固定启发式预组好的 `lot_members`，避免 Lot→Batch 组合爆炸导致 2s 内不收敛）；
   - 候选机台槽位集合 $\mathcal{M}_j$：每个 Load $j \in \mathcal{J}$ 经 `ConstraintEngine` `M01/M07` 预筛后的合格 `(tool_id, unit_id)` 集合。
2. **决策变量（全 `int64` 毫秒）**：
   - 每个 Load $j$：开工 $s_j \in [r_j, t_0 + H_{\text{exact}}]$，完工 $e_j$；
   - 每个合格指派 $(j, m)$：存在布尔量 $x_{j,m} \in \{0,1\}$，可选区间 $I_{j,m} = \text{NewOptionalIntervalVar}(s_j, d_{j,m}, e_j, x_{j,m})$；
   - 同机台槽位上的顺序变量（用于序列相关换型与工艺间隔）：弧布尔量 $y_{i,j,m} \in \{0,1\}$（表示在槽位 $m$ 上 $j$ 紧接 $i$ 之后）。
3. **硬约束**：
   - **唯一指派**：$\sum_{m \in \mathcal{M}_j} x_{j,m} = 1$；冻结 Load 固定 $x_{j, m_{\text{frozen}}} = 1$；
   - **单腔不重叠与 PM 避让**：每个槽位 $m$ 上对所有 $\{I_{j,m}\} \cup \{\text{IN\_PROCESS}_m\} \cup \{\text{PM/DOWN}_m\}$ 施加 `AddNoOverlap`；多腔整机施加 `AddCumulative(capacity = max_parallel_count)`；
   - **顺序换型与工艺间隔（`M05`）**：若 $y_{i,j,m} = 1$，则 $s_j \ge e_i + \text{interval}_i + \text{setup}(i, j, m)$；
   - **工序先后（`M03`）**：同一批次在 $\mathcal{J}$ 内相邻两步满足 $s_{j_2} \ge e_{j_1} + \text{transfer}(j_1, j_2)$；
   - **硬 Q-time 窗（`M09`）**：对每条 `OPEN_FEASIBLE` 或窗内新开的硬 Q-time 实例 $(o, t, L)$，按锚点施加 $a_t - a_o \le L$（跨越 $\mathcal{B}$ 外部的步骤取启发式固定毫秒时间戳作为边界）；
   - **辅助资源互斥与挂载容量（`M10`）**：同一物理副本施加 `AddNoOverlap`，目标机台对 `MOUNT + IN_USE` 施加 `AddCumulative(capacity = aux_inventory_capacity)`。
4. **目标函数与接缝回填**：
   - 最小化线性组合（与外置 `score_schedule` 保持同向）：
     $$\min \sum_{j \in \mathcal{J}} w_{\text{tard}} \cdot \max(0, e_j - \text{step\_due}_j) + \sum_{i,j,m} w_{\text{setup}} \cdot \text{setup}(i,j,m) \cdot y_{i,j,m} + \sum_{j \in \mathcal{J}_{\text{breached}}} w_{\text{breach}} \cdot e_j + \sum_{j \in \mathcal{J}} w_{\text{stab}} \cdot \mathbb{I}(m_j \neq m_j^{\text{prev}})$$
   - 将暖启动启发式解写入 `AddHint`，硬时限 `2.0 s`；求解成功后锁定 $[t_0, t_0 + H_{\text{exact}})$ 内 $\mathcal{B}$ 的落位，调用 `RuleScheduler` 从接缝处重推下游非瓶颈步骤与 `4h` 之后窗口，送 `OutputValidator` 复核；若超时无解或异常，无缝退回暖启动解并写 `fallback_reason`。

---

## 4. Macro–Micro 分层 DRL 架构（GDPO / GRPO / PPO 论文主线）

### 4.1 为什么不把 DRL 直接做成纯黑盒 Micro 选批

在 1,313 台机台、2,156 批在制、强硬 Q-time 约束的 SMT2020 上，如果让小网络在每个机台空闲事件上直接选 lot（纯 Micro 端到端）：
1. 单个 24h rollout 要做数万次决策，信用分配（credit assignment）极长，2h 视界下准时率与 Q-time 组内方差几乎为零；
2. 动作空间高度受限，大量决策会被硬掩码筛成单选，策略表达空间反而被压缩；
3. 很难在 Q-time 零恶化前提下稳定战胜经过精细调优的强规则。

### 4.2 双轨对比架构（Track A 宏观调控为主，Track B 微观候选打分为对照）

两者共用同一 `Scheduler` 契约、同一 `M01–M12` 约束表、同一奖励尺度与 `12h/24h` 视界（开发种子 `1–5`，训练仅 `3–5`，严禁触碰 `6–18`）：

| 维度 | **Track A：Macro 分层调控 DRL（推荐论文主方法）** | **Track B：Micro 候选级掩码 DRL（消融对照）** |
|---|---|---|
| **决策层级与频率** | 每 `30 min` 或 `1 h` 决策一次（24h 仅 24–48 步，信用分配极清晰） | 瓶颈机群每次选批决策一次 |
| **状态表示** | 全厂宏观状态向量：Top-K 瓶颈负荷比 $\rho_g$、全厂 WIP 偏差 $\Delta W_g$、活跃 Q-time 松弛分位数、近窗换型占比、迟到趋势、合批满批率（严格带缺失掩码） | 置换不变 Set Encoder：候选批次特征矩阵（松弛、Q-time、换型、下游 $\Delta W$、合批进度）+ 缺失掩码 |
| **动作空间** | 连续/离散宏观控制参数：软目标权重组 $(w_{\text{due}}, w_{\text{setup}}, w_{\text{wip}}, w_{\text{risk}})$、瓶颈缓冲倍数 $B_g$、合批等待上限缩放系数、L1 投料松紧度 | 在 `ConstraintEngine.mask()` 的 `allowed` 子集上输出 logits 选批（`denied` 与 `unknown` 分维屏蔽） |
| **硬约束保障** | **100% 构造期硬安全**：所有动作经底层确定性 `RuleScheduler` + `M01–M12` 硬掩码（及可选 CP-SAT）落地，绝不产生非法排程 | 每步经 `M01–M12` 掩码拦截；掩码全空或异常立即退回规则基线 |
| **多目标奖励与对比算法** | 同用五维归一化奖励（吞吐、准时、`-qtime`、`-cycle`、`-wip`），在完全同一预算下公平对照 **GDPO（逐维组内归一化）** vs **GRPO（标量化后组内归一化）** vs **PPO（critic + GAE）**，Q-time 单列作硬底线看 Pareto 前沿 | 同左 |

### 4.3 算力与硬件分工

- **仿真 rollout、约束判定、规则构造、CP-SAT**：纯 CPU 执行；训练采样使用 8–12 个独立多进程 CPU worker 并行 rollout（先验串并行同种子逐位一致）。
- **GPU（RTX 3080 Ti）**：仅在网络规模放大（Set Encoder / Attention）且积累足够大 learner batch 后用于离线批量反向传播；在线排程推理一律纯 CPU，不把逐决策小推理搬去 GPU。

---

## 5. 与阶段 5 实装（Slice 2–4）的落地映射

| 实装切片 | 落地内容 | 对应本文件章节 |
|---|---|---|
| **Slice 1（已完成，PR #227）** | L0 不可变类型 + 约束表 + `M01/M02/M03/M09/M12` + `StateKernel` / `StateWorkspace` + `UT-01..08` | 底层支撑 |
| **Slice 2（进行中）** | `dataplat.CutBuilder` 已出 `ScheduleInput`；`judge` / `state` 已接线；`schedule()` 规则构造写出双视图 + `validate` 全量复算 + 合成小例 `IT-01..IT-05` 尚未完成 | §3.1、§3.2 |
| **Slice 3** | `SMT2020` 适配层 + 其余机制（`M04/M05/M07/M10/M11`）+ `schema/v2` + §2 宏观 DBR/WIP 偏差计算 + 48h `seeds 1–3` 对拍与性能报告（`ST-01..06`） | §1、§2 |
| **Slice 4** | §3.3 瓶颈 `int64` ms CP-SAT + `RollingController` + §4 **Track A / Track B 分层 DRL（GDPO / GRPO / PPO 论文实验）** | §3.3、§4 |
