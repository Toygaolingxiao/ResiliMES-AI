# 03 · 排程核心基础设计书（Basic Design）

> **状态（2026-12-15）**：本文件对应 V-Model 阶段 3（基础设计），建立在阶段 1 [01_REQUIREMENTS.md](./01_REQUIREMENTS.md)（`SCHED-RD-v1.1`）与阶段 2 [02_system_spec/00_INDEX.md](./02_system_spec/00_INDEX.md)（`SCHED-SS-v2.3`）之上，尚未进入阶段 7 生产代码实装；实际实现进度以 GitHub Issue #211 为准。

- **文档编号**：`SCHED-BD-v1.0`（契约版本 `scheduling.io/v2`）
- **日期**：2026-12-15
- **状态**：初稿完成，待评审定稿（阶段 3：基础设计）
- **上位文档**：[01_REQUIREMENTS.md](./01_REQUIREMENTS.md)、[02_system_spec/00_INDEX.md](./02_system_spec/00_INDEX.md)
- **协同基线**：`resilimes/schema/catalog.py`、`resilimes/schema/arrow.py`、`resilimes/planning/baseline.py`、`resilimes/priority/view.py`、`resilimes/optimize/explain_bridge.py`、`docs/design/CONSTRAINT_SEMANTICS.md`

---

## 1. 架构裁定与设计原则（Phase 3 Locked Decisions）

阶段 3 在动手划定包结构、接口和缓存边界前，先固定 4 条架构裁定：

| 编号 | 架构决策 | 选定方案 | 对后续阶段的影响 |
|---|---|---|---|
| **`BD-01`** | **包边界与单向依赖** | 独立新建 `resilimes/scheduling/`；现有 `resilimes/optimize/`、`resilimes/smt/`、`resilimes/dispatch/` 保持只读不动，仅通过 `resilimes/scheduling/adapters/` 单向接入。 | 保证默认派工路径与既有 7 天/48 小时 KPI 基线逐位零漂移（`REQ-NF-04`、`REQ-NF-05`）。 |
| **`BD-02`** | **内存契约与 `schema/v2` 同步升级** | 阶段 7 同一批次内同步落地纯 Python 不可变内存契约（`ScheduleInput / ScheduleOutput`）与 `resilimes/schema/` `v2`（扩展 `catalog.py`、`arrow.py`、`validate.py`），同时保留 `v1` 精确列投影导出模式。 | 消除内存模型与 Parquet/Arrow 磁盘落盘之间的两套转换层，离线重放包与 `validate_table()` 从第一天就统一。 |
| **`BD-03`** | **分两批实装排程解法** | **Wave 1**：`MasterDataRegistry` + `PlanningBaselineCache` + `CutBuilder` + 统一 `ConstraintRegistry` + `OutputValidator` + `score_schedule` + `HeuristicScheduler` + `HybridCpSatScheduler` + `RollingController` + `SMT2020SyntheticAdapter` + `ReplayIO`；<br>**Wave 2**：在同一 `Scheduler` 协议上接入 `DrlMaskedScheduler`（支撑 GDPO / GRPO / PPO 对照实验与论文评测）。 | 先用确定性底座把 24h 全厂验证和离线重放跑稳，再让 DRL 在零语义漂移的环境里做公平对比。 |
| **`BD-04`** | **路线 A：Rust / PyO3 迁移边界** | 纯值对象与零回调边界覆盖 **`CutBuilder` + `ConstraintRegistry` + `HeuristicScheduler` + `RollingController`**（全部热路径与滚动控制状态机）。 | Python 先锁定全部业务语义与黄金测试集，后续逐模块迁入 Rust（`resilimes_sched_core` PyO3 扩展）时，可直接用同一套离线重放包做逐位回归比对。 |

---

## 2. 系统模块架构与单向依赖边界

### 2.1 分层组件图

```mermaid
flowchart TB
    subgraph ReadOnly["现有仓库只读上游 (不反向依赖 scheduling)"]
        SMT["resilimes/smt/* (仿真器状态)"]
        PLAN["resilimes/planning/baseline.py (P1 基线)"]
        PRIO["resilimes/priority/view.py (P4 优先度)"]
        EXP["resilimes/explain/* & optimize/explain_bridge.py (P5 证据)"]
        SCH["resilimes/schema/* (catalog v2 + arrow + validate)"]
    end

    subgraph Core["resilimes/scheduling/ (新建独立排程核心)"]
        TYPES["types/ (不可变值对象: Input, Output, Cut, Audit, Feedback)"]
        CACHE["cache/ (MasterDataRegistry, PlanningBaselineCache)"]
        CUT["cut/ (CutBuilder 7 步裁定 + 三级诊断)"]
        CONST["constraints/ (ConstraintRegistry: 三值可行性 + 18 项 v1 语义)"]
        VAL["validation/ (OutputValidator 双视图双射 + 硬校验 + score_schedule)"]
        SOLV["solvers/ (Scheduler 协议, Heuristic, HybridCpSat, Wave2 DRL)"]
        CTRL["control/ (RollingController 8 场景状态机 + 单飞锁 + P3 消费接口)"]
        IO["io/ (规范 JSON, Parquet v2/v1 投影, ReplayBundle)"]
        ADP["adapters/ (SMT2020SyntheticAdapter, SampleAdapter, ExplainBridgeAdapter)"]
    end

    SMT --> ADP
    PLAN --> ADP
    PRIO --> ADP
    ADP --> CACHE
    ADP --> CUT
    SCH --> IO
    SCH --> CACHE

    TYPES --> CACHE
    TYPES --> CUT
    TYPES --> CONST
    TYPES --> VAL
    TYPES --> SOLV
    TYPES --> CTRL
    TYPES --> IO

    CACHE --> CUT
    CACHE --> CONST
    CUT --> CTRL
    CONST --> SOLV
    CONST --> VAL
    CONST --> CTRL
    VAL --> CTRL
    SOLV --> CTRL
    CTRL --> IO
    CTRL --> ADP
    ADP --> EXP
```

### 2.2 严格单向导入规则（由自动化依赖测试强制检查）

| 模块 | 允许导入 | 严禁导入 |
|---|---|---|
| `resilimes.scheduling.types` | 仅 Python 标准库（`dataclasses`, `typing`, `enum`） | 任何业务模块、`pyarrow`、`ortools`、`torch`、`resilimes.smt` |
| `resilimes.scheduling.cache` / `cut` / `constraints` / `validation` / `control` | `scheduling.types`、标准库 | `resilimes.smt.*`、`resilimes.optimize.*`、`resilimes.explain.*`、`ortools`、`torch` |
| `resilimes.scheduling.solvers.heuristic` | `scheduling.types`、`cache`、`constraints`、`validation` | `ortools`、`torch`、`resilimes.smt.*` |
| `resilimes.scheduling.solvers.hybrid_cpsat` | `heuristic`、`constraints`、可选 `ortools`（缺省降级 `"unavailable"`） | `torch`、`resilimes.smt.*` |
| `resilimes.scheduling.solvers.drl`（Wave 2） | `scheduling.types`、`constraints`、可选 `torch`（缺省降级 `"unavailable"`） | `resilimes.smt.*`、`ortools` |
| `resilimes.scheduling.io` | `scheduling.types`、`resilimes.schema.*`（`pyarrow` 可选） | `resilimes.smt.*`、`ortools`、`torch` |
| `resilimes.scheduling.adapters` | `scheduling.*` 及上游 `smt` / `planning` / `priority` / `optimize.explain_bridge` | 不得向 `resilimes.smt` 写回隐式全局状态 |
| `resilimes.explain` / `resilimes.smt` / `resilimes.dispatch` | 保持现有依赖不变 | **严禁反向导入 `resilimes.scheduling`**（`REQ-NF-05`） |

---

## 3. 目录与包结构设计（`resilimes/scheduling/`）

```text
resilimes/
├── schema/                                # [BD-02 同步升级到 v2，保留 v1 投影兼容]
│   ├── catalog.py                         # 41 张既有表向上吸收扩展 + 6 张 v2 持久化新表
│   ├── arrow.py                           # 新增 LIST_ID / DURATION_MS，支持 v2 元数据
│   ├── validate.py                        # 支持 schema_version=1|2 校验与主键唯一检查
│   └── io.py                              # Parquet / CSV 读写与 v1 精确列投影导出
└── scheduling/                            # [BD-01 新建独立包]
    ├── __init__.py                        # 公开顶层契约与入口类型
    ├── types/                             # 纯不可变值对象（零外部依赖，对应 Rust struct）
    │   ├── common.py                      # int64 *_ms 别名、LoadLotMember、E10State、Lifecycle
    │   ├── master.py                      # Location, Tool, ToolPort, RouteStep, SetupEdge 等静态记录
    │   ├── input.py                       # CutMeta, MasterRef, FabCut, Targets, CarryOver, Diagnostics, ScheduleInput
    │   ├── output.py                      # PlanMeta, ToolScheduleEvent, LotTimelineEvent, QTimeAudit, Unscheduled, ScheduleOutput
    │   └── control.py                     # TriggerEvent, PlanDecision, DispatchCheckResult, ScheduleFeedback
    ├── cache/                             # 动静分离只读缓存层
    │   ├── master_registry.py             # MasterDataRegistry（按 mdm_version / table_versions 缓存与索引）
    │   └── baseline_cache.py              # PlanningBaselineCache（按 planning_baseline_hash 缓存全路线 step_due）
    ├── cut/                               # 初始断面裁定流水线（SS01 7 步）
    │   ├── config.py                      # CutConfig（默认 24h/4h/4h、freeze_policy、breached_qtime_mode）
    │   ├── builder.py                     # CutBuilder（纯函数式 7 步裁定 + input_hash + group_state_hash）
    │   └── hashing.py                     # 规范 JSON 序列化与 SHA-256 计算
    ├── constraints/                       # 统一三值可行性引擎（SS03）
    │   ├── protocol.py                    # FeasibilityVerdict, FeasibilityResult, CandidateAction, ConstraintRule
    │   ├── state.py                       # ConstraintState（基于 ScheduleInput + 已排事件增量索引）
    │   ├── registry.py                    # ConstraintRegistry（固定检查顺序，10 类要件 / 18 个 v1 语义条目）
    │   └── rules/                         # 按约束域拆分的纯函数校验模块
    │       ├── equipment_and_ports.py     # C10, C23, 端口聚合与冻结区 FOUP+内缓存容量
    │       ├── route_and_release.py       # C13 定时解挂, C18 放行, C26 顺序/跳步, C30 返工
    │       ├── freeze.py                  # C17 冻结区遵守、8 类解冻与合法插队
    │       ├── qtime.py                   # C28 四锚点、链式+嵌套、OPEN_BREACHED 三级优先序
    │       ├── maintenance.py             # C19 PM 窗口（no_overlap_window / no_start_in_window）
    │       ├── eligibility.py             # C04 号机记忆含停机改绑, C09 资格, C14 气体, C15 8 键型禁用
    │       ├── setup_and_interval.py      # C16 三级换型查表 + interval_time_ms 工艺间隔
    │       ├── batch.py                   # C01 跨产品/跨工序同 recipe 合批与工序级覆盖
    │       ├── aux_resource.py            # C29 光罩互斥、MOUNT 占槽与 SETUP 并行规则
    │       └── transfer.py                # C27 禁行路径, C33 路径并发上限
    ├── validation/                        # 输出硬校验与外置统一评分（SS02 + SS05 §3）
    │   ├── output_validator.py            # validate_output(): 双视图双射 + 10 类约束全量复核 + 间隔/换型紧邻
    │   ├── diff_metrics.py                # 近期窗口 nervousness（公共交集 + Kendall-tau）、二次搬送拆分、预期 KPI
    │   └── scorer.py                      # score_schedule(inp, out, weight_profile) -> float
    ├── solvers/                           # 同级多解法层（SS05）
    │   ├── protocol.py                    # Scheduler Protocol & SolveContext
    │   ├── heuristic.py                   # Wave 1: 全厂 24h 前推启发式（含 group_wip / Q-time 三级序 / 合批）
    │   ├── hybrid_cpsat.py                # Wave 1: Top-K (默认 5) 在线瓶颈 + Q-time 链 int64 毫秒 CP-SAT
    │   └── drl.py                         # Wave 2: 硬约束动作掩码 + 置换不变特征抽取 DRL 排程器
    ├── control/                           # 滚动控制与 P2/P3 交互（SS04）
    │   ├── triggers.py                    # 7 类触发器边沿检测、合并窗口与防风暴冷却
    │   ├── controller.py                  # RollingController（8 场景裁决、不滚雪球续期、单飞锁）
    │   └── dispatch_consumer.py           # P3 what-next / where-next 消费、现场否决与 9 类偏离统计
    ├── io/                                # 持久化与离线重放包（SS02 §5 + SS05 §6）
    │   ├── json_codec.py                  # ScheduleInput / ScheduleOutput 规范 JSON 往返
    │   ├── parquet_exporter.py            # 导出 v2 全套列式表（及 v1 25 列投影模式）
    │   └── replay.py                      # replay/<snapshot_id>_<plan_id>/ 打包、加载与确定性重放
    └── adapters/                          # 唯一允许导入上游模块的适配层
        ├── smt2020_synthetic.py           # SMT2020 确定性合成适配器（严格落实 SS01 §5 全部规则）
        ├── smt2020_cut_source.py          # 从只读 _Sim 快照抽取 RawFabSnapshot（不修改 _Sim）
        ├── planning_priority.py           # 适配 PlanningBaseline（0-based 步号/秒→ms）与 PriorityView
        ├── sample_adapter.py              # 兼容 domain/models.py Sample 车间
        └── explain_adapter.py             # PlanProvenance → optimize.explain_bridge.DecisionProvenance
```

---

## 4. 核心组件职责与交互设计

### 4.1 动静分离只读缓存（`MasterDataRegistry` & `PlanningBaselineCache`）

为了将单次断面构建控制在 `< 100 ms`（`REQ-NF-01`），严禁在每 5 分钟断面中拷贝静态主数据或全路线 300–580 步 `step_dues`：

1. **`MasterDataRegistry`**：
   - 以 `mdm_version` 为不可变快照键，持有冻结的索引表：
     - `locations_by_id`（构建期一次校验无环，O(1) 查 `building_id / area_id`）；
     - `tools_by_id`、`tools_by_group`、`ports_by_tool`；
     - `capability_index[(tool_id, unit_id, logical_recipe_id)]`、`gas_index[(tool_id, unit_id)]`；
     - `route_steps_by_key[(product_id, route_id, step_id)]` 与有序路线数组；
     - `process_time_index`（支持 4 级回退查询，返回 `(process_ms, interval_time_ms)`）；
     - `setup_index`（支持 3 级查表：机台精确 → 机群精确 → 机群 `from="*"`）；
     - `inhibit_index`（按 `C15` 8 种 `rule_type` 分桶索引）与 `inhibit_exceptions_set`；
     - `qtime_rules_by_origin_step`、`qtime_rules_by_chain`；
     - `transfer_index[(src, dst)]`、`aux_by_id`、`aux_by_group`。
   - 局部表变更（如 `inhibit_rules` 或 `maintenance_windows` 分钟级刷新）采用结构共享（Copy-on-Write）生成新 `mdm_version` 与对应 `table_versions[name]`，未变更的千万级静态索引直接复用内存引用。
2. **`PlanningBaselineCache`**：
   - 以 `planning_baseline_hash` 为键按天缓存全路线 `step_due_ms`（由 `PlanningBaseline` 浮点秒一次性转换为 `int64` 毫秒，并预计算各步 `standard_tact_ms`）；
   - `CutBuilder` 第 7 步只向 `ScheduleInput.targets.lot_priorities[]` 写入每个活跃批次的 `current_step_due_ms`、`current_latest_start_ms`（`= current_step_due_ms - standard_tact_ms`）及最多近 3 步 `near_step_dues_ms`，内存拷贝量从 $O(N_{\text{lots}} \times 500)$ 降至 $O(N_{\text{lots}})$。

### 4.2 `CutBuilder`（7 步确定性初始断面裁定流水线）

`CutBuilder.build(raw_snapshot, master_bundle, baseline_cache, prev_output, config) -> ScheduleInput` 严格按 [01_CUT_AND_INPUT.md](./02_system_spec/01_CUT_AND_INPUT.md) §1 的 7 步固定顺序执行：

```mermaid
sequenceDiagram
    participant C as RollingController
    participant A as Adapter (RawSnapshot)
    participant B as CutBuilder
    participant M as MasterDataRegistry
    participant V as ConstraintRegistry

    C->>A: 读取当前仿真/MES只读快照
    A-->>C: RawFabSnapshot (纯数据)
    C->>B: build(raw, master, baseline, prev_out, cfg)
    B->>M: Step 1-2 校验位置树无环、映射 E10、合并 PM/UDT 区间
    B->>M: Step 3 剔除 C11 终态、归类物理四态、保留 C13 定时解挂 HELD
    B->>V: Step 4 裁决人工指令冲突、核验冻结区继承与 8 类解冻
    B->>M: Step 5 裁定已开 Q-time (OPEN_FEASIBLE / OPEN_BREACHED + 告警)
    B->>M: Step 6 汇总 aux_states 与折算合批/扣 PM 的 group_wip
    B->>B: Step 7 引用 P1 基线与 P4 优先度、Fatal 全局自检、算双哈希
    alt 任一步触发 Fatal
        B-->>C: 抛 CutValidationError (保留上版计划或退回 P3)
    else 通过
        B-->>C: 不可变 ScheduleInput (含 input_hash + group_state_hash)
    end
```

关键工程约束：
- **跨产品/跨工序在制与冻结合批**：`RunningLoad` 与 `carry_over.frozen_loads[]` 均以 `lot_members: tuple[LoadLotMember, ...]` 存储 `{lot_id, step_id, sequence, pass_count}`，与 `ToolScheduleEvent` 统一；
- **`C13` 定时解挂**：`lifecycle == "HELD"` 且 `hold_release_at_ms is not None and hold_release_at_ms < as_of_ms + horizon_ms` 时保留为可排，设 `earliest_ready_at_ms = max(as_of_ms, hold_release_at_ms)`；否则记 `EXCL_CUT_HELD`；
- **严格 Fail-Closed**：缺硬约束主数据时不静默填默认值，交由 `ConstraintRegistry` 返回 `unknown` 并计入 `diagnostics.unknown_feasibility_count`。

### 4.3 `ConstraintRegistry`（统一三值可行性引擎）

所有消费者（启发式、CP-SAT 候选生成、Wave 2 DRL 动作掩码、`OutputValidator`、P3 现场复核）必须共用同一 `ConstraintRegistry.check_candidate(action, state) -> FeasibilityResult`：

- **返回值固定三值**：`"allowed" | "denied" | "unknown"`，附带首个阻塞的 `constraint_id`（`C01..C33`）、`instance_id`、`expected`、`actual`。
- **短路检查顺序（按计算开销由低到高，确定性顺序）**：
  1. `C10 / C23`：设备 E10 状态、端口聚合排除、载具类型兼容、单腔与整机并发、冻结区 FOUP+内缓存容量；
  2. `C13 / C18 / C26 / C30`：放行与定时解挂下界、工序顺序与返工栈帧；
  3. `C09 / C14 / C15 / C04`：资格有效期（`start-only`）、气体全覆盖、8 键型禁用与例外、号机记忆及停机改绑（`repin_down_threshold_ms`）；
  4. `C01`：合批 recipe 一致性、工序覆盖上下限与总片数上限；
  5. `C16 / C19`：前序 `interval_time_ms` + 三级换型查表 `setup_ms`（缺边判 `unknown`）+ PM 半开区间不重叠；
  6. `C27 / C33`：跨位置搬送路径禁行与并发上限（缺边判 `unknown`）；
  7. `C29`：物理辅助资源互斥、跨机 `MOUNT` 占用目标机台 `aux_inventory_capacity` 且可与 `SETUP` 并行；
  8. `C17`：冻结区归属遵守与合法插队校验；
  9. `C28`：已开 `OPEN_FEASIBLE` 硬 Q-time 与未来未开窗口（含链式+嵌套与 `release_caps`）截止判定。
- **语义规则**：任意规则返回 `"denied"` 立即返回 `"denied"`；若无 `"denied"` 但任一规则返回 `"unknown"`，则汇总返回 `"unknown"`（生产排程与派工按 `"denied"` 拦截并单独计数）；全部通过才返回 `"allowed"`。

### 4.4 多解法层（`Scheduler` 协议与 Wave 1 / Wave 2 设计）

1. **`HeuristicScheduler`（Wave 1，确定性全厂 `24h` 基准）**：
   - 采用事件驱动前推构造（Discrete-Event Forward Builder），维护每个 `(tool_id, unit_id)` 的释放时间、上一炉 `recipe/gas`、当前挂载光罩与待排批队列；
   - 排序严格遵守三级硬优先序：**`OPEN_FEASIBLE` 硬 Q-time（按剩余松弛升序） > `OPEN_BREACHED` 未 Hold 批次 > 普通批次**（结合 `group_wip` 下游负荷、合批凑满等待与 P4 `urgency_key`）；
   - 每个落位决策自动生成对应 `process_interval`（若 `interval_time_ms > 0`）、`SETUP`（若 `setup_ms > 0`）、`TRANSFER`（若跨位置）与 `MOUNT / IN_USE` 辅助资源事件；
   - 同步构造 `tool_schedules` 与 `lot_plans`，从构造源头保证双视图双射。
2. **`HybridCpSatScheduler`（Wave 1，启发式全厂 + 瓶颈精确优化）**：
   - 先调用 `HeuristicScheduler` 产出全厂 `24h` 可行暖启动解；
   - 按 `group_wip.bottleneck_load_ratio` 降序选出 **Top-K（默认 `K = 5`）个在线可用瓶颈机群**（跳过 `up_tool_count == 0` 的全宕机群；按 `queued_work_ms` 降序、`tool_group_id` 字典序打破并列）及关联 Q-time 链；
   - 在 `exact_window_ms`（默认 `4h`，可配 `4h–8h`）内**直接以 `int64` 毫秒**建立 OR-Tools CP-SAT `IntervalVar` 模型（不缩放到秒），将暖启动启发式解写入 `AddHint`，跨越 Top-K 边界的 Q-time 外部步骤以固定毫秒边界传入；
   - 求解硬时限默认 `2.0 s`：得最优或更优可行解则局部写回全厂计划并顺接后续窗口，超时无可行解 / `INFEASIBLE` / 缺 `ortools` / 抛错时直接返回暖启动启发式解并填 `fallback_reason`。
3. **`DrlMaskedScheduler`（Wave 2，硬约束动作掩码全厂解法）**：
   - 复用 `HeuristicScheduler` 的事件驱动前推骨架，在每个选批决策点调用候选级（permutation-invariant）特征提取器（严格带缺失掩码，不把 `null` 编为 `0`），先用 `ConstraintRegistry` 生成布尔动作掩码（仅 `allowed` 为 `True`），再由策略网络打分选取动作或输出动态权重；
   - 任意单步掩码全空或推理抛错时，当步无缝回退 `HeuristicScheduler` 的安全选择并记录 `fallback_reason`；
   - 该设计让 GDPO / GRPO / PPO 与规则、混合 CP-SAT 共享同一初始断面、同一可行性掩码与同一外置评分器，满足论文实验的公平对照要求。

### 4.5 输出校验器与外置统一评分（`OutputValidator` & `score_schedule`）

- **`OutputValidator.validate(inp, out, master)`**：
  1. 双视图双射核对：`tool_schedules` 展开 `lot_members` 得到的 `(lot_id, step_id, pass_count)` 与 `lot_plans` 生产段集合逐项相等且字段一致；
  2. 单腔并发 `<= 1`、整机并发 `<= max_parallel_count`、冻结区 FOUP `<= 可用进料口 + internal_carrier_buffer_capacity`；
  3. `C16` 紧邻校验：`process_interval` 紧接 `prev.ends_at_ms`，`SETUP` 紧接 `next.starts_at_ms`，且 `interval.ends_at_ms <= setup.starts_at_ms`；
  4. `C29` 光罩互斥与 `MOUNT + IN_USE <= aux_inventory_capacity`；
  5. `C13` 定时解挂开工不早于 `hold_release_at_ms`，无限期/视界外 `HELD` 与 `unscheduled` 不出现在 `FROZEN / PLANNED`；
  6. `C28` `OPEN_FEASIBLE` 新违约数 `expected_new_qtime_violations == 0`（含视界末 `deadline <= as_of + horizon` 未排判 `VIOLATED_NEW`），以及 `is_unjustified_retarget == False`。
- **`score_schedule(inp, out, weight_profile) -> float`**：独立外置纯函数，避免不同求解器各自算分导致 `objective_delta` 不可比，直接供 `RollingController` 判定 `min_improve >= 2%`。

### 4.6 `RollingController`（8 场景状态机、单飞锁与 P2/P3 边界）

- **纯快照边界**：`RollingController` 将 P2 求解严格隔离在 `ScheduleInput -> ScheduleOutput` 纯函数内，不向求解器暴露任何实时回调；
- **单飞锁（Single-Flight）**：持有 `in_flight: bool` 与 `pending_trigger: TriggerEvent | None`。求解期间收到更高优先级事件时不中断在途求解，仅置位 `pending_trigger`；在途求解返回后，若 `pending_trigger` 存在则丢弃旧候选结果并立即重切最新断面；
- **8 场景生效裁决**：严格按 [04_LIFECYCLE_AND_CONTROL.md](./02_system_spec/04_LIFECYCLE_AND_CONTROL.md) §2 的 8 行决策表推进 `DRAFT → ACTIVE / REJECTED`，拒收续期采用 `max(valid_until_ms, as_of_ms + 300_000)` 且上限 `renew_count < 3`；
- **P3 消费组件（`DispatchConsumer`）**：在机台/腔体空闲时按 `(tool_id, unit_id)` 取 `ACTIVE` 计划队首，过同一 `ConstraintRegistry` 现场硬复核，任一 `denied / unknown` 即行使现场否决权、记 9 类偏离原因码并累计上报 `ScheduleFeedback`。

---

## 5. `resilimes/schema/` 同步升级到 `v2` 设计（`BD-02`）

按裁定 `BD-02`，阶段 7 同步完成 `resilimes/schema/` 升级，同时保障现行 `v1` 回归测试 100% 通过：

| 改造文件 | 变更内容 | 兼容策略 |
|---|---|---|
| `resilimes/schema/catalog.py` | 1) 新增 `DataType.LIST_ID`、`DataType.DURATION_MS`；<br>2) 25 张既有表零改动；<br>3) 16 张既有表按 [00_TABLE_INDEX.md](./02_system_spec/tables/00_TABLE_INDEX.md) 向上吸收新增 `v2` 列（含 `setup_times` 主键补 `tool_group_id`、`schedule_events` 保留全部 25 列并增 4 列）；<br>4) 新增注册 6 张 `v2` 持久化表（`locations`、`tool_nonprod_events`、`lot_plans`、`transfer_events`、`qtime_audit`、`unscheduled`），总计 **47 张注册数据集**。 | 为每张升级表标注 `v1_field_names` 投影元数据，`get_dataset(name, version=1|2)` 支持显式选择版本，默认行为不破坏现有 `tests/test_data_schema.py`。 |
| `resilimes/schema/arrow.py` | 支持 `DataType.LIST_ID -> pa.list_(pa.string())` 与 `DataType.DURATION_MS -> pa.int64()`；`arrow_schema(ds, version=1|2)` 写入对应 `b"resilimes.schema_version"` 元数据。 | 保持 `pyarrow` 为可选 `data` extra，无 `pyarrow` 时优雅跳过。 |
| `resilimes/schema/validate.py` | 支持按 `version=1|2` 校验精确列集、非空约束与主键唯一性（无空主键列）。 | 现有 `validate_table(table, name)` 默认签名不变。 |
| `resilimes/scheduling/io/parquet_exporter.py` | 导出全套 `v2` 离线重放包；提供 `export_v1_projection=True` 开关，将 `schedule_events` 按精确 25 列投影并通过 `v1` `validate_table()`。 | 保障外部 `v1` 消费者平滑过渡。 |

---

## 6. 路线 A：Rust / PyO3 迁移边界设计（`BD-04`）

为实现“Python 先锁定语义与测试，后续低风险逐模块迁 Rust（`resilimes_sched_core`）”的目标，**`CutBuilder` + `ConstraintRegistry` + `HeuristicScheduler` + `RollingController`** 在阶段 3 即遵守以下 5 条数据结构纪律：

1. **纯值对象，无 Python 回调**：上述 4 个模块的所有输入/输出类型均使用 `@dataclass(frozen=True, slots=True)` 与基础标量（`int`、`float`、`bool`、`str`、`tuple`、`frozenset`），不传递闭包、函数指针、ORM 对象或可变 `_Sim` 引用。
2. **统一 `int64` 毫秒与显式 `None`**：不依赖 Python `datetime` / 时区对象或浮点秒运算；缺失值显式用 `Optional[T]`，对应 Rust `Option<T>`。
3. **字符串 ID 内部整数池化预留**：`MasterDataRegistry` 内部按确定性排序为 `tool_id / unit_id / lot_id / recipe_id / location_id` 预留 `int32` 紧凑索引映射，Python 参考版先用可读 `str` 便于调试，Rust 核可直接按紧凑数组索引跑 O(1) 热循环。
4. **单边界序列化线缆**：Python 与未来 Rust 核之间只跨越两条清晰边界：
   - 低频初始化：`MasterDataBundle` + `PlanningBaseline`（每次 MDM 变更或每天传一次）；
   - 高频滚动：`RawFabSnapshot` → `CutBuilder` → `ScheduleInput` → `Scheduler` → `RollingController` → `ScheduleOutput`。
5. **逐位回归验收机制**：任何模块迁入 Rust 后，使用 `io/replay.py` 录制的开发种子 `1–5` 离线重放包（覆盖 24h 全厂 5 分钟节拍），校验 Rust 输出与 Python 参考实现的 `input_hash`、`output.json` 及 `PlanMetrics` **逐位一致**，且耗时满足 `CutBuilder < 100 ms`、全厂启发式 `< 500 ms`。

---

## 7. 性能预算、异常策略与测试策略概览

### 7.1 端到端时延预算（SMT2020 24h 全厂，基准 CPU i7-12700K）

| 阶段 | Python 参考版上限 | 迁 Rust 后目标 | 保障手段 |
|---|---:|---:|---|
| `MasterDataRegistry` / `PlanningBaselineCache` 命中 | `< 1 ms` | `< 0.1 ms` | 只读引用共享，零全表拷贝 |
| `CutBuilder` 7 步裁定 + 双哈希 | `< 100 ms` | `< 15 ms` | 仅裁动态在制批次与近窗 3 步 `step_due` |
| `HeuristicScheduler` 24h 全厂构造 | `< 2.0 s` | `< 500 ms` | 事件驱动最小堆 + 索引化约束短路 |
| `HybridCpSatScheduler` Top-5 瓶颈 `4h` 子窗 | `< 2.0 s` | `< 2.0 s`（OR-Tools C++） | 硬时限 + 启发式暖启动 + 自动降级 |
| `OutputValidator` + `score_schedule` + `RollingController` | `< 150 ms` | `< 20 ms` | 增量双射哈希集校验 |

### 7.2 异常与降级归口

- **断面 `Fatal`**：`CutBuilder` 抛出 `CutValidationError(code, detail)` → `RollingController` 拒绝本次断面，保留未过期旧计划或退回 P3 本地规则，绝不产生半成品 `ScheduleInput`。
- **求解超时/不可行/缺依赖**：`HybridCpSatScheduler` 退回暖启动启发式解；`HeuristicScheduler` 异常退回最简 FIFO/Q-time 安全规则；`DrlMaskedScheduler` 掩码全空或抛错单步退回启发式；全部在 `PlanProvenance` 写入明确 `source="fallback"` 与 `fallback_reason`。
- **硬件/现场漂移**：P2 不介入现场流；由 P3 `DispatchConsumer` 现场否决并上报 `ScheduleFeedback`，累计超阈值触发 `deviation_burst`。

### 7.3 阶段 4–9 衔接清单

- **阶段 4（详细设计 `04_DETAIL_DESIGN.md`）**：给出每个模块的精确类签名、方法入参/出参、内部索引数据结构、CP-SAT 精确变量/约束方程以及 `schema/v2` 47 张表的逐列代码迁移清单。
- **阶段 5（场景设计 `05_SCENARIOS.md`）**：设计覆盖 10 类约束、跨产品合批、`C13` 定时解挂、`C04` 停机改绑、`C16` 工艺间隔+换型、`C29` 光罩 `MOUNT`、8 场景状态机与 SMT2020 24h 影子滚动的标准验证场景集。
- **阶段 6（场景测试设计 `06_TEST_DESIGN.md`）**：建立需求追溯矩阵（RTM 100% 覆盖 `REQ-*`）、单元测试、属性测试（JSON 往返、双射不变式、单向导入检查）与开发种子 `1–5` 统合测试方案。
