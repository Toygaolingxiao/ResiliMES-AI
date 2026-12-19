# ResiliMES 架构

日期：2026-12-19。本文是现行架构基准。旧的 P1/P2/P3 三层、独立 RTD / dispatch 模块、以及 `resilimes/scheduling/` 单包分层，不再作为设计依据。

产品是排程系统。一次排程的交付物是 `ScheduleOutput`。`what-next` / `where-next` 是这份计划的两个视图，供 Gantt 和复算使用。规则求解内部可以按时间选下一个动作，那是 `schedule` 的构造算法。

## 1. 模块

| 模块 | 职责 | 不做 |
|---|---|---|
| `contracts` | 运行契约 `ScheduleInput` / `ScheduleOutput`，hash，秒/毫秒/微秒换算 | 判定、排程、读仿真器 |
| `dataplat` | 读原始源，裁决候选机台清单，切出钉 hash 的 `ScheduleInput` | 挑动作、写计划、推进状态 |
| `judge` | 约束表 + 机制，对候选动作做三值判定并给证据 | 选 lot、改状态、整理资格来源 |
| `state` | 由断面水合，按已判定动作或计划事件推进，快照与重放 | 自己决定派谁上机 |
| `validate` | 从断面 + `ScheduleOutput` 独立复算硬约束与双视图 | 调用 schedule 内部缓存 |
| `plan` | 产品 / 订单级投料、产能配额、纳期目标 | lot tier / score / band / rank |
| `priority` | 把计划目标译成 lot 优先度，叠加可审计人工 override | 挑机台、改计划 |
| `schedule` | 唯一排程核。规则构造、日后 CP-SAT / RL 共用 `schedule()` | 现场 what-next 服务、自算 lot 优先度 |
| `explain` | 用计划证据回答为什么这样排 | 改计划、编造未记录的理由 |
| `console` | HTTP、Gantt、页面。组合根，可编排一次排程或一次评价跑 | 自己算排程或判定 |

宿主 `simhost` 提供 SMT2020 工厂时钟、故障与 PM 日历、KPI。评价时：切断面，调 `schedule`，按计划推进或按同一规则回放，再记账。宿主不得内嵌第二套排程器。

不设独立 dispatch / RTD 模块，也不设独立 what-next 在线服务。

## 2. 一次排程

1. `dataplat` 读源，裁决资格与候选清单，产出 `ScheduleInput`。
2. `plan` 给出产品 / 订单级目标。
3. `priority` 生成 lot 优先度，合并未过期 override。
4. `schedule` 读断面、优先度、约束表，写出 `ScheduleOutput` 与 DecisionRecord。
5. `validate` 独立复算。硬违规或双视图不一致时，计划不得标为可用。
6. `dataplat` 保存结果计划。
7. `console` / `explain` 读计划和证据。

滚动重排是再次切断面、再次排程。触发条件是周期、故障、人工，不是每一次机台完工。

## 3. 契约与时间

三份契约分开：

- 落盘 catalog：Parquet，`timestamp_us`、`duration_s`。现行实现仍在 `resilimes/schema/`。
- 运行断面与计划：`ScheduleInput` / `ScheduleOutput`，int64 毫秒。
- 约束表：机制行 + 版本 hash。现行实现仍在 `resilimes/judge/table.py`。

秒、毫秒、微秒只在 `contracts.timebase` 换算。`smt` 内部若暂时仍用秒，只许在宿主适配边界转换。

搬送时长沿用既有口径：同 STNGRP 1 分钟，跨 STNGRP 3 分钟。

## 4. 依赖

```text
contracts
  <- dataplat, judge, state, validate, plan, priority, schedule, explain, console
dataplat.adapters 可以读 smt.fab
judge 只读 contracts
state 读 contracts 与 judge
validate 读 contracts、judge、state，不读 schedule
schedule 读 contracts、dataplat、judge、state、validate、priority
console 编排，不计算计划
```

生产包在对拍完成前不得反向导入新核。

## 5. 代码现状（2026-12-19）

新核包已经按上表拆开：`contracts`、`dataplat`、`judge`、`state`、`validate`、`schedule`。`CutBuilder` 只出 `ScheduleInput`。水合在 `state.hydrate`。

仍在运行、尚未撤掉的路径：

- `resilimes serve` 仍从 `resilimes.api` 进入。
- 锁定 KPI 仍由 `smt.simulate` 调用 `dispatch.decide` 跑出。这是对照臂，不是目标架构里的独立模块。
- 样例车间恢复回路仍走 `domain.schedule_plant`、`agents.orchestrator`。
- `plan` 目前转发 `planning`。`console` / `simhost` 目前是边界包。
- `schedule()` 已能水合和装表，规则构造尚未写入机台时间轴。未排出的 lot 记入 `unscheduled`，计划保持 `DRAFT`。

对拍通过后，撤掉 `dispatch` 和第二套排程器，console 改读 `ScheduleOutput`。

已删除、不再保留的旧架构代码：

- `resilimes/scheduling/` 转发包
- `resilimes/kernel/aps.py`、`dispatch.py`、`erp.py`

`kernel/score.py` 仍被 `smt` 与 `planning` 使用，暂留。

## 6. 相关文档

- 约束机制：[`docs/design/CONSTRAINT_MECHANISMS.md`](design/CONSTRAINT_MECHANISMS.md)
- 排程规格：[`docs/specs/scheduling/`](specs/scheduling/)
- 基本设计：[`docs/specs/scheduling/03_BASIC_DESIGN.md`](specs/scheduling/03_BASIC_DESIGN.md)
- KPI 锁定：[`docs/HARD_QTIME.md`](HARD_QTIME.md)
