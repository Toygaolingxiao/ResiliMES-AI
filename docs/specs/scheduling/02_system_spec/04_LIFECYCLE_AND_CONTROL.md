# 第 4 册 · 计划生命周期、重排控制与 P2/P3 交互式样

- **所属规格**：`SCHED-SS-v2.2` / 第 4 册（契约版本 `scheduling.io/v2`）
- **覆盖要件**：`REQ-F-16~18`、`REQ-E-04`、`REQ-E-05`

---

## 1. 计划生命周期状态机

```mermaid
stateDiagram-v2
    [*] --> DRAFT: Scheduler 输出候选 ScheduleOutput
    DRAFT --> REJECTED: 硬约束校验失败 / 双视图不一致
    DRAFT --> REJECTED: nervousness > 0.4 且无净改善 (非硬异常触发)
    DRAFT --> ACTIVE: 通过硬校验且满足替换条件
    ACTIVE --> ACTIVE: 新版被拒(nervousness_hold)，旧版自动续期 +300_000ms (renew_count < 3)
    ACTIVE --> SUPERSEDED: 新版变为 ACTIVE
    ACTIVE --> EXPIRED: now_ms >= valid_until_ms (未续期或已达续期上限)
    EXPIRED --> [*]: 进入 NO_ACTIVE_PLAN，P3 独立按本地规则运行
    SUPERSEDED --> [*]
    REJECTED --> [*]
```

---

## 2. 计划生效与续期决策表（无歧义 8 场景）

每次重排执行后，控制器严格按以下矩阵裁决状态转移：

| # | 上一版计划状态 | 断面裁定 | 新版硬校验 | 触发类型 | `nervousness > 0.4` 且无净改善 | 上版 `renew_count < 3` | 系统动作与结果 |
|---|---|---|---|---|---|---|---|
| 1 | 任意 | `Fatal` | — | 任意 | — | — | 拒绝本次断面；上版未过期则继续沿用，已过期则转 `NO_ACTIVE_PLAN`（P3 退回本地规则） |
| 2 | 无 / `EXPIRED` | 通过 | 失败 | 任意 | — | — | 新版标 `REJECTED(hard_constraint_violation / dual_view_mismatch)`；维持 `NO_ACTIVE_PLAN` |
| 3 | 无 / `EXPIRED` | 通过 | 通过 | 任意 | 忽略（无旧计划对比） | — | 新版生效为 `ACTIVE`，`valid_until_ms = as_of_ms + 900_000`，`renew_count = 0` |
| 4 | `ACTIVE` | 通过 | 失败 | 任意 | — | 任意 | 新版标 `REJECTED`；旧版**不续期**（硬错误不延寿），继续用到原 `valid_until_ms` |
| 5 | `ACTIVE` | 通过 | 通过 | `manual / tool_down / qtime_slack` | 跳过检查 | — | 新版强制生效为 `ACTIVE`（`override_nervousness = true`），旧版转 `SUPERSEDED` |
| 6 | `ACTIVE` | 通过 | 通过 | 其他 | 否（满足替换） | — | 新版生效为 `ACTIVE`，旧版转 `SUPERSEDED` |
| 7 | `ACTIVE` | 通过 | 通过 | 其他 | 是 | **是** | 新版标 `REJECTED(nervousness_hold)`；旧版续期 `valid_until_ms = max(valid_until_ms, as_of_ms) + 300_000`，`renew_count += 1` |
| 8 | `ACTIVE` | 通过 | 通过 | 其他 | 是 | **否（已达上限）** | 禁止再续期；新版强制生效为 `ACTIVE`（`override_nervousness = true`），旧版转 `SUPERSEDED` |

---

## 3. 重排触发与分级冷却防风暴规则

| 触发码（`trigger_reason`） | 优先级 | 触发条件 | 合并 / 冷却窗口 | 跳过 `nervousness` |
|---|---:|---|---|---|
| `manual` | 1 | 人工或测试显式触发 | `0s`（立即） | 是 |
| `tool_down` | 2 | 瓶颈机群或冻结负荷所在机台进入 `UDT / ENG` | `15s` 事件合并窗口 | 是 |
| `qtime_slack` | 2 | 任一 `OPEN_FEASIBLE` 硬窗口松弛 `< 600s` | `15s` 事件合并窗口 | 是 |
| `expiry` | 3 | `now_ms >= active_plan.valid_until_ms` | `0s` | 否 |
| `deviation_burst` | 4 | 自上次计划生效以来 P3 偏离次数 `> 8` | `60s` 冷却 | 否 |
| `wip_cap` | 4 | 任一 Q-time 链在链在制 `> release_caps[chain_id]` | `60s` 冷却 | 否 |
| `tick` | 5 | 距上次排程达到 `300s` | 固定 `300s` 周期 | 否 |

- 同一合并窗口内收到多个高优先级事件时，合并为一次断面裁定与排程，`trigger_reason` 取优先级最高者，其余事件记入触发日志。

---

## 4. P3 实时派工消费与现场否决协议

### 4.1 机台空闲（`what-next`）消费流程
1. 检查当前是否存在 `ACTIVE` 计划且 `now_ms < valid_until_ms`。若否，记录偏离码 `schedule_stale`，调用 P3 本地安全规则。
2. 取出该机台 `ToolSchedule.events` 中尚未开工且 `event_kind ∈ {"FROZEN", "PLANNED"}` 的队首作业。若队列为空，按本地规则处理。
3. 执行 P3 现场硬门控复核（采用第 3 册统一三值可行性接口）：批次已到达、机台仍合格、不跨 PM、不破硬 Q-time、合批满足或已到最大等待。
   - **全部 `allowed`**：按队首执行，履约计数 +1。
   - **任一项为 `denied` 或 `unknown`**：P3 行使现场否决权，按本地规则选出替代批次，记录 9 类偏离原因码之一（`qtime_urgent`、`batch_ready`、`setup`、`not_arrived`、`ineligible`、`tool_down`、`pm`、`hold`、`schedule_stale`），累加偏离计数并上报 `ScheduleFeedback`。

### 4.2 批次出站（`where-next`）消费流程
1. 批次完工后查询当前 `ACTIVE` 计划的 `lot_plans` 中该批次下一工序记录。
2. 若存在且 `commitment == "LOCKED"`（冻结区）：按 `target_tool_id` 与 `transport_priority` 发出搬送指引；若不存在或计划过期，按机群级默认路由送至目标机群缓冲。

### 4.3 上行反馈（`ScheduleFeedback`）
P3 与运行控制器定期汇总并向上反馈：
- `at_ms`、`active_plan_id`、`deviations_since_plan`、`deviation_by_reason: dict[str, int]`、`qtime_risk_lot_ids[]`、`tool_group_utils: dict[str, float]`、`nervousness`、`due_shortfall_lots`。
- 反馈不直接修改 P1 当班交期；交期缺口沉淀给 P1 下一次日计划重算使用。
