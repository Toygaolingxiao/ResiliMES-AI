# 03 · 排程核心基础设计书（Basic Design）

> **状态（2026-12-15）**：本文件对应 V-Model 阶段 3（基础设计），建立在阶段 1 [01_REQUIREMENTS.md](./01_REQUIREMENTS.md)（`SCHED-RD-v1.1`）与阶段 2 [02_system_spec/00_INDEX.md](./02_system_spec/00_INDEX.md)（`SCHED-SS-v2.3`）之上，尚未进入阶段 7 生产代码实装；实际实现进度以 GitHub Issue #211 为准。

- **文档编号**：`SCHED-BD-v1.1`（契约版本 `scheduling.io/v2`）
- **日期**：2026-12-16
- **状态**：已按独立第三方跨阶段审核（Phase 1→2→3）意见修订定稿（阶段 3：基础设计）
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
| **`BD-04`** | **路线 A：Rust / PyO3 迁移边界** | 纯值对象与零回调边界覆盖 **`CutBuilder` + `ConstraintRegistry` + `HeuristicScheduler` + `RollingControllerStateMachine`（Sans-I/O 纯状态机）**；单飞锁线程调度与求解器进程/库调用留在薄 Python `RollingRunner` 壳层。 | Python 先锁定全部业务语义与黄金测试集，后续逐模块迁入 Rust（`resilimes_sched_core` PyO3 扩展）时，可直接用同一套离线重放包做逐位回归比对。 |

---

## 2. 系统模块架构与单向依赖边界

### 2.1 分层依赖图（统一箭头语义：`A --> B` 表示 `A` 依赖 / 导入 `B`，严格无环 DAG）

```mermaid
flowchart TB
    subgraph Core["resilimes/scheduling/ (新建独立排程核心)"]
        ADP["adapters/ (SMT2020, Planning/Priority, Sample, ExplainBridge)"]
        IO["io/ (规范 JSON, Parquet v2/v1 投影, ReplayBundle)"]
        CTRL["control/ (RollingControllerStateMachine, RollingRunner, DispatchConsumer)"]
        SOLV_ADV["solvers/hybrid_cpsat & solvers/drl"]
        SOLV_HEUR["solvers/heuristic"]
        SOLV_PROTO["solvers/protocol"]
        VAL["validation/ (OutputValidator, diff_metrics, score_schedule)"]
        CUT["cut/ (CutBuilder 7 步裁定 + 双哈希)"]
        CONST["constraints/ (ConstraintRegistry 18 项 v1 语义)"]
        CACHE["cache/ (MasterDataRegistry, PlanningBaselineCache)"]
        TYPES["types/ (不可变值对象与排序 KV 元组)"]
    end

    subgraph ReadOnly["现有仓库只读模块 (严禁反向导入 scheduling)"]
        SMT["resilimes/smt/*"]
        PLAN["resilimes/planning/baseline.py"]
        PRIO["resilimes/priority/view.py"]
        EXP["resilimes/explain/* & optimize/explain_bridge.py"]
        SCH["resilimes/schema/* (v1 默认 + v2 注册表)"]
    end

    ADP --> CTRL
    ADP --> CUT
    ADP --> CACHE
    ADP --> TYPES
    ADP --> SMT
    ADP --> PLAN
    ADP --> PRIO
    ADP --> EXP

    IO --> TYPES
    IO --> SCH

    CTRL --> CUT
    CTRL --> CONST
    CTRL --> VAL
    CTRL --> SOLV_PROTO
    CTRL --> TYPES

    SOLV_ADV --> SOLV_HEUR
    SOLV_ADV --> CONST
    SOLV_ADV --> CACHE
    SOLV_ADV --> TYPES

    SOLV_HEUR --> SOLV_PROTO
    SOLV_HEUR --> CONST
    SOLV_HEUR --> CACHE
    SOLV_HEUR --> TYPES

    SOLV_PROTO --> TYPES
    VAL --> CONST
    VAL --> CACHE
    VAL --> TYPES
    CUT --> CONST
    CUT --> CACHE
    CUT --> TYPES
    CONST --> CACHE
    CONST --> TYPES
    CACHE --> TYPES
```

### 2.2 严格单向导入规则（DAG 分层，由自动化依赖测试强制检查）

| 层级 | 模块 | 允许导入（含标准库） | 严禁导入 |
|---|---|---|---|
| L0 | `resilimes.scheduling.types` | 仅 Python 标准库（`dataclasses`, `typing`, `enum`） | 任何业务模块、`pyarrow`、`ortools`、`torch`、`resilimes.smt` |
| L1 | `resilimes.scheduling.cache` | `scheduling.types` | `cut`、`constraints`、`validation`、`solvers`、`control`、`resilimes.smt/planning/priority` |
| L2 | `resilimes.scheduling.constraints` | `scheduling.types`、`scheduling.cache` | `cut`、`validation`、`solvers`、`control`、`ortools`、`torch`、`resilimes.smt` |
| L3 | `resilimes.scheduling.cut` / `validation` | `scheduling.types`、`scheduling.cache`、`scheduling.constraints` | `solvers`、`control`、`io`、`adapters`、`ortools`、`torch`、`resilimes.smt` |
| L3 | `resilimes.scheduling.solvers.protocol` | `scheduling.types` | 任何具体求解器实现与第三方求解库 |
| L4 | `resilimes.scheduling.solvers.heuristic` | `scheduling.types`、`cache`、`constraints`、`solvers.protocol` | `hybrid_cpsat`、`drl`、`control`、`ortools`、`torch`、`resilimes.smt` |
| L5 | `resilimes.scheduling.solvers.hybrid_cpsat` | `scheduling.types`、`cache`、`constraints`、`solvers.protocol`、`solvers.heuristic`、可选 `ortools` | `drl`、`torch`、`resilimes.smt` |
| L5 | `resilimes.scheduling.solvers.drl`（Wave 2） | `scheduling.types`、`cache`、`constraints`、`solvers.protocol`、`solvers.heuristic`、可选 `torch` | `hybrid_cpsat`、`ortools`、`resilimes.smt` |
| L6 | `resilimes.scheduling.control` | `scheduling.types`、`cache`、`cut`、`constraints`、`validation`、`solvers.protocol` | 具体求解器实现、`io`、`adapters`、`ortools`、`torch`、`resilimes.smt` |
| L6 | `resilimes.scheduling.io` | `scheduling.types`、`resilimes.schema.*`（`pyarrow` 可选） | `control`、`adapters`、`resilimes.smt`、`ortools`、`torch` |
| L7 | `resilimes.scheduling.adapters` | `scheduling.*` 及上游 `smt` / `planning` / `priority` / `optimize.explain_bridge` | 不得向 `resilimes.smt` 写回隐式全局状态 |
| 只读 | `resilimes.explain` / `resilimes.smt` / `resilimes.dispatch` | 保持现有依赖不变 | **严禁反向导入 `resilimes.scheduling`**（`REQ-NF-05`） |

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
    │   ├── state_machine.py               # RollingControllerStateMachine（Sans-I/O 纯状态机，可迁 Rust）
    │   ├── runner.py                      # RollingRunner（薄 Python 壳：单飞锁、调用 CutBuilder/Scheduler）
    │   └── dispatch_consumer.py           # P3 what-next / where-next 消费（接收 LiveDispatchState）与 9 类偏离统计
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
   - 由 `adapters/planning_priority.py` 在边界处将 `resilimes/planning/baseline.py` 的 `PlanningBaseline`（0-based 整数步号、浮点秒）一次性转换为纯 `scheduling.types` DTO（`step_id`、`int64` 毫秒与各步 `standard_tact_ms`）后再载入 `PlanningBaselineCache`（保持 `cache/` 零上游导入）；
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
   - **Q-time 起点准入前瞻（对应 `C28` 与 `resilimes/smt/hard_qtime.py:HardQtime.admit`）**：当候选步为 `qtime_zones` 起点工序时，除校验 `chain_in_wip < release_caps[chain_id]` 外，同步执行下游机群 EDF 剩余产能前瞻估算，避免盲目放行注定在下游违约的起点工序导致整份计划被 `OutputValidator` 拒收；
   - 每个落位决策自动生成对应 `process_interval`（若 `interval_time_ms > 0`）、`SETUP`（若 `setup_ms > 0`）、`TRANSFER`（若跨位置）与 `MOUNT / IN_USE` 辅助资源事件；
   - 同步构造 `tool_schedules` 与 `lot_plans`，从构造源头保证双视图双射。
2. **`HybridCpSatScheduler`（Wave 1，启发式全厂 + 瓶颈精确优化）**：
   - 先调用 `HeuristicScheduler` 产出全厂 `24h` 可行暖启动解；
   - 按 `group_wip.bottleneck_load_ratio` 降序选出 **Top-K（默认 `K = 5`）个在线可用瓶颈机群**（跳过 `up_tool_count == 0` 的全宕机群；按 `queued_work_ms` 降序、`tool_group_id` 字典序打破并列）及关联 Q-time 链；
   - **炉管合批建模粒度**：v1 精确子问题对启发式预组好的 Load（固定 `lot_members`）优化机台/腔体指派与先后顺序（不做全量 Lot→Batch 联合变量爆炸），确保 `< 2.0 s` 稳定收敛；
   - 在 `exact_window_ms`（默认 `4h`，可配 `4h–8h`）内**直接以 `int64` 毫秒**建立 OR-Tools CP-SAT `IntervalVar` 模型（不缩放到秒），将暖启动启发式解写入 `AddHint`，跨越 Top-K 边界的 Q-time 外部步骤以固定毫秒边界传入；
   - **4h 接缝回填协议**：求解硬时限默认 `2.0 s`；得最优或更优可行解后，锁定 `[as_of_ms, as_of_ms + exact_window_ms)` 内 Top-K 机群的精确落位，调用 `HeuristicScheduler` 从接缝处重推下游非 Top-K 步骤及 `4h` 之后窗口（确保 `C16` 间隔/换型连续、`C26` 工序先后、`C28` 跨窗 Q-time 与 `C29` 光罩互斥全部成立）再交 `OutputValidator`；超时无可行解 / `INFEASIBLE` / 缺 `ortools` / 抛错时直接返回暖启动启发式解并填 `fallback_reason`。
3. **`DrlMaskedScheduler`（Wave 2，硬约束动作掩码全厂解法）**：
   - 复用 `HeuristicScheduler` 的事件驱动前推骨架，在每个选批决策点调用候选级（permutation-invariant）特征提取器（严格带缺失掩码，不把 `null` 编为 `0`），先用 `ConstraintRegistry` 生成布尔动作掩码（仅 `allowed` 为 `True`），再由策略网络打分选取动作或输出动态权重；
   - 任意单步掩码全空或推理抛错时，当步无缝回退 `HeuristicScheduler` 的安全选择并记录 `fallback_reason`；
   - 该设计让 GDPO / GRPO / PPO 与规则、混合 CP-SAT 共享同一初始断面、同一可行性掩码与同一外置评分器，满足论文实验的公平对照要求。

### 4.5 输出校验器与外置统一评分（`OutputValidator` & `score_schedule`）

- **`OutputValidator.validate(inp, out, master)`**：通过 `ConstraintRegistry` 对计划内全部事件执行**全量 10 类物理约束回放复核**（含 `C01` 合批、`C04/C09/C14/C15` 资格/禁用/气体/号机记忆及停机改绑、`C19` PM 窗口、`C27/C33` 搬送禁行与并发），并叠加以计划整体为对象的结构不变式校验：
  1. 双视图双射核对：`tool_schedules` 展开 `lot_members` 得到的 `(lot_id, step_id, pass_count)` 与 `lot_plans` 生产段集合逐项相等且字段一致；
  2. 搬送衔接核对：相邻生产段跨位置时必有对应 `TRANSFER` 段且满足 `prev.ends_at_ms <= transfer.starts_at_ms` 与 `transfer.ends_at_ms <= next.starts_at_ms`；
  3. 单腔并发 `<= 1`、整机并发 `<= max_parallel_count`、冻结区 FOUP `<= 可用进料口 + internal_carrier_buffer_capacity`；
  4. `C16` 紧邻校验：`process_interval` 紧接 `prev.ends_at_ms`，`SETUP` 紧接 `next.starts_at_ms`，且 `interval.ends_at_ms <= setup.starts_at_ms`；
  5. `C29` 光罩互斥与 `MOUNT + IN_USE <= aux_inventory_capacity`；
  6. `C13` 定时解挂开工不早于 `hold_release_at_ms`，无限期/视界外 `HELD` 与 `unscheduled` 不出现在 `FROZEN / PLANNED`；
  7. `C28` `OPEN_FEASIBLE` 新违约数 `expected_new_qtime_violations == 0`（含视界末 `deadline <= as_of + horizon` 未排判 `VIOLATED_NEW`），以及 `is_unjustified_retarget == False`。
- **`score_schedule(inp, out, weight_profile) -> float`**：独立外置纯函数，避免不同求解器各自算分导致 `objective_delta` 不可比，直接供 `RollingControllerStateMachine` 判定 `min_improve >= 2%`。

### 4.6 `RollingController`（Sans-I/O 纯状态机 + 薄运行时壳 + P3 消费）

- **Sans-I/O 纯状态机与运行时分离（支撑 `BD-04`）**：
  - `RollingControllerStateMachine`（纯值对象、零回调、可迁 Rust）：只处理纯状态转移 `on_trigger(state, event) -> (state, Action)`、`on_solve_complete(state, inp, candidate_out) -> (state, PlanDecision)`、`on_cut_failed(state, err) -> (state, PlanDecision)`，完整实现 [04_LIFECYCLE_AND_CONTROL.md](./02_system_spec/04_LIFECYCLE_AND_CONTROL.md) §2 的 8 场景裁决与不滚雪球续期 `max(valid_until_ms, as_of_ms + 300_000)`（上限 `renew_count < 3`）；
  - `RollingRunner`（薄 Python 运行时壳）：持有单飞锁与异步/同步执行入口，按状态机输出的 `Action` 依次调用 `CutBuilder` 与 `Scheduler`（Python 启发式 / OR-Tools CP-SAT / PyTorch DRL），求解期间收到高优先级触发只转交状态机置位 `pending_trigger`，不中断在途求解。
- **P3 消费组件（`DispatchConsumer`）**：
  - 通过 `adapters/` 传入不可变 `LiveDispatchState` 值对象（含现场机台/腔体、端口与批次即时状态），保持 `control/` 零导入 `resilimes.smt.*`；
  - 内部维护显式可变运行计数（`consumed_event_ids`、`deviations_since_plan`、`deviations_since_last_trigger`、`deviation_by_reason`）；
  - 机台/腔体空闲时取 `ACTIVE` 计划对应 `(tool_id, unit_id)` 的未消费队首，过同一 `ConstraintRegistry` 现场硬复核；任一 `denied / unknown` 即按 [04_LIFECYCLE_AND_CONTROL.md](./02_system_spec/04_LIFECYCLE_AND_CONTROL.md) §4.1 立即行使现场否决权退回 P3 本地安全规则（不顺延扫后续队项），记 9 类偏离原因码并输出 `ScheduleFeedback`。

---

## 5. `resilimes/schema/` 同步升级到 `v2` 设计（`BD-02`）

按裁定 `BD-02`，阶段 7 同步完成 `resilimes/schema/` 升级，同时**保证现有 `tests/test_data_schema.py`（断言 `len(INPUT_DATASETS) == 39`、`OUTPUT_DATASETS == ["schedule_events", "aux_resource_events"]` 与 `benchmark.py` 25 列导出）100% 零改动通过**：

| 改造文件 | 变更内容 | 兼容策略 |
|---|---|---|
| `resilimes/schema/catalog.py` | 1) 新增 `DataType.LIST_ID`、`DataType.DURATION_MS`；<br>2) **保持现行 `v1` 注册表完全不变**：`DATASETS`（41 张 = 39 输入 + 2 输出）、`INPUT_DATASETS`、`OUTPUT_DATASETS` 与 `get_dataset(name)` 默认返回 `version=1`；<br>3) **新增显式版本化 `v2` 注册表** `DATASETS_V2` / `get_datasets(version=1|2)` / `get_dataset(name, version=1|2)`，每张升级表持有独立的 `(fields, primary_key, sort_by)` 定义（解决 `v2` 主键变更如 `tool_ports.port_id` / `setup_times.tool_group_id` / `qtime_zones.rule_id` 及 `tools` 非空收紧，绝不靠单一 `v1_field_names` 裁剪）：<br>&nbsp;&nbsp;• **26 张零改动 `v1` 表**（表 18/19/20/21、`aux_resource_events`、`lots`）；<br>&nbsp;&nbsp;• **14 张向上兼容扩展表**（含 `tools` 吸收 `tool_groups` 4 列、`schedule_events` 保留 25 列并增 4 列且 `aux_resource_ids` 升为 `DataType.LIST_ID`）；<br>&nbsp;&nbsp;• **1 张 `v1-only` 兼容表**：`tool_groups` 仅保留在 `v1` 注册表中供导入拼接，`v2` 中标记 `v1-only` 不再单独输出；<br>&nbsp;&nbsp;• **6 张新增 `v2` 持久化表**：`locations`、`tool_nonprod_events`、`lot_plans`、`transfer_events`、`qtime_audit`、`unscheduled`；<br>&nbsp;&nbsp;• 合计 `v2` 活跃数据集 **46 张**（加上 `tool_groups` `v1-only` 定义总计 47 项）。 | `v1` 消费者与既有 `tests/test_data_schema.py` 零破坏；`v2` 消费者显式传 `version=2`。 |
| `resilimes/schema/arrow.py` | 支持 `DataType.LIST_ID -> pa.list_(pa.string())` 与 `DataType.DURATION_MS -> pa.int64()`；`arrow_schema(ds, version=1|2)` 按版本写入 `b"resilimes.schema_version"`（`b"1"` 或 `b"2"`），`v2` 下所有 `DataType.LIST_ID` 列统一按 `pa.list_(pa.string())` 构建（不再只特判 `aux_resource_ids`）。 | 保持 `pyarrow` 为可选 `data` extra，默认 `version=1`。 |
| `resilimes/schema/validate.py` | `validate_table(table, name, *, version=1)` 支持按版本校验精确列集、非空约束与主键唯一性；`version=2` 额外校验 `("effective_from", "effective_until")` 区间（`inhibit_rules`），并明确 `schedule_events / tool_nonprod_events` 严格 `starts_at < ends_at`，而 `lot_plans` 允许 `SKIPPED` 零时长 `starts_at <= ends_at`。 | 默认 `version=1` 行为不变，保持既有零时长区间测试通过。 |
| `resilimes/schema/io.py` | `_prepare`、`table_from_records`、`write_parquet`、`write_dataset`、`read_parquet`、`scan_parquet` 全部新增可选参数 `version: Literal[1, 2] = 1`；`_csv_column_types()` 补齐 `DataType.DURATION_MS -> pa.int64()`，并按 `f.type != DataType.LIST_ID` 通用跳过列表列 CSV 类型推断（替代硬编码 `f.name != "aux_resource_ids"`）。 | 消除新 `DataType` 触发 `KeyError`，`v1` 既有调用零改动。 |
| `resilimes/scheduling/io/parquet_exporter.py` | 默认以 `version=2` 导出全套离线重放包；提供 `export_v1_projection=True` 开关，按 `get_dataset("schedule_events", version=1)` 精确 25 列投影并过 `validate_table(..., version=1)`。 | 保障外部 `v1` 消费者平滑过渡。 |

---

## 6. 路线 A：Rust / PyO3 迁移边界设计（`BD-04`）

为实现“Python 先锁定语义与测试，后续低风险逐模块迁 Rust（`resilimes_sched_core`）”的目标，**`CutBuilder` + `ConstraintRegistry` + `HeuristicScheduler` + `RollingControllerStateMachine`** 在阶段 3 即遵守以下 5 条数据结构纪律：

1. **纯值对象，无可变容器与 Python 回调**：上述 4 个模块的所有输入/输出类型均使用 `@dataclass(frozen=True, slots=True)` 与不可变基础类型（`int`、`float`、`bool`、`str`、`tuple`）；**所有逻辑映射字段（含 `group_state_hash`、`remembered_tools`、`chain_in_wip`、`release_caps` 及原带元组键的 `previous_locked_lot_targets`）在 `types/` 内存与规范 JSON 线上统一表示为按键字典序排序的 `tuple[KVStruct, ...]`**（如 `tuple[LockedLotTarget, ...]`，彻底避免可变 `dict` 与非 JSON 元组键），不传递闭包、函数指针或可变 `_Sim` 引用。
2. **统一 `int64` 毫秒与显式 `None`**：不依赖 Python `datetime` / 时区对象或浮点秒运算；缺失值显式用 `Optional[T]`，对应 Rust `Option<T>`。
3. **字符串 ID 内部整数池化预留**：`MasterDataRegistry` 内部按确定性排序为 `tool_id / unit_id / lot_id / recipe_id / location_id` 预留 `int32` 紧凑索引映射，Python 参考版先用可读 `str` 便于调试，Rust 核可直接按紧凑数组索引跑 O(1) 热循环。
4. **单边界与表级增量更新**：Python 与未来 Rust 核之间只跨越两条清晰边界：
   - 低频初始化与表级增量更新：`MasterDataBundle` + `PlanningBaseline`（分钟级变更的 `inhibit_rules` / `maintenance_windows` 通过表级增量接口 `update_table(table_name, rows, table_version)` 传入，不整包重序列化静态主数据）；
   - 高频滚动：`RawFabSnapshot` → `CutBuilder` → `ScheduleInput` → `Scheduler` → `RollingControllerStateMachine` → `ScheduleOutput`。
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

- **阶段 4（详细设计 `04_DETAIL_DESIGN.md`）**：给出每个模块的精确类签名、内部索引数据结构、CP-SAT 精确变量/约束方程、`explain_adapter.py` 字段映射（`binding_constraints -> DecisionProvenance.binding`、`policy_checkpoint_hash -> policy_id`）以及 `schema/v2` 46 张活跃表（含 `tool_groups` `v1-only` 共 47 项）的逐列代码迁移清单。
- **阶段 5（场景设计 `05_SCENARIOS.md`）**：设计覆盖 10 类约束、跨产品合批、`C13` 定时解挂、`C04` 停机改绑、`C16` 工艺间隔+换型、`C29` 光罩 `MOUNT`、8 场景状态机与 SMT2020 24h 影子滚动的标准验证场景集。
- **阶段 6（场景测试设计 `06_TEST_DESIGN.md`）**：建立需求追溯矩阵（RTM 100% 覆盖 `REQ-*`）、单元测试、属性测试（JSON 往返、双射不变式、单向导入检查）与开发种子 `1–5` 统合测试方案。
