# 第 4 册 · 计划生命周期、重排控制与 P2/P3 交互式样

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **所属规格**：`SCHED-SS-v2.3` / 第 4 册（契约版本 `scheduling.io/v2`）
- **覆盖要件**：`REQ-F-16~18`、`REQ-E-04`、`REQ-E-05`

---

## 1. 计划生命周期状态机

```mermaid
stateDiagram-v2
    [*] --> DRAFT: Scheduler 输出候选 ScheduleOutput
    DRAFT --> REJECTED: 硬约束校验失败 / 双视图不一致
    DRAFT --> REJECTED: 近期窗口 nervousness > 0.4 且未达 min_improve (非硬异常触发)
    DRAFT --> ACTIVE: 通过硬校验且满足替换条件
    ACTIVE --> ACTIVE: 新版被拒(nervousness_hold)，旧版保底续期 max(valid_until_ms, as_of_ms + 300_000) (renew_count < 3)
    ACTIVE --> SUPERSEDED: 新版变为 ACTIVE
    ACTIVE --> EXPIRED: now_ms >= valid_until_ms (未续期或已达续期上限)
    EXPIRED --> [*]: 进入 NO_ACTIVE_PLAN，P3 独立按本地规则运行
    SUPERSEDED --> [*]
    REJECTED --> [*]
```

---

## 2. 计划生效与续期决策表（无歧义 8 场景）

每次重排执行后，控制器严格按以下矩阵裁决状态转移（所有时间均以 `int64` 毫秒计算）：

| # | 上一版计划状态 | 断面裁定 | 新版硬校验 | 触发类型 | 近期窗口 `nervousness > 0.4` 且未达 `min_improve` | 上版 `renew_count < 3` | 系统动作与结果 |
|---|---|---|---|---|---|---|---|
| 1 | 任意 | `Fatal` | — | 任意 | — | — | 拒绝本次断面；上版未过期则继续沿用，已过期则转 `NO_ACTIVE_PLAN`（P3 退回本地规则） |
| 2 | 无 / `EXPIRED` | 通过 | 失败 | 任意 | — | — | 新版标 `REJECTED(hard_constraint_violation / dual_view_mismatch)`；维持 `NO_ACTIVE_PLAN` |
| 3 | 无 / `EXPIRED` | 通过 | 通过 | 任意 | 忽略（无旧计划对比） | — | 新版生效为 `ACTIVE`，`valid_until_ms = as_of_ms + 900_000`，`renew_count = 0` |
| 4 | `ACTIVE` | 通过 | 失败 | 任意 | — | 任意 | 新版标 `REJECTED`；旧版**不续期**（硬错误不延寿），继续用到原 `valid_until_ms` |
| 5 | `ACTIVE` | 通过 | 通过 | `manual / tool_down / qtime_slack` | 跳过检查 | — | 新版强制生效为 `ACTIVE`（`override_nervousness = true`），旧版转 `SUPERSEDED` |
| 6 | `ACTIVE` | 通过 | 通过 | 其他 | 否（满足替换） | — | 新版生效为 `ACTIVE`，旧版转 `SUPERSEDED` |
| 7 | `ACTIVE` | 通过 | 通过 | 其他 | 是 | **是** | 新版标 `REJECTED(nervousness_hold)`；旧版保底续期 `valid_until_ms = max(valid_until_ms, as_of_ms + 300_000)`（仅确保撑到下一次 5 分钟节拍，不把剩余有效期叠加滚大），`renew_count += 1` |
| 8 | `ACTIVE` | 通过 | 通过 | 其他 | 是 | **否（已达上限）** | 禁止再续期；新版强制生效为 `ACTIVE`（`override_nervousness = true`），旧版转 `SUPERSEDED` |

---

## 3. 重排触发与边沿防风暴规则

所有触发阈值与冷却窗口均以 `int64` 毫秒配置（`schedule_parameters` 可覆盖默认值）：

| 触发码（`trigger_reason`） | 优先级 | 触发条件（防重排风暴规则） | 合并 / 冷却窗口 | 跳过 `nervousness` |
|---|---:|---|---|---|
| `manual` | 1 | 人工或测试显式触发 | `0 ms`（立即） | 是 |
| `tool_down` | 2 | 瓶颈机群或冻结负荷所在机台新进入 `UDT / ENG`（状态跃迁触发） | `15_000 ms` 事件合并窗口 | 是 |
| `qtime_slack` | 2 | **边沿触发**：任一 `OPEN_FEASIBLE` 硬窗口实例首次跌破 `600_000 ms`（10 min），或相对当前 `ACTIVE` 计划预测松弛进一步恶化 `>= 120_000 ms`；同一 `instance_id` 在 `180_000 ms` 内不重复触发 | `15_000 ms` 事件合并窗口 | 是 |
| `expiry` | 3 | `now_ms >= active_plan.valid_until_ms` | `0 ms` | 否 |
| `deviation_burst` | 4 | **增量计数**：自上一次触发（或计划生效）以来的 P3 偏离增量次数 `> 8`；触发后立即重置该增量计数，防止新版被拒后每分钟重复触发 | `60_000 ms` 冷却 | 否 |
| `wip_cap` | 4 | 任一 Q-time 链在链在制由 `<= cap` 跃迁为 `> release_caps[chain_id]` | `60_000 ms` 冷却 | 否 |
| `tick` | 5 | 距上次排程达到 `300_000 ms`（5 min） | 固定 `300_000 ms` 周期 | 否 |

- 同一合并窗口内收到多个高优先级事件时，合并为一次断面裁定与排程，`trigger_reason` 取优先级最高者，其余事件记入触发日志。

### 3.1 单飞锁与 P2 / P3 职责边界（P2 仅消费 `ScheduleInput`）

1. **P2 排程器严守纯快照边界**：P2 每次排程只读取不可变输入快照 `ScheduleInput` 并输出 `ScheduleOutput`，**不感知、也不在发布前去对账求解耗时（`0.5–2.0 s`）期间工厂实时流的变化**。
2. **控制器单飞锁（Single-Flight）**：同一时刻最多运行 1 个 P2 求解任务。若求解过程中收到更高优先级的重排触发（如 `manual` / `tool_down`），控制器不强杀求解进程，仅置位 `pending_replan` 并记录最高优先级触发码；当前求解结束后若 `pending_replan` 已置位，可直接放弃旧结果并立即基于最新输入重新切出 `ScheduleInput` 求解。
3. **求解期间现场漂移由 P3 现场否决**：若在 P2 求解的 1–2 秒内现场机台已提前开工、批次已移动或机台突发故障，由 P3 在消费 `what-next` 队首时通过现场硬校验即时否决并按本地规则派工，同时上报偏离原因码。

---

## 4. P3 实时派工消费与现场否决协议

### 4.1 机台 / 腔体空闲（`what-next`）消费流程
1. 检查当前是否存在 `ACTIVE` 计划且 `now_ms < valid_until_ms`。若否，记录偏离码 `schedule_stale`，调用 P3 本地安全规则。
2. 取出该机台 `ToolSchedule.events` 中尚未开工、`event_kind ∈ {"FROZEN", "PLANNED"}` 且**匹配当前空闲腔体 `unit_id`**（`unit_id` 为 `null` 或 `"MAIN"` 时按整机匹配）的队首作业。若匹配队列为空，按本地规则处理。
3. 执行 P3 现场硬约束复核（采用第 3 册统一三值可行性接口）：批次尚未在别处开工、已到达、机台与端口仍合格、不跨 PM、不破硬 Q-time、合批满足或已到最大等待。
   - **全部 `allowed`**：按队首执行，履约计数 +1。
   - **任一项为 `denied` 或 `unknown`**：P3 行使现场否决权，按本地规则选出替代批次，记录 9 类偏离原因码之一（`qtime_urgent`、`batch_ready`、`setup`、`not_arrived`、`ineligible`、`tool_down`、`pm`、`hold`、`schedule_stale`），累加偏离计数并上报 `ScheduleFeedback`。

### 4.2 批次出站（`where-next`）消费流程
1. 批次完工后查询当前 `ACTIVE` 计划的 `lot_plans` 中该批次下一工序实例 `(lot_id, next_step_id, pass_count)` 的记录。
2. 若存在且 `commitment == "LOCKED"`（冻结区）：P3/MCS 读取目标机台实时 `port_states[]`，挑选一个 `EMPTY` 且兼容 `carrier_type / sub_lot_type` 的进料端口置为 `RESERVED(lot_id)`，按 `target_tool_id` 与 `transport_priority` 下发搬送指令；若不存在或计划过期，按机群级默认路由送至目标机群缓冲。

### 4.3 上行反馈（`ScheduleFeedback`）
P3 与运行控制器定期汇总并向上反馈（完整逐项字段、类型与可空定义见 [22_output_audit_and_summary.md](./tables/22_output_audit_and_summary.md) §7）：
- 核心字段：`at_ms`、`active_plan_id`、`deviations_since_plan`、`deviations_since_last_trigger`、`deviation_by_reason`、`qtime_risk_lot_ids`、`tool_group_utils`、`nervousness`、`due_shortfall_lots`。
- 反馈不直接修改 P1 当班交期；交期缺口记录下来供 P1 下一次日计划重算使用。
