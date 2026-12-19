# 第 5 册 · 多解法接口、降级与审计式样（Solvers, Fallback & Provenance）

> **状态（2026-12-19）**：模块边界以 `docs/ARCHITECTURE.md` 为准。契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集。约束语义以 12 机制 + 约束表为准，旧 33 类编号只作 legacy 追溯。本文件是系统式样，不表示规则 `schedule()` 已写出完整机台时间轴。

- **所属规格**：`SCHED-SS-v2.4` / 第 5 册（契约版本 `scheduling.io/v2`）
- **覆盖要件**：`REQ-F-12~15`、`REQ-F-25`、`REQ-E-05`、`REQ-NF-01~07`
- **协同基线**：`docs/ARCHITECTURE.md`、`resilimes/explain/schema.py`、`resilimes/optimize/explain_bridge.py`、`resilimes/optimize/config.py`。唯一入口是 `resilimes.schedule.schedule`。

---

## 1. 统一排程器接口（Pure Function Protocol）

所有排程解法必须走同一入口 `resilimes.schedule.schedule`：

```python
def schedule(
    inp: ScheduleInput,
    *,
    seed: int = 0,
    table: ConstraintTable | None = None,
) -> ScheduleOutput:
    """
    纯函数契约：
    1. 只读 inp 与共享只读主数据/基线缓存，禁止修改入参；
    2. 禁止访问仿真器 _Sim、实时工厂流、全局可变状态或环境变量密钥；
    3. 相同 (inp, table, config, seed) 必须返回逐位一致的 ScheduleOutput；
    4. 返回的 ScheduleOutput.meta.status 初始为 "DRAFT"，由 validate 与控制器裁决生效。
    5. 规则、CP-SAT、RL 都从本函数进入。内部可以按时间选下一个动作，那是构造算法。
    """
```

现行实现：`schedule()` 水合状态、装约束表，规则构造尚未写入 `tool_schedules` / `lot_plans`。未排出的 lot 记入 `unscheduled`，`reason_code="construct_not_wired"`，计划保持 `DRAFT`。这不是交付状态。

---

## 2. 三类同级解法的外部接入规格

架构平等支持三类解法，均从同一 `ScheduleInput` 构造全厂 `ScheduleOutput`，受同一套 `validate_output()` 硬约束检验与字典序 Q-time 指标底线评测：

| 解法类别 | `engine_mode` | 内部工作范围与硬约束保障 | `PlanProvenance.source` / `evidence_tier`（与 `explain_bridge.py` 一致） |
|---|---|---|---|
| **1. 规则 / 多目标启发式** | `default_rule` / `heuristic` | 基于 `ScheduleInput` 完整特征（含 `group_wip` 下游负荷、合批状态、Q-time 三态，严格保证 `OPEN_FEASIBLE > OPEN_BREACHED > 普通批次`）构造全厂 `24h`（可配 `24h–72h`）队列；可选 1 步前瞻与局部改进/ALNS；逐项记录因子贡献。 | `source = "rule"`，决策记录 `evidence_tier = "recorded"` |
| **2. 启发式全厂 + 瓶颈精确优化** | `exact` / `hybrid` | 启发式铺全厂 `24h` 作为暖启动可行解；按 `bottleneck_load_ratio` 降序选出 **Top-K（默认 `K = 5`）个在线可用瓶颈机群**（跳过 `up_tool_count == 0` 的全宕机群；负荷比相同按 `queued_work_ms` 降序、再按 `tool_group_id` 字典序打破并列）及关联 Q-time 链，在 `exact_window_ms`（默认 `4h`，可配 `4h–8h`）内**直接用 `int64` 毫秒**建立 CP-SAT 子问题；跨出 Top-K 的 Q-time 链外部步骤以启发式结果作为固定时间边界传入子问题，解完写回同一全厂计划。 | `source = "solver"`，精确重排机群 `evidence_tier = "attributed"`，其余启发式机群 `"recorded"` |
| **3. 硬约束掩码 + 软加权 DRL 独立全厂解法** | `drl` | 独立从 `ScheduleInput` 抽取候选级（permutation-invariant）特征（严格带缺失掩码，不把 `null` 编为 `0`），在全厂前推构造中逐决策选 lot 或动态输出权重；**每一步必须经过第 3 册统一三值可行性掩码（`allowed` 才可选，`denied/unknown` 屏蔽）**；若某步掩码全空或策略抛错，当步立即退回启发式安全选择。 | `source = "rl"`（退回时 `"fallback"`）；动作选择本身 `evidence_tier = "recorded"`，涉及神经网络权重归因解释时 `evidence_tier = "unknown"`（与 `explain_bridge.tier_for("rl", explaining_weights=True)` 一致） |

---

## 3. 外置统一评分函数与替换改善门限（`objective_value` & `min_improve`）

为保证不同解法（规则 / 混合 CP-SAT / DRL / 降级回退）产出的 `ScheduleOutput` 之间 `objective_delta` 可直接比较，**`PlanDiff.objective_value` 不由各求解器私有计算，而是由外置统一评分函数 `score_schedule(inp, out, weight_profile) -> float` 基于 `PlanMetrics` 与 `WeightProfile` 计算**：

1. **评分公式（越大越好）**：
   $$\text{objective\_value} = \sum_{k \in \text{ASPECTS}} w_k \cdot \tilde{m}_k(out) - M_{\text{breach}} \cdot N_{\text{new\_qt\_viol}}$$
   其中 $\tilde{m}_k(out)$ 为按基准尺度归一化后的各项指标（准时率、吞吐量、瓶颈利用率、换型占比负值、批次等待/周期负值、未 Hold `OPEN_BREACHED` 批次逾期延迟负值），$w_k$ 取自 `WeightProfile`，硬 Q-time 新违规惩罚项 $M_{\text{breach}}$ 压倒所有软项（且硬校验阶段 `expected_new_qtime_violations > 0` 直接拒收）。
2. **变动抑制替换门限（`min_improve`）**：
   - 当近期窗口（默认 `4h`）`nervousness > 0.4` 且非硬异常触发时，新版计划必须同时满足：① 通过全部硬校验且 `expected_new_qtime_violations <= 上版值`；② 相对净改善达到 `min_improve`：
     $$\frac{\text{objective\_value}_{\text{new}} - \text{objective\_value}_{\text{prev}}}{\max(|\text{objective\_value}_{\text{prev}}|, \epsilon)} \ge \text{min\_improve}$$
   - `min_improve` 默认值为 **`0.02`（即相对净改善 `>= 2%`）**，可通过 `schedule_parameters` 调整（与 `resilimes/optimize/config.py` 局部搜索微调步长 `1e-6` 独立区分）。

---

## 4. 耗时上限与确定性降级规则

| 解法 | 默认墙钟上限（`24h` 全厂 / `4h–8h` CP-SAT 子窗） | 超时 / 异常降级行为 | `fallback_reason` 枚举 |
|---|---|---|---|
| 断面构建 `CutBuilder` | `< 100 ms` | 发生 `Fatal` 抛 `CutValidationError`，外层维持旧计划 | — |
| 规则 / 启发式 | Python 参考实现 `< 2.0 s`（迁 Rust 后 `< 500 ms`） | 异常时退回最简 FIFO/Q-time 安全规则 | `"solver_error"` |
| 瓶颈 CP-SAT | `< 2.0 s`（硬时限可配） | 超时返回当前最佳可行解；无可行解、不可行、缺 `ortools` 或抛错时退回暖启动启发式解 | `"time_limit"` / `"infeasible"` / `"unavailable"` / `"solver_error"` |
| DRL 独立解法 | Python 参考实现 `< 2.0 s`（迁 Rust 后 `< 500 ms`） | 动作掩码全空、模型缺失或运行抛错时退回启发式安全基线 | `"policy_mask_empty"` / `"unavailable"` / `"policy_error"` |

---

## 5. `PlanProvenance`（explain 解释与审计契约）

每份 `ScheduleOutput` 必须携带完整的 `provenance`，不依赖隐式日志即可回溯决策出处，枚举值严格与 `resilimes/optimize/explain_bridge.py` 及 `resilimes/explain/schema.py` 保持一致：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `source` | `enum` | 是 | `"rule" \| "solver" \| "rl" \| "fallback"`（与 `explain_bridge.SOURCES` 一致） |
| `evidence_tier` | `enum` | 是 | `"recorded" \| "attributed" \| "unknown"`（与 `explain/schema.TIERS` 一致；RL 权重归因固定 `"unknown"`） |
| `fallback_reason` | `str` | 是 | 正常为 `""`，降级时取 §4 枚举值 |
| `profile_id` / `profile_hash` | `str` | 是 | 本次使用的 `WeightProfile` 版本与哈希 |
| `policy_checkpoint_hash` | `str \| null` | 否 | `drl` 模式必填（权重文件 SHA-256），其余为 `null` |
| `solve_wall_ms` | `int64` | 是 | 实际求解墙钟耗时（毫秒） |
| `solver_status` / `solver_gap` | `str\|null` / `float\|null` | 否 | CP-SAT 返回状态（`OPTIMAL/FEASIBLE/UNKNOWN`）与最优间隙 |
| `binding_constraints` | `list[str]` | 是 | 影响本轮关键排序的约束 ID 列表（Q-time `instance_id`、瓶颈 `tool_group_id`、PM `instance_id`） |

---

## 6. 离线重放包与评测指标底线规格

1. **离线重放包格式**：任意一次排程可导出为目录 `replay/<snapshot_id>_<plan_id>/`，包含：
   - `input.json`（规范 JSON `ScheduleInput`）与只读 `master_ref` / `planning_baseline_hash` 切片引用；
   - `output.json`（规范 JSON `ScheduleOutput`）与 `output_meta.json`；
   - 完整列式输出集：`schedule_events.parquet`（纯生产事件）、`tool_nonprod_events.parquet`（非生产机台占用）、`aux_resource_events.parquet`（辅助资源占用）、`lot_plans.parquet`（批次双视角轨迹）、`transfer_events.parquet`（搬送段）、`qtime_audit.parquet`（Q-time 审计）与 `unscheduled.parquet`（未排清单）。
2. **开发集评测纪律**：
   - 方案对照按字典序先检查 **Q-time 违规 ≤ 默认基线**（不可突破的指标底线），再比较准时率、吞吐量、周期时间与物理二次搬送率，同时输出 Pareto 前沿。
   - 调参与离线对比严格限定开发种子 `1–5`（RL 训练仅用 `3–5`）；禁止触碰保留种子 `6–8` 与已使用留出种子 `9–18`。
