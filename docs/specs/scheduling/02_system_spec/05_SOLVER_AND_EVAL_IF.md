# 第 5 册 · 多解法接口、降级与审计式样（Solvers, Fallback & Provenance）

- **所属规格**：`SCHED-SS-v2.2` / 第 5 册（契约版本 `scheduling.io/v2`）
- **覆盖要件**：`REQ-F-12~15`、`REQ-E-05`、`REQ-NF-01~07`
- **协同基线**：`docs/design/OPTIMIZATION_ARCHITECTURE.md`、`resilimes/explain/schema.py`

---

## 1. 统一排程器接口（Pure Function Protocol）

所有排程解法必须实现统一无状态签名：

```python
class Scheduler(Protocol):
    name: str
    engine_mode: Literal["default_rule", "heuristic", "exact", "drl", "hybrid"]

    def schedule(self, inp: ScheduleInput, *, seed: int = 0) -> ScheduleOutput:
        """
        纯函数契约：
        1. 只读 inp，禁止修改入参；
        2. 禁止访问仿真器 _Sim、全局可变状态或环境变量密钥；
        3. 相同 (inp, config, seed) 必须返回确定性的 ScheduleOutput；
        4. 返回的 ScheduleOutput.meta.status 初始为 "DRAFT"，由外层校验与控制器裁决生效。
        """
```

---

## 2. 三类同级解法的外部接入规格

架构平等支持三类解法，均从同一 `ScheduleInput` 构造全厂 `ScheduleOutput`，受同一套 `validate_output()` 硬约束检验与字典序 Q-time 护栏评测：

| 解法类别 | `engine_mode` | 内部工作范围与硬约束保障 | `evidence_tier`（P5） |
|---|---|---|---|
| **1. 规则 / 多目标启发式** | `default_rule` / `heuristic` | 基于 `ScheduleInput` 完整特征（含 `group_wip` 下游负荷、合批状态、Q-time 三态）构造全厂 `24h`（可配 `24h–72h`）队列；可选 1 步前瞻与局部改进/ALNS；逐项记录因子贡献。 | `"recorded"` |
| **2. 启发式全厂 + 瓶颈精确优化** | `exact` / `hybrid` | 启发式铺全厂 `24h` 作为暖启动可行解，按 `bottleneck_load_ratio` 取 Top-K 瓶颈机群及关联 Q-time 链在 `exact_window_ms`（`4h–8h`）内建 CP-SAT 子问题（平行机台 + 不可用窗 + `OPEN_FEASIBLE` 硬约束 + 未来差分约束，跳过 `OPEN_BREACHED`）；解完写回同一全厂计划。 | 精确重排机群 `"attributed"`，其余机群 `"recorded"` |
| **3. 硬约束掩码 + 软加权 DRL 独立全厂解法** | `drl` | 独立从 `ScheduleInput` 抽取候选级（permutation-invariant）特征（严格带缺失掩码，不把 `null` 编为 `0`），在全厂前推构造中逐决策选 lot 或动态输出权重；**每一步必须经过第 3 册统一三值可行性掩码（`allowed` 才可选，`denied/unknown` 屏蔽）**；若某步掩码全空或策略抛错，当步立即退回启发式安全选择。 | `"attributed"`（退回时 `"recorded"`） |

---

## 3. 耗时上限与确定性降级规则

| 解法 | 默认墙钟上限（`24h` 全厂 / `4h–8h` CP-SAT 子窗） | 超时 / 异常降级行为 | `fallback_reason` 枚举 |
|---|---|---|---|
| 断面构建 `CutBuilder` | `< 100 ms` | 发生 `Fatal` 抛 `CutValidationError`，外层维持旧计划或退回 P3 本地规则 | — |
| 规则 / 启发式 | Python 参考实现 `< 2.0 s`（迁 Rust 后 `< 500 ms`） | 异常时退回最简 FIFO/Q-time 安全规则 | `"solver_error"` |
| 瓶颈 CP-SAT | `< 2.0 s`（硬时限可配） | 超时返回当前最佳可行解；无可行解、不可行、缺 `ortools` 或抛错时退回暖启动启发式解 | `"time_limit"` / `"infeasible"` / `"unavailable"` / `"solver_error"` |
| DRL 独立解法 | Python 参考实现 `< 2.0 s`（迁 Rust 后 `< 500 ms`） | 动作掩码全空、模型缺失或运行抛错时退回启发式安全基线 | `"policy_mask_empty"` / `"unavailable"` / `"policy_error"` |

---

## 4. `PlanProvenance`（P5 解释与审计契约）

每份 `ScheduleOutput` 必须携带完整的 `provenance`，不依赖隐式日志即可回溯决策出处：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `source` | `enum` | 是 | `"rule" \| "solver" \| "policy" \| "fallback"` |
| `evidence_tier` | `enum` | 是 | 对齐 `resilimes/explain/schema.py`：`"recorded" \| "attributed" \| "unknown"` |
| `fallback_reason` | `str` | 是 | 正常为 `""`，降级时取 §3 枚举值 |
| `profile_id` / `profile_hash` | `str` | 是 | 本次使用的 `WeightProfile` 版本与哈希 |
| `policy_checkpoint_hash` | `str \| null` | 否 | `drl` 模式必填（权重文件 SHA-256），其余为 `null` |
| `solve_wall_ms` | `int64` | 是 | 实际求解墙钟耗时（毫秒） |
| `solver_status` / `solver_gap` | `str\|null` / `float\|null` | 否 | CP-SAT 返回状态（`OPTIMAL/FEASIBLE/UNKNOWN`）与最优间隙 |
| `binding_constraints` | `list[str]` | 是 | 影响本轮关键排序的约束 ID 列表（Q-time `instance_id`、瓶颈 `tool_group_id`、PM ID） |

---

## 5. 离线重放包与评测护栏规格

1. **离线重放包格式**：任意一次排程可导出为目录 `replay/<snapshot_id>_<plan_id>/`，包含：
   - `input.json`（规范 JSON `ScheduleInput`）与/或对应 Parquet 输入表引用；
   - `output.json`（规范 JSON `ScheduleOutput`）；
   - `schedule_events.parquet`（纯生产事件）、`tool_nonprod_events.parquet`（非生产机台占用）与 `aux_resource_events.parquet`（第 2 册 §5 导出，可直接通过 `validate_table` 校验并供 KPI 分析与甘特渲染）。
2. **开发集评测纪律**：
   - 方案对照按字典序先检查 **Q-time 违规 ≤ 默认基线**，再比较准时率、吞吐量、周期时间与二次搬送率，同时输出 Pareto 前沿。
   - 调参与离线对比严格限定开发种子 `1–5`（RL 训练仅用 `3–5`）；禁止触碰保留种子 `6–8` 与已使用留出种子 `9–18`。
