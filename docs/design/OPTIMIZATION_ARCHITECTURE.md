# 全厂优化引擎架构

- 日期：2026-12-12（状态更新：2026-12-15）
- 状态：设计。本文决定模块边界和算法合同。默认派工路径保持不变。**下文的开关、层级与角色描述是设计目标，不是当前运行实态**；实态见紧接的「实态（2026-12-15）」。
- 依据：`docs/ARCHITECTURE_LAYERS.md`、`docs/PRODUCT_ARCHITECTURE.md`、`docs/QTIME_R2.md`、`docs/HARD_QTIME.md`、`docs/SCHED_PREREG.md`、缺口清单 `docs/roadmap/GAP_INVENTORY.md`、算法调研 `docs/research/SCHEDULING_ALGORITHMS_SURVEY.md`（后两份撰写时在分支上，现已在仓库内）。约束与数据契约的现行规格见 `docs/specs/scheduling/`（#215：23 张分表覆盖 41 数据集、单一 `scheduling.io/v2`、编号 C01–C33 与 `docs/design/CONSTRAINT_SEMANTICS.md` 对齐）。

## 实态（2026-12-15，未接线清单）

- `RESILIMES_OPT_ENGINE` **未接线**：`EngineConfig.from_env()` 没有生产调用方。在生产路径上设置这个环境变量静默无效，非法值也不会报错——与下文不变量 1「其他值直接报错」的设计目标相反。在接线之前，不要按本文的开关表操作或宣称引擎已可通过环境变量打开。
- `drl_role`、`min_confidence`、Q-time 约束图、四层 `WeightProfile` 等多部件尚无生产消费者；下文对它们的描述是合同设计，不是已生效行为。
- CMA-ES 在全仓不存在（0 命中）；GRPO 只有名字（论文对照），没有实现。文档与对外材料不得宣称两者已实现。
- `numpy` 未在依赖中声明（下文模块表里 `policy.py` 的「numpy PPO」即指此未声明依赖）。
- 可选引擎的 sim_hook 重排可以绕过组批联合准入（`admit_batch`）；硬 Q-time 闸门是 origin 准入，不是全程保证（见 `docs/HARD_QTIME.md`）。
- GDPO 2 小时训练窗护栏信号方差为 0、评估 runner 不在仓库、三臂无逐种子归档；新鲜留出种子 14–18 已被 GDPO 预注册主张占用且判定 guardrail_failed。见 `docs/design/GDPO.md` 与 `OPTIMIZATION_EVAL.md`。

调研的结论直接采用：没有厂商靠单一“最优算法”。生产系统是分层混合——计划层启发式加 LP/MILP，详细排程是构造启发式加局部搜索或 CP/MILP 分解，实时派工几乎都是加权规则，再用仿真验证。半导体里比较接近的做法是 Flexciton 的分解 MILP + 启发式、大约 5 分钟滚动一次；SAP PP/DS Optimizer 是遗传加约束规划；Quintiq 明确写多数优化器是真优化和启发式的组合。Applied RTD、FabTime 是加权派工规则。

由此定下的取舍：

- Q-time 是派工的一等因子（QTCR / QTS），入口用在制限量，不用纯预约占住设备。
- 精确求解只作为可选模式，作用在瓶颈机群、组批和 Q-time 链的时间窗上，不建一个覆盖全厂每一台设备的单体模型。
- 解释层分开写「规则打分」和「求解器决策」。求解器结论用反事实重解做观测归因，不伪装成记录到的原因。
- 强化学习只做离线：派工策略、投片策略，或调启发式权重。上线动作必须能被掩码挡住，并退回启发式。
- 大语言模型不参与选 lot，只走现有解释层。

本文要优化的是整厂，跨多个时间层、多个目标，而不是单看当前这一步。整厂靠「启发式铺全厂 + 精确求解只重做瓶颈窗口」拼起来。默认关闭。`make_sim` / `select_lots` 在不挂可选引擎时，决策与现在相同。

## 0. 不变量

下面几条是硬约束，实现违反任何一条就停，不合入。

1. 新行为全部可选。环境变量 `RESILIMES_OPT_ENGINE` 未设置或等于 `off` 时，引擎不参与决策。合法值只有 `off`、`heuristic`、`exact`、`drl`。其他值直接报错。（设计目标；2026-12-15 实态：该开关未接线，设置后静默无效、非法值不报错，见文首实态清单。）
2. 种子 1 和 2、24 小时、默认 plan 模式（不设置 `RESILIMES_SCHED_MODE`）的 KPI 必须与改动前一致。`kpi-baseline` 锁定的 7 天 plan+hard 数字（种子 1–3）和 `benchmark_ci_lock.json` 的 48 小时数字同样不许漂。漂了就停下来报告，不改基线、不合入。
3. 全套测试在默认 plan 模式和 `RESILIMES_SCHED_MODE=strict_qtime` 下都要通过。
4. `resilimes.explain` 仍然可以单独安装。优化包可以调用解释层的公开接口；解释层不许 import `resilimes.optimize`、仿真器或求解器。
5. 不改日文默认界面。本引擎不加页面。
6. 不打印、不记录环境变量里的密钥或令牌。引擎只读 `RESILIMES_OPT_ENGINE` 这一个开关。
7. `resilimes/domain/cpsat.py` 仍是样例车间的参考评分，不改成 SMT2020 的求解器。`hard_qtime._CHAIN_LINKS` 保持 1，默认路径不把链式窗口捆在一起。新的约束图只在可选引擎里生效。

现有代码已经有的，引擎复用而不重写：

| 已有 | 位置 | 引擎怎么用 |
|---|---|---|
| 日计划：倒排步交期、光刻产能 | `resilimes/smt/planning.py` | 计划层目标的输入 |
| 5 分钟重排节拍 | `simulate.REPLAN_SEC = 300` | 滚动层的默认刷新周期 |
| 派工门 G0–G7、九个偏离原因 | `resilimes/dispatch/select.py` | 默认路径原样保留 |
| 硬 Q-time 看板与放行 | `resilimes/smt/hard_qtime.py` | 默认路径原样保留；可选引擎另建约束图 |
| 数据集 CQT | `Route.cqt_limit` / `cqt_target` | 约束图里的单窗，kind = `single` |
| 决策记录 | `explain/record.py` 的 `DecisionRecord` | 可选引擎把出处挂在旁边，不改这条记录的字段合同 |
| 证据三档 | `explain/schema.py`：recorded / attributed / unknown | 见 Explainability |
| 留出种子账本 | `data/smt2020/seed_registry.json`、`smt/prereg.py` | 见评估。开发种子 1–5，已曝光 9–13，新鲜留出从账本的下一块起 |

## Layers and horizons

四个层同时在，慢层给目标和约束，快层回传做不到的事。快层不重算慢层已经定下来的交期和投片上限，只在自己的窗口里排。任何一层缺席或过期，下一层退回本地规则，不停线。

| 层 | 代号 | 窗口 | 默认刷新 | 计划有效期 | 回答的问题 |
|---|---|---|---|---|---|
| 计划 | `planning` | 向前 14 天，桶 = 1 天 | 每周；若交期缺口超过配置阈值则改为每天 | 到下一个日桶边界，最长 24 小时 | 各产品每天放行多少、瓶颈机群日产能、每步最晚开工（沿用 `planning.py` 的倒排） |
| 投片控制 | `release` | 一个班，默认 12 小时（可配 8 或 12） | 换班；链内在制超过上限时立即收紧 | 到本班结束 | 本班放行几片；每条 Q-time 链的入口在制上限 |
| 滚动排程 | `rolling` | 默认 4 小时，允许 2–12 小时 | 300 秒，与 `REPLAN_SEC` 相同；另加下面的触发器 | 15 分钟，或触发器提前作废，取先到者 | 窗口内每台瓶颈设备的顺序、组批、Q-time 链是否还可行 |
| 实时派工 | `dispatch` | 当前这一次决策 | 每个事件（设备空闲、lot 到达、截止、down、PM） | 决策本身；只在滚动计划未过期且状态哈希一致时跟随队首 | 这台设备现在做哪个 lot |

用户要求的 2–4 小时是滚动层的承诺区。调研里瓶颈精确求解常用 6–12 小时，所以窗口上限放到 12 小时，默认仍是 4 小时。精确求解用这个窗口，不把 14 天计划做成一个 CP-SAT。

### 自上而下的目标

慢层交给快层的对象是 `TargetBundle`：

- `horizon`、`issued_at`、`valid_until`、`state_hash`
- `release_caps`：产品或链 id → 本窗口最多新放行的 lot 数
- `step_latest`：(lot, step) → 最晚开工，来自倒排和约束图
- `weights`：这一层的 `WeightProfile`（见 Multi-objective）
- `queue`：滚动层才有，每台设备一条有序队列，带冻结区标记。冻结区内的顺序沿用 `freeze.py` 的承诺，可选引擎不得改写已经冻结的开工

`state_hash` 覆盖：在制位置、设备 up/down/PM、未关闭的 Q-time 窗口、当前 recipe。不含密钥，不含随机数。

### 自下而上的反馈

快层交给慢层的对象是 `Feedback`：

- 本窗口偏离次数（派工没跟队首的次数）
- Q-time 风险 lot（约束图松弛 ≤ `slack_trigger_sec`，默认 600 秒）
- 各机群利用率
- 计划抖动 `nervousness`：相邻两版队列里，位置发生变化的 lot 占比
- 交期缺口：计划层承诺的完工减去滚动层认为来得及的完工

使用方式：

- 派工的偏离和 Q-time 风险触发滚动层重排，不直接改日计划。
- 滚动层的抖动和错过的窗口交给投片控制。抖动本身不触发重排。抖动高于 0.4 时，新计划只有在加权目标改善超过 `min_improve` 时才替换旧计划，避免来回抖。
- 投片控制的产出缺口交给计划层，作为下一次日重算的输入，不在班中改交期。

### 重排触发器

滚动层在 300 秒节拍之外，遇到下面任一情况立即重排，并把旧 `TargetBundle` 标成过期：

| 触发器 | 条件 | 默认阈值 |
|---|---|---|
| `expiry` | `now >= valid_until` | 有效期 15 分钟 |
| `tool_down` | 瓶颈机群有设备进入 down 或 PM | 任一设备 |
| `qtime_slack` | 任一硬窗口松弛低于阈值，或已经为负 | 600 秒 |
| `deviation_burst` | 自上次计划以来的偏离次数 | 8 |
| `wip_cap` | 某条链的在制超过入口上限 | 上限来自投片控制 |
| `manual` | 调用方显式要求 | — |

计划过期或缺失时，派工不读队列，改用启发式因子在当前候选里打分。启发式也不可用时（引擎抛错），退回现有 `select_lots` 的默认排序。默认路径不进入这张表。

### 计划有效期

派工信任滚动队列，必须同时满足：`now < valid_until`，且当前 `state_hash` 与计划发布时相同。哈希变了视为过期。过期后的队列可以留着给解释层看，但不能再当队首。

## Multi-objective

八个方面都进入评分，不收成一个看不见的优先级：

| 代号 | 含义 | 方向 |
|---|---|---|
| `throughput` | 窗口内完工的步数或整条路线 | 越大越好 |
| `cycle_time` | 等待加加工 | 越小越好 |
| `on_time` | 相对步交期或 lot 交期的拖期 | 越小越好 |
| `qtime_risk` | 窗口链的负松弛和报废风险 | 越小越好 |
| `wip_balance` | 下游机群相对目标在制的偏离 | 越小越好 |
| `bottleneck_util` | 瓶颈设备空闲 | 越小越好（利用率越高越好） |
| `setup` | 换 recipe / 换光罩次数 | 越小越好 |
| `batch_fill` | 开批时离批量上限的缺口 | 越小越好 |

三个合在一起的办法，由 `WeightProfile.method` 选择，不能在同一次决策里混用：

- **加权（`weighted`）**：每个方面先归一到同一量纲的惩罚或奖励，再乘权重求和。派工和短窗口用这个，因为要在毫秒级给出一个顺序。
- **字典序（`lexicographic`）**：按 `lex_order` 逐项比较。安全项在前：硬 Q-time 可行、然后主指标、然后其余。正式对照实验只用这一种当「主指标」，Q-time 违规是护栏，不折进总分。这和 `smt/prereg.py` 的规定一致：一个主指标，Q-time 是护栏。
- **帕累托（`pareto`）**：ALNS 保留非支配解集，给计划员做 what-if。派工不从帕累托前沿上挑，它只用该层权重下的膝点（加权分数最好的那一个），所以线上仍然只有一个决定。

### 各层权重怎么定

权重写在版本化的 `WeightProfile` 里：`profile_id`、`horizon`、`method`、有序的 `(因子, 权重)`、`lex_order`、`version`。内容用与 `explain.schema.canonical_json` 相同的规范 JSON 做 SHA-256，得到 `profile_hash`。改一个数就是新版本，不覆盖旧哈希。

默认四套配置随包发布，设计上只有 `RESILIMES_OPT_ENGINE` 打开时才被读到（2026-12-15 实态：四层 profile 尚无生产消费者，开关亦未接线）：

| 层 | 方法 | 侧重 |
|---|---|---|
| `planning` | 字典序 | 先交期可行，再瓶颈日产能，再吞吐 |
| `release` | 字典序 | 先 Q-time 链入口不超限，再交期缺口，再在制平衡 |
| `rolling` | 加权，帕累托档案并行保留 | 瓶颈空闲、Q-time 风险、换型、组批 |
| `dispatch` | 加权 | Q-time 紧迫（QTCR）、交期松弛、换型亲和、组批、下游饥饿 |

ATC 的系数 k、组批最长等待、前瞻深度，都写在同一份 profile 里，不写死在因子函数中。离线强化学习可以提出一份新 profile，但必须带着新哈希落地；它不能在运行中改当前这份的权重。

归一约定（实现必须遵守，测试按这个锁）：

- 分数越大越该被选中。
- 惩罚类方面（拖期、换型、风险）在加权和里以负号进入。
- 候选之间用同一时刻的同一上下文，禁止用「上一轮的分数」做跨时刻比较。

## Exact optimization

精确模型不覆盖全厂。全厂的可行排程由启发式先铺好，精确求解只重做少数子问题，再把结果写回同一份滚动计划。这是分解，不是第二个调度器。

### 用在哪里

只在滚动层、并且模式是 `exact` 时求解。子问题三类，可以叠在同一次求解里，只要它们落在同一个机群和时间窗：

1. **瓶颈机群**：平行同型设备。谁上哪台、何时开工。瓶颈由启发式给出的负荷排序决定：排队工时 / 在线设备数。默认只解负荷最高的 1 个机群（`bottleneck_k`，可配）。
2. **组批**：同一 recipe 的炉管批次。批量在最小和最大之间，加工时间取这批的工艺时间。候选批次由启发式枚举，求解器在「单片」和「加入某一候选批」里为每个 lot 选一个，避免在模型里现组批次。
3. **时间窗内的 Q-time 链**：约束图导出的差分约束。已经打开的窗口是绝对最晚开工；还没打开的窗口是 `start[target] - start[origin] <= proc[origin] + limit`。

光刻的光罩套数、设备资格沿用仿真里已经有的约束，以「这台设备此刻能不能跑这个 recipe」的布尔传入，不在求解器里重写资格规则。

### 分解顺序

1. 启发式为所有机群构造滚动窗口内的初始排程（暖启动）。
2. 按负荷从高到低取出前 `bottleneck_k` 个机群。
3. 对每个机群建 CP-SAT。边界条件是约束图给出的最早 / 最晚开工，上下游机群的开工在这一步保持启发式的结果。
4. 解完一个机群，用新开工时间重跑该 lot 的约束传播，再解下一个机群。
5. 没被选中的机群保持启发式排程。

这样每个 lot、每个机群都属于同一份全厂计划：要么是启发式放置的，要么是瓶颈重优化过的。不存在「只优化了当前这一步、其余步骤没有时间」。

### 模型和求解

实现用 OR-Tools CP-SAT（`ortools.sat.python.cp_model`）。同一套约束可以写成 MILP，但 v1 不另接一个 MILP 求解器。`pyproject.toml` 里已有可选依赖 `solver = ["ortools>=9.11"]`，开发依赖也装了它。运行时用 `importlib` 探测；没装就跳过，不在模块导入时失败。

模型要点：

- 每个待排作业一个开工整数变量（秒，四舍五入到秒，避免浮点进求解器）。
- 同型平行设备用 cumulative：每个作业需求 1，容量等于在线设备数。设备中途 down/PM 的时段扣掉，做法是把不可用区间设成已占用的强制区间。
- 顺序相关换型：recipe 变化时开工不早于前一作业结束加换型。候选顺序来自启发式，模型允许在邻域内改。
- Q-time：硬窗口是硬约束；软窗口是超额变量，进入目标。
- 入口上限：链起点的 0/1 变量之和 + 已经在链内的 lot 数 ≤ cap。
- 目标与该层 `WeightProfile` 的加权形式相同，系数写进 provenance，不另设一套隐藏权重。

暖启动：启发式的开工时间作为 CP-SAT 的 hint。求解过程中一直持有这份可行解。

时限：

| 调用场景 | 默认时限 |
|---|---|
| 滚动层重排 | 2.0 秒 |
| 若有人从派工节拍里调用（不推荐） | 0.2 秒 |

任意时刻可停。时限到了就返回当前最好的可行解。没有任何可行解、模型不可行、求解器缺失、或求解器抛错：返回启发式排程，provenance 的 `source` 为 `fallback`，`fallback_reason` 取 `time_limit`、`infeasible`、`unavailable` 或 `solver_error`。派工不因求解失败而停。

确定性：

- 作业按 `(family, ready_sec, lot)` 排序后建模。
- `num_search_workers = 1`，`random_seed` 来自 `EngineConfig.seed`。
- hint 来自同一份启发式结果。
- provenance 记录 ortools 版本。跨版本不承诺搜索路径逐位相同；测试锁定的是可行性、约束是否被遵守、以及在小例子上目标不差于已知最优。不把「换一个 ortools 小版本仍逐位相同」写成合同。

样例车间的 `domain/cpsat.py` 不调用本模型，本模型也不调用它。

## Heuristic engine

启发式负责全厂：滚动窗口里每个机群都先由它放置，派工在计划过期时也由它打分。它由可插拔因子、一层前瞻、组批规则、构造式放置和局部改进组成。

### 打分框架

`ScoreContext` 在一次决策或一次放置时冻结：当前时刻、设备、设备上的 recipe、候选列表、约束图的传播结果、这一层的 `WeightProfile`。

每个因子是一个插件，签名固定：

```text
score(ctx, candidate) -> FactorScore(name, raw, weight, contribution, note)
```

`contribution = weight * raw`（加权模式）。字典序模式不用 contribution 排序，按 `lex_order` 取各因子的 `raw` 组成元组，从左到右比较，大的优先。因子返回值越大越优先。

内置因子（名字稳定，解释层按名字取）：

| 因子 | raw 的定义 |
|---|---|
| `priority` | `2 - tier`。tier 与现有仿真一致：0 = VIP，1 = hot，2 = normal，所以 VIP 的 raw 最大 |
| `due_slack` | `-slack / scale`。slack = 交期 − 现在 − 剩余加工。scale 取 profile 里的 `slack_scale_sec`，默认 3600 |
| `cr` | `-CR`，`CR = (due - now) / max(remaining, ε)`。剩余时间用路线上的 `remain`，与 `simulate._Sim.cr` 同一口径 |
| `atc` | `(1 / max(proc, ε)) * exp(-max(slack, 0) / (k * p_bar))`。k 来自 profile，默认 2.0。`p_bar` 是本上下文候选加工时间的平均值。这是 ATC 的标准形式，系数不另调 |
| `qtime_urgency` | 约束图上绑定窗口的 `-QTCR`。`QTCR = slack / max(need, ε)`。slack ≤ 0 时 raw 取一个固定的大数 `QTIME_LATE_SCORE`（1e6），并在 note 里写窗口 id。没有窗口的 lot raw = 0 |
| `downstream_starvation` | 下游机群在制低于目标时为正。`max(0, target_wip - downstream_wip) / max(target_wip, ε)`。目标在制来自投片控制；没有目标时该因子 raw = 0 |
| `setup_affinity` | 与设备当前 recipe 相同为 1，否则为 0。换型秒数写在 note 里，不重复进 raw |
| `batch_fill` | 若该 lot 能并入当前 recipe 的在排队批次：`queued / max(batch_max, 1)`，否则 0 |

一次打分返回全部分项，不只返回总分。总分是分项之和（加权）或元组（字典序）。并列时用 `(ready_sec, lot)` 打破，保证稳定。

插件注册表按名字索引。调用方可以替换或追加因子；未知名子在构造 profile 时失败，不在运行中静默忽略。

### 前瞻

默认关闭（`lookahead_depth = 0`）。打开时深度只允许 1，候选最多看 profile 里的 `lookahead_width`（默认 8），按当前分数取前几名。

对每个入选候选，假设它现在开工：扣掉设备时间、更新该 lot 的下一步最早开工、按组批规则更新同 recipe 的填充度，然后重算这 8 个候选的分数。采用「假设之后分数仍最高」的那个。前瞻不调用仿真器事件循环，只在 `ScoreContext` 的副本上推进一步。同一输入、同一 profile，结果确定。

### 组批

两族规则，都在启发式里，默认路径的 `simulate.py` 组批逻辑不动。

- **MBS（最小批量）**：同 recipe 的排队量达到 `batch_min` 才允许开批；未达到时可以等到 `batch_max_wait_sec`（profile，默认与现有 `BATCH_MAX_WAIT_SEC` 对齐，但只在可选引擎里读）。到点仍不足最小批量，若设备没有别的可运行 lot，允许不满批开，note 写 `min_not_met`。
- **NACH（下一到达）**：若调用方提供了同 recipe 下一批的预计到达时刻，比较「现在开批」和「再等这一批」的加权分数（拖期、Q-time 松弛、设备空闲）。等待更好就等到那一刻或 `batch_max_wait_sec`，先到为准。没有预计到达时刻时退化为 MBS。
- 热片（tier ≤ 1）可以缩短等待，缩短量是 profile 的 `hot_batch_wait_sec`。这不修改仿真器里的 `HOT_BATCH_WAIT_SEC`。

精确模式不自己发明批次，它从上述规则枚举出的候选批里选择。

### 构造与改进

**构造**：时间从窗口起点向前。每个机群反复取当前可行、分数最高的 lot 或批次，放在最早可开工时刻，然后更新该 lot 的后续最早开工和机群剩余能力。扫描顺序固定为 `(family, ready_sec, lot)`。

**局部搜索**：在构造结果上做相邻交换、插入、以及「移入 / 移出一批」。按固定顺序枚举邻域，采用第一次改进。目标与当前 profile 的方法一致（加权或字典序）。邻域耗尽或达到 `local_search_moves`（默认 64）即停。

**ALNS**：在局部搜索之后，仅当 profile 的 `alns_iters` > 0。

- 破坏：`destroy_worst_qtime` 去掉 Q-time 松弛最差的 q 个 lot；`destroy_random` 按种子随机去掉一定比例。两个算子交替，q 和比例来自 profile。
- 修复：按当前分数贪心插回最早可行位置。
- 接受：变好必接受；变差以 `exp(-delta / T)` 的概率接受。温度从 `alns_t0` 按 `alns_cool` 下降。随机数只用 `random.Random(seed)`。
- 档案：每轮把目标向量（八个方面）放进帕累托集合，去掉被支配的点。
- 停止：迭代次数或 `alns_time_sec`，先到为准。任意时刻返回加权意义下最好的可行解。

构造和局部搜索不用随机数。ALNS 的随机性完全由 `EngineConfig.seed` 决定。

### 权重版本

`WeightProfile` 是不可变数据。运行中的引擎持有一份，哈希写入每次决策的 provenance。离线训练产出新 profile 时写新的 `profile_id`（例如 `dispatch-rl-3`），不改 `dispatch-default` 的内容。配置可以用 JSON 加载；未知字段拒绝，避免静默丢掉权重。

## Q-time

现有数据集的 CQT 是「某一步的 `cqt_limit > 0`，目标步是 `cqt_target`」。仿真里把它当成一个已经打开或即将打开的单窗（`hard_qtime.py`）。可选引擎在此之外把一个 lot 的全部窗口建成约束图，显式支持嵌套、相接成链、以及互相重叠。数据集里没有声明的复杂窗口不会被凭空加到默认路径上；调用方用 `QWindow` 列表传入。从路线数据自动导入时，每个 `cqt_limit > 0` 变成 kind = `single` 的边。若一个窗口的目标步等于另一个窗口的起点步，导入器另外标一条 kind = `chained` 的链，供可选引擎使用，不改变 `HardQtime` 的 `_CHAIN_LINKS = 1`。

### 窗口种类

| kind | 含义 |
|---|---|
| `single` | 数据集那种单窗，或调用方给出的独立窗 |
| `nested` | 长窗里面套短窗。子窗的工序集合是父窗跨度的子集。`parent_id` 指向父窗 |
| `chained` | 首尾相接。A 的目标步 = B 的起点步，B 的目标步 = C 的起点步。共享 `chain_id`，`chain_index` 从 0 递增 |
| `overlapping` | 两窗有公共工序，但谁的跨度都不包含谁 |

一个窗的字段：`window_id`、`lot`、`origin`、`target`、`limit_sec`、`kind`、`parent_id`、`chain_id`、`chain_index`、`hard`。`hard = True` 时精确模型里是硬约束，派工掩码会挡住必然违规的动作；`hard = False` 时只进风险分和软罚。

时间锚，全图统一：

- 窗口在起点工序**完工**时打开：`open = start[origin] + proc[origin]`。
- 目标工序必须在 `open + limit_sec` 之前**开工**：`start[target] <= start[origin] + proc[origin] + limit_sec`。
- 工序之间：`start[i+1] >= start[i] + proc[i] + transport(i, i+1)`。

### 约束图与传播

节点是 `(lot, step)`。边有两类：工序先后（下界），窗口（上界差分）。

对还没开工的步骤，最早开工只由放行时刻和先后关系决定，窗口不把最早开工往后推（越晚开，窗口越紧）：

```text
ES[0] = ready
ES[i] = ES[i-1] + proc[i-1] + transport(i-1, i)
```

最晚开工先按交期从后往前推，再被**已经打开**的窗口收紧。已经打开的窗口有已知的 `opened_at`，于是 `LS[target] = min(LS[target], opened_at + limit)`，再沿先后关系往前传。还没打开的窗口不写成绝对时刻，只保留差分，松弛为：

```text
slack = (proc[origin] + limit) - (ES[target] - ES[origin])
```

交期松弛单独算：`due_slack = LS_due[step] - ES[step]`。绑定约束是松弛最小的那一条，可能是某个窗口，也可能是交期。

### 延误怎么沿链传

`apply_delay(step_k, delay)` 把 `ES[k]` 增加 `delay`，然后只重算 k 之后的最早开工。k 之前不动。每个窗口按自己的锚重算松弛：

- 延误落在窗口**内部**（起点已经固定或起点步在 k 之前，目标步在 k 或 k 之后）：目标的最早开工变晚，松弛减少，减少量是目标最早开工的增加量减去起点最早开工的增加量。
- 延误落在窗口的**起点步**：起点和目标一起后移，这个窗口自己的松弛不变；但它外面的父窗、交期、以及起点更早的重叠窗会变紧。
- 嵌套：父窗和子窗分别重算，绑定的是松弛更小的那个。
- 相接成链：松弛被吃掉的是「目标步正好被推迟、而起点步没有被同等推迟」的那一节。上一节变紧，下一节往往不变。
- 重叠：各算各的，互不吸收。

合同例子（实现测试按这些数字锁定）。Lot 的四步加工都是 10 秒，搬送 0，ready = 0，交期要求第 3 步完工不晚于 80，所以按交期 `LS[3] = 70`。

| 窗口 | kind | 跨度 | limit | 初始 slack |
|---|---|---|---|---|
| P | nested 父窗 | 0 → 3 | 50 | (10+50) − (30−0) = 30 |
| C | nested 子窗，parent = P | 1 → 2 | 15 | (10+15) − (20−10) = 15 |
| A | chained，chain `C1` index 0 | 0 → 1 | 20 | (10+20) − 10 = 20 |
| B | chained，chain `C1` index 1 | 1 → 2 | 18 | (10+18) − 10 = 18 |
| OA | overlapping | 0 → 2 | 40 | (10+40) − 20 = 30 |
| OB | overlapping | 1 → 3 | 35 | (10+35) − 20 = 25 |

初始绑定窗口是 C，slack 15。

把第 1 步的开工推迟 12 秒：`ES = [0, 22, 32, 42]`。

| 窗口 | 新 slack | 原因 |
|---|---|---|
| P | 18 | 起点在推迟点之前，终点在其后，少 12 |
| C | 15 | 起点就是被推迟的第 1 步，两端同移 |
| A | 8 | 目标步被推迟，起点没有 |
| B | 18 | 起点被推迟，目标同移 |
| OA | 18 | 少 12 |
| OB | 25 | 两端同移 |

再把第 2 步额外推迟 5 秒（不是先后关系带来的，是这一步自己晚了）：`ES[2] += 5`，`ES[3] += 5`。C 的 slack 变为 10，B 变为 13，P 变为 13，OA 变为 13，OB 变为 20，A 仍为 8。绑定窗口变成 A。

解释报告必须写出绑定窗口的 id、kind、origin、target、limit、slack，以及绑的是窗口还是交期。

### 入口限流

每条 `chain_id` 有一个在制上限，来自投片控制的 `release_caps`。没有配置时不限。

- 「在链内」：lot 的当前步落在该链各窗口跨度的并集里，且还没到达链的最后目标步。
- 新 lot 要在链的第一个起点开工时，若 `在链内的 lot 数 + 1 > cap`，这次开工不可行。
- 已经在链内的 lot 不再被入口挡住，否则它出不去，窗口一定破。这和 `hard_qtime`「已经在窗口里的 lot 不再被门挡住」是同一条理由，但是独立实现，不调用 `HardQtime.admit`。

可行性：任一步 `ES > LS`（绝对最晚），或任一硬窗口 slack < 0，或入口超限，则该开工不可行。派工掩码和精确模型都读这个结果。

### 派工风险分

`qtime_urgency` 用绑定窗口的 QTCR。`need` 是从当前步到目标步之前的加工加搬送，口径与 `simulate._Sim.qtime_need` 相同：当前步的加工、之后被抽到的计量步、以及搬送。可选引擎在没有仿真对象时，用调用方传入的 `proc` 与 `transport` 序列，不去读 `_Sim`。

### 精确模型里怎么写

见 Exact optimization：打开的窗是绝对上界，未打开的窗是差分约束，嵌套、链和重叠都只是多条约束，求解器不区分 kind。kind 留给解释层。入口上限是 0/1 之和。

## DRL

强化学习是离线的，三种角色由 `drl_role` 选择，一次训练只做一种。

| 角色 | 动作 | 什么时候用 |
|---|---|---|
| `dispatch` | 在掩码后的候选里选一个下标 | 研究用的派工策略。线上必须能退回启发式 |
| `release` | 本班对当前产品放行 0..cap 片 | 投片控制的策略。cap 来自计划层 |
| `weight_tune` | 把某一个因子权重加减一档 | 主路径，和 SK hynix 的做法一致：调规则权重，不把网络直接放上产线 |

环境是 gym 风格的，但不依赖 gymnasium 或 torch 的安装：

```text
reset(seed) -> observation
step(action) -> observation, reward, done, info
action_mask() -> 长度固定的布尔向量
```

### 状态、动作、奖励

派工角色的观测：

- 全局：窗口内时间进度、瓶颈利用率、打开的硬窗口数、全厂在制
- 候选填充到 K = 16：priority、归一松弛、CR、QTCR、换型、组批填充、下游在制、是否被掩码。不足补 0，掩码为假

动作是 `0 .. K-1`。掩码为假的动作不可选。掩码条件：设备资格不符、还没 ready、入口超限、或约束图判定「现在开工必然使某硬窗口 slack < 0」。

奖励是向量再按该层 profile 加权，训练日志里每个分项都要留下，不能只留一个标量：

- 吞吐：这一步若完工，+1
- 周期：减去本步等待小时
- 交期：减去新增拖期
- Q-time：减去被吃掉的硬窗口松弛；若仍然出现硬违规（掩码没挡住的漏洞），大惩罚并强制退回
- 换型：发生换型则 −1

投片角色的观测是厂级（在制、瓶颈负荷、打开的链数、交期缺口）。奖励在班末结算：交期和 Q-time 链违规，同样分项记录。

调权重角色的动作是离散的：选一个因子，权重 ± 一档（档距在 profile 的 `weight_step`，默认 0.1，权重夹在 0 和 `weight_cap` 之间）。一个回合是同一颗种子上的短仿真。奖励是相对**同一颗种子的默认规则**的分项差，不是绝对 KPI。这样不会把「这颗种子本来就容易」学成策略。

### 环境和仿真器

`LiveDispatchEnv` 包在现有仿真器外面。`make_sim` 增加可选参数 `opt_chooser`，默认 `None`。`select_lots` 开头仅当 `sim.opt_chooser is not None` 时调用它；返回值仍是原来的 `(lots, wake_at, reason)`。`None` 时不进入这个分支，后面的门控代码保持原样。

环境在独立线程里跑 `sim.run()`。仿真器每次要派工时调用 chooser，把观测送到 `step`，挡住等动作，再把选中的 lot 交回去。回合结束或仿真到 `horizon` 时 `done = True`。线程异常算环境错误，这一步退回启发式，不把异常向上变成仿真器崩溃。

单元测试用同一个接口的 `ScriptedEnv`（假的候选列表，不加载 SMT2020），避免 CI 为每次策略更新跑整厂。另有一个短行程的活仿真测试，只在数据存在时跑，行程不超过数分钟仿真时间。

### 安全

- 动作掩码在 `step` 里强制执行：非法动作不进入仿真，记 `fallback_reason = masked`，改由启发式选。
- 策略抛错、或最大概率低于 `min_confidence`（默认 0.0，即默认只拦非法动作；调用方可抬高）：同样退回，记 `policy_error` 或 `low_confidence`。
- 网络从不写入默认仿真。设计上只有 `RESILIMES_OPT_ENGINE=drl` 才会装上 chooser（2026-12-15 实态：开关未接线，设了不装、也不报错）。
- 训练是离线脚本。推理若启用，用 argmax，不再采样。

### 训练与评估

- 实现一个不依赖 torch 的小型 CPU PPO（clip、少数 epoch、固定种子）。CI 的冒烟测试用 `ScriptedEnv` 跑两步更新，只检查损失是有限数、掩码被遵守、权重哈希变了或没变都说得清。
- torch 若已安装，可以走同一接口的 `TorchPPO`。测试用 `pytest.importorskip("torch")`，没装就跳过。torch 不进 `requirements-dev.txt`，CI 保持现在的依赖。
- 训练脚本：`python -m resilimes.optimize.drl.train`，参数包括角色、种子、更新次数、行程。默认极小（CPU、个位数更新、短行程）。
- 评估不把结果写成预注册主张。`seed_registry.json` 里 `registered_held_out` 为空；9–13 是已曝光的历史留出块，1–5 是开发种子。工程对照使用账本里的已曝光块 9–13，并在报告里标明「prior exposure，不是新鲜留出，不能当成预注册胜负」。不调用 `record_use`，不消耗下一块新鲜种子。真要做预注册主张，必须先按 `docs/SCHED_PREREG.md` 把主张合入 main，再另开一轮实验。
- 对照臂：默认 `resilimes`（plan 模式，不挂引擎）、`heuristic`、`exact`（无 ortools 则记 unavailable，不编造数字）、`drl`（训练后的冻结策略）。指标分项列出：完工、准时、Q-time 违规、周期、换型。加权总分可以附在后面，但不能代替分项。
- 结果如实写。强化学习没超过默认规则，就写没超过，不调到超过再报。

## Explainability

每次可选引擎的决策带一份 `DecisionProvenance`：

| 字段 | 内容 |
|---|---|
| `source` | `rule`、`solver`、`rl`、`fallback` 四者之一 |
| `profile_id` / `profile_hash` | 当时的权重版本 |
| `factors` | `source = rule` 或启发式暖启动时，全部分项 `FactorScore` |
| `binding` | `source = solver` 时，绑住的约束：窗口 id、设备能力、入口上限。这是观测归因，不是记录原因 |
| `window_bound` | 绑定的 Q-time 窗口或交期：id、kind、origin、target、limit、slack、`bound_kind` = `window` 或 `due` |
| `policy_id` | RL 策略的 id；不是 RL 时为空 |
| `fallback_reason` | 空，或 `time_limit` / `infeasible` / `unavailable` / `solver_error` / `masked` / `low_confidence` / `policy_error` / `engine_error` |
| `tier` | 写入证据层的档 |

和现有证据三档的对应：

| 决策来源 | 档 | 理由 |
|---|---|---|
| 规则分项 | `recorded` | 分项就是这次选择的计算过程，原样存下来 |
| 求解器绑定约束 | `attributed` | 约束是模型里的，不是产线上记录到的原因。若要回答「为什么不是另一个 lot」，另做一次去掉该 lot 或去掉该约束的重解，结果仍标 `attributed`，并写明是反事实 |
| RL 选中的下标、掩码、输入特征 | `recorded` | 这些是当时的输入和输出 |
| RL「网络为什么偏这个动作」 | `unknown` | 权重不是业务原因。原因栏写 `policy_not_a_cause` |
| 任何 fallback | `recorded` | 退回这件事和原因码是发生过的 |

`explain_bridge.register_provenance` 调用 `FactRegistry.add_text(..., source="opt:<source>")`。source 标签遵守 factcheck 的限制：非空、不超过 200 字符、无控制字符。解释层不 import 优化包。`DecisionRecord` 的字段合同不改；provenance 是旁路对象。现有记录器没挂上时，旁路对象仍然返回给调用方，不要求仿真器先有 `decision_recorder`。

大语言模型若要叙述这次决策，只能引用已经注册的事实。优化器内部不调用 LLM。

## Interfaces, module layout, config, rollout

### 模块

新代码全部在 `resilimes/optimize/`，默认仿真不 import 它（`select_lots` 只在 `opt_chooser` 非空时调用已经传入的可调用对象，不在函数体里 import 优化包）。

```text
resilimes/optimize/__init__.py      # 公开 API：build_engine, score, propagate
resilimes/optimize/config.py        # EngineConfig, WeightProfile, OptMode
resilimes/optimize/horizons.py      # TargetBundle, Feedback, 有效期与触发器
resilimes/optimize/objectives.py    # 加权 / 字典序 / 帕累托
resilimes/optimize/qtime_graph.py   # 窗口、传播、延误、入口
resilimes/optimize/factors.py       # 八个内置因子
resilimes/optimize/scoring.py       # 插件框架与并列打破
resilimes/optimize/batching.py      # MBS 与 NACH
resilimes/optimize/improve.py       # 构造、局部搜索、ALNS
resilimes/optimize/heuristic.py     # 启发式入口
resilimes/optimize/exact.py         # 可选 CP-SAT，缺失则 fallback
resilimes/optimize/engine.py        # 模式切换与退回
resilimes/optimize/explain_bridge.py
resilimes/optimize/drl/env.py       # ScriptedEnv 与 LiveDispatchEnv
resilimes/optimize/drl/policy.py    # 掩码策略，numpy PPO，可选 torch
resilimes/optimize/drl/train.py
resilimes/optimize/drl/evaluate.py
```

`select_lots` 的改动只允许是：函数开头若 `getattr(sim, "opt_chooser", None)` 不是 `None`，则调用它；抛错则计一次 `engine_error` 并落入原有逻辑。`opt_chooser` 默认不存在。`make_sim` 可以增加默认 `None` 的关键字 `opt_chooser`，不改变现有调用。

### 配置

`EngineConfig` 不可变。字段包括：`mode`、`seed`、`horizon`（用哪一层的 profile）、`bottleneck_k`、`exact_time_limit_sec`、`drl_role`、`min_confidence`。`from_env()` 只读 `RESILIMES_OPT_ENGINE`。未设置 → `off`。不读其他环境变量。（2026-12-15 实态：`from_env()` 无生产调用，`drl_role`/`min_confidence` 无消费者。）

权重 JSON 示例（字段名即合同）：

```json
{
  "profile_id": "dispatch-default",
  "horizon": "dispatch",
  "method": "weighted",
  "version": 1,
  "weights": [
    ["qtime_urgency", 3.0],
    ["due_slack", 1.0],
    ["cr", 0.5],
    ["atc", 0.5],
    ["priority", 2.0],
    ["setup_affinity", 1.0],
    ["batch_fill", 0.8],
    ["downstream_starvation", 0.7]
  ],
  "lex_order": ["qtime_urgency", "on_time", "throughput"],
  "slack_scale_sec": 3600,
  "atc_k": 2.0,
  "lookahead_depth": 0,
  "lookahead_width": 8,
  "alns_iters": 0
}
```

`alns_iters = 0` 表示派工打分不做 ALNS。滚动层的默认 profile 才把 `alns_iters` 设成正数。

### 推出方式

| 模式 | 行为 |
|---|---|
| `off`（默认） | 不挂 chooser，不 import 求解器和 torch |
| `heuristic` | 派工用因子打分；若调用滚动入口，则构造 + 局部搜索，ALNS 看 profile |
| `exact` | 滚动层按分解做 CP-SAT；派工在计划有效时跟队首，否则启发式。求解器不可用时整段退回启发式 |
| `drl` | 装上掩码策略。任何失败退回启发式 |

四个模式都可以在仿真里对打。默认产品路径保持 `off`。不提供「灰度百分比」这种会在默认进程里随机打开的开关；要打开必须显式设模式。

评估报告写到 `docs/design/OPTIMIZATION_EVAL.md`，由评估脚本生成，数字以脚本输出为准。报告必须包含：种子来源（账本里的哪一块）、行程长度、各模式分项 KPI、求解器是否可用、RL 是否超过默认规则。不把开发种子上调出来的最好一次写成留出结果。

## 9. 和现有调度的关系

```text
planning.py  ──步交期、日产能──►  planning TargetBundle
                                      │
release caps（本引擎新增，默认不生效） │
                                      ▼
启发式铺全厂滚动窗口 ──瓶颈子问题──► CP-SAT（可选）
                                      │
                                      ▼
                         带有效期的队列 TargetBundle
                                      │
                    未过期且哈希一致     │ 过期或模式 off
                                      ▼
              opt_chooser 跟队首或打分    select_lots 原路径（G0–G7）
                                      │
                                      ▼
                         DecisionProvenance ──► FactRegistry
                         DecisionRecord 保持原合同
```

`strict_qtime` 与 `plan` 的差别仍由 `simulate.default_sched_mode` 决定。可选引擎不改这个开关，也不改 `default_hard_qtime`。在 `strict_qtime` 下若有人显式打开引擎，约束图仍然工作，但计划层的步交期可能缺失；缺失时交期因子用 lot 交期，不用步交期，并在 note 里写 `no_step_due`。

## 10. 评估纪律

- 种子 1、2 的默认 24 小时运行只用来证明「没打开引擎时数字不变」。不在这两颗种子上调权重。
- 开发与调参用账本的开发种子，并且报告里分开写。
- 工程对照的留出块用已曝光的 9–13，标明 prior exposure。
- 新鲜留出种子留给按 `SCHED_PREREG.md` 走完的主张。本引擎的第一份报告不是这种主张；其后的 GDPO 主张已占用种子 14–18 并判定 guardrail_failed（见 `OPTIMIZATION_EVAL.md`），下一块新鲜种子从账本的下一连续块起。
- Q-time 违规只当护栏。加权总分变好但硬违规变多，报告里写成护栏变差，不写成赢。
- 噪声：`prereg.py` 写明 48 小时、每种子大约 56 个到期 lot，五种子的准时率置信区间大约 ±5.9 个百分点。短行程、小样本的差异如果落在这个量级里，报告写成「看不出来」，不写成提升。
