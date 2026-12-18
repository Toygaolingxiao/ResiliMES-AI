# 03 · 基本设计补遗

状态：设计稿（2026-12-17）。与既有 `03_BASIC_DESIGN.md` BD-01..04 一致，续编
BD-05 起。定包结构、组件划分、依赖方向、接口签名、约束表与机制
划分、状态模型概要。字段级细节在 `04_DETAIL_DESIGN.md`。

## 1. 与 BD-01..04 的关系

- BD-01（新包 `resilimes/scheduling/`、适配层单向）沿用。补遗在
  包内新增 `state/`（状态推进）与 `constraints/table.py`（约束表），
  其余目录沿用既有 §3。
- BD-02（内存契约与 schema v2 同步）沿用。
- BD-03（Wave1/Wave2）沿用；补遗把 Wave1 的 ConstraintRegistry
  内部定为「约束表 + 12 机制判定」，HeuristicScheduler 内部定为
  「规则派工 + 状态推进内核」。
- BD-04（Rust 迁移边界）沿用；状态推进内核加入纯值对象纪律覆盖
  范围（见 BD-08）。
- **冲突一处，明说**：既有 §4.3 的 ConstraintRegistry 按 C 编号
  短路检查。补遗改为按机制 + 表行判定，检查顺序按 K 编号段（判定
  先后序）。理由见 02 补遗 §0。C 编号只进证据的 legacy 字段。

## 2. 新增裁定

| 编号 | 裁定 | 理由 |
|---|---|---|
| BD-05 | **约束表是数据不是代码**：行含 id/机制/来源层/硬软/开关/参数/作用范围/数据来源/legacy_ids/版本；机制判定在代码实现一次 | REQ-F-21/22；换 fab 换表 |
| BD-06 | **判定与推进分离**：判定纯函数不改状态；推进只接受已判定 allowed 的动作并原子落定。求解器在两者之间选动作 | REQ-C-12、SPEC-JDG-06；五方共用判定 |
| BD-07 | **validator 独立代码路径**：复算不复用派工的增量索引与缓存，从断面 + 输出重建状态逐事件判定；共用的是机制语义定义与约束表，不是运行期数据结构 | REQ-F-24；防同源错误互相掩盖 |
| BD-08 | **状态推进内核 Sans-I/O**：事件队列、转移函数为纯值对象进出，无回调、无全局可变状态；随机源显式注入 | BD-04 延伸；REQ-F-23 快照/重放 |
| BD-09 | **时间双口径隔离**：框架内 int64 毫秒；与现有仿真器对拍在适配层做秒↔毫秒转换，转换函数唯一 | REQ-F-01/20；防口径漂移 |
| BD-10 | **最小完整流程先行**：实装顺序为断面→判定（M01/M02/M03/M09 先行）→规则派工→推进→复算→对拍；CP-SAT/RL 在全链立住后接入 | 先能跑再扩；验收锚点优先 |

## 3. 包结构（增量）

```text
resilimes/scheduling/
├── types/            # 既有：不可变值对象
├── cache/            # 既有：主数据/基线缓存
├── cut/              # 既有：断面裁定
├── constraints/
│   ├── table.py      # 新增：约束表 schema、加载校验、版本 hash
│   ├── protocol.py   # 判定 API：CandidateAction / Verdict / Evidence
│   ├── registry.py   # 表行分发到机制判定，汇总三值
│   └── mechanisms/   # 新增：m01_eligibility.py ... m12_soft.py
├── state/            # 新增：状态推进内核
│   ├── model.py      # 状态字段定义（lot/tool/queue/qtime/计数器）
│   ├── events.py     # 事件类型与事件队列
│   ├── transition.py # 转移函数（落定/完成/停机/到达/截止/tick）
│   └── snapshot.py   # 快照/恢复/重放
├── solvers/          # 既有：protocol / heuristic / hybrid_cpsat / drl
├── validation/       # 既有 + 独立复算路径（BD-07）
├── control/          # 既有：滚动控制
├── io/               # 既有：JSON/Parquet/重放包
└── adapters/         # 既有：唯一导入 smt/ 的层
```

依赖方向沿用既有 DAG 分层，新增约束：`state/` 只依赖 `types/` 与
`constraints/protocol`；`constraints/mechanisms/` 只依赖 `types/`、
`cache/`、`state/model`（只读状态视图）；`validation/` 不依赖
`solvers/` 与 `state/transition`（BD-07，只依赖机制语义与表）；
`solvers/` 依赖 `constraints/` 与 `state/`。单向导入测试强制。

## 4. 接口签名（基本设计级）

```python
# constraints/protocol.py
@dataclass(frozen=True)
class CandidateAction:
    members: tuple[LoadLotMember, ...]  # 合批多成员，单 lot 长度 1
    tool_id: str
    unit_id: str | None
    logical_recipe_id: str
    starts_at_ms: int
    ends_at_ms: int


@dataclass(frozen=True)
class Evidence:
    row_id: str
    mechanism: str
    instance_id: str | None
    expected: str
    actual: str
    legacy_ids: tuple[str, ...]
    # 实体与时刻（汲取自旧册 §1 证据字段与 §2 候选动作/状态）：
    # entities 按机制取适用项，如 lot/步/机台/recipe/场所、合批成员、
    # 伙伴 lot、辅助资源个体、搬运路线；不适用项不填，不填占位值。
    entities: tuple[tuple[str, str], ...]  # (实体种类, 实体 id)
    action_start_ms: int  # 候选动作区间 [start, end)
    action_end_ms: int
    basis_at_ms: int | None  # 判定依据事件时刻：生效/清除、release、
    # 开窗/截止等；无单一依据时刻时为 None，不填 0 冒充


@dataclass(frozen=True)
class Verdict:
    value: Literal["allowed", "denied", "unknown"]
    evidence: tuple[Evidence, ...]  # 全部阻塞项，不只首个
    soft_penalties: tuple[SoftPenalty, ...]


class ConstraintEngine(Protocol):
    def check(self, action: CandidateAction, state: StateView) -> Verdict: ...
    def mask(
        self, actions: Sequence[CandidateAction], state: StateView
    ) -> MaskResult: ...  # denied/unknown 分维


# state/transition.py
class StateKernel(Protocol):
    def apply(self, state: State, action: CandidateAction) -> State: ...
    def advance(self, state: State, until_ms: int) -> tuple[State, tuple[Event, ...]]: ...
    def snapshot(self, state: State) -> bytes: ...
    def restore(self, blob: bytes) -> State: ...


# solvers/protocol.py（既有，签名不变）
class Scheduler(Protocol):
    def schedule(self, inp: ScheduleInput, *, seed: int = 0) -> ScheduleOutput: ...


# validation/
def validate(
    inp: ScheduleInput, table: ConstraintTable, out: ScheduleOutput
) -> ValidationReport: ...
```

注：既有第 3 册判定结果只带首个阻塞约束。补遗改为带全部阻塞证据
（SPEC-JDG-02），理由：复算报告与冲突定位需要全量；性能靠短路
模式开关（派工热路径可只取首个，语义不变）。

## 5. 约束表与机制划分

机制 M01–M12、表 schema、开关语义、站点客制标准实现、K 编号段，
全部引用约束重构稿 §2–§5、§8，本补遗确认并冻结为基本设计输入。
要点复述：

- 开关 `enabled=false` = 不参与判定，与 unknown 严格分开。
- 参数按机制 schema 校验，加载全量校验，悬空引用加载失败。
- 表版本 = 行内容 hash，运行记录钉住。
- 唯一机制变体：M04 角色互斥（段封锁），参数化实现。
- 缺口一期四行（纳期、min lag、量测抽检、campaign）随全链跑通后
  第一批启用；二期预留行 enabled=false 占位。

## 6. 状态模型概要

状态分五组（字段全清单在详细设计 DD-STA）：

1. **lot 组**：当前步、就绪时刻、等待标记、所在机台、绑定机台、
   rework 计数、完工时刻、纳期/价值（运行期副本）。
2. **tool 组**：运行中成员、当前 recipe、占用至、世代计数（防
   过期完成事件）、件开始/时长。
3. **queue 组**：按 family 的等待队列与深度、空闲机台表、阈值。
4. **Q-time 组**：开窗目标步、截止、来源步、继承标记、世代计数、
   待处理标记、结局计数。
5. **日历与计数器组**：停机/PM 窗口表（输入）、事件堆、时钟、
   KPI 累计器（与状态分离，见 DD-STA 分类）。

状态推进以事件堆为骨：完成、停机起止、到达、Q-time 截止、tick、
唤醒七类事件（与现有仿真器事件集一致，保证对拍可比）。

## 7. 数据流

```text
原始快照 ─adapters→ CutBuilder ─→ ScheduleInput ─┐
约束表 ──加载校验──→ ConstraintEngine           ├→ Scheduler
主数据 ──cache────→ MasterDataRegistry          │    │ 选动作
                                                │    ↓
                              StateKernel ←─apply/advance 循环
                                                │
                              ScheduleOutput ─→ Validator ─→ 报告/生效裁决
```

派工循环内：求解器提候选 → Engine.check → allowed 才 apply；
advance 推进到下一事件时刻。validator 不走此循环，独立复算。

## 8. 系统分层与 module 划分（BD-11 起，2026-12-18 裁定）

依据：REQ-F-27（候选清单归数据平台）、REQ-C-15（硬软分界）、
12 机制+约束表、旧册退役、多份实现留一删余、未来拆独立 module。
本节定全系统分层与 module 边界；§3 的 `resilimes/scheduling/`
包结构是 L2 的内部结构，不与本节冲突。

总原则：

1. **分层在上，分包在下。** 层是依赖规矩与契约，包/module 是
   层内的实现单元。
2. **层间只经断面契约交互**（typed schema 定义的不可变快照+事件），
   module 之间不直接 import 对方内部。
3. **主干纵向、消费并列。** L0→L1→L2→L3 是生产主干；解释与
   viewer 是并列消费者，挂主干侧面。
4. **时间尺度不是层。** planning/scheduling/dispatching 是 L3 内
   三个时间尺度，共享 L2 判定；但 planning、priority、solve 是
   三个独立 module，不因同层而合并。
5. **拆分预埋。** 每层边界即未来独立 module 边界；L0 是唯一共享包。
6. **两种优先度分开**（BD-13）。

### 8.1 新增裁定

| 编号 | 裁定 | 理由 |
|---|---|---|
| BD-11 | **分层定版**：主干 L0 契约→L1 data platform→L2 判定+状态→L3 计划与求解；解释（L4a）与 viewer（L4b）并列挂侧面，都是向下读的消费者，viewer 点选 lot 可选调解释，解释可独立 API；仿真器降为宿主（事件源），不是判定本体 | 依赖单向、层间只经断面；拆独立 module 的前提 |
| BD-12 | **plan→priority→solve 单向**：plan 只出产品/订单级需要量、投料/产能配额与纳期目标，不算 lot tier/score/band/rank；priority 是独立系统，读 plan 目标+当前 WIP，内部计算并叠加可审计的人工 override，产出 lot priority；solve 只消费 lot priority，不自算 | priority 有自己的输入、计算与输出契约；人工调整是其核心功能 |
| BD-13 | **两种优先度分开**：① lot priority——priority 周期算出、相对静态，是 scheduling 的输入，也供 dispatch 打分引用；② dispatch 实时分数——机台空出时 solve 对候选 lot 现算（critical ratio、setup 损失、batch 凑批、Q-time 风险），把①作为一项输入。①回答「这个 lot 本来多重要」，②回答「这一刻上哪个最划算」 | 混成一个 priority 会让静态重要性与现场状态互相污染 |
| BD-14 | **多份实现留一删余**：同语义多份实现保留定版的一份，其余删除；每删一份先对拍证明等价 | 旧世界三套输入/四份派工/两份状态/三份 validator 是漂移源 |

现代码偏离点（迁移第 4 步修）：PlanningBaseline 已落到 lot 单位
并在 planning 内算完 tier/score/band/rank，priority 包再读一遍做
override/policy，同一件事算两遍且 planning⇄priority 循环依赖。
BD-12 把 lot 级计算全部收进 priority，plan 退回产品级。

### 8.2 分层定义

| 层 | 职责 | 不做什么 | 依赖 | 对外契约 |
|---|---|---|---|---|
| L0 契约 | typed schema 41 数据集、ID/时间表示、事件类型、约束表 schema | 任何业务逻辑 | 无 | schema 版本号+hash |
| L1 data platform | 来源裁决（主数据/站点清单覆盖/资格/绑定）、产出干净断面、结果落存储、断面版本化 | 判定、派工 | L0 | 输入断面（每 lot 每 ope 候选机台清单、时间窗、Q 参数）/结果断面 |
| L2 判定+状态 | 约束表判定（12 机制、三值、证据）、StateKernel 状态推进、validator 独立复判 | 挑动作（那是求解）、整理来源 | L0、L1 断面 | check/mask→证据；事件→新状态 |
| L3 计划与求解 | plan（天/周，产品/订单级）、priority（lot 级优先度）、solve（scheduling 小时计划 + dispatching 分钟派工；规则/CP-SAT/RL） | 突破硬约束、改断面；plan 不算 lot tier/rank，priority 不挑机台，solve 不自算 lot priority | L0、L1 断面、L2 接口 | 产品级目标 → lot priority → 计划/派工决定+软罚构成 |
| L4a 解释 | 读判定证据答为什么；LLM 只翻译 evidence | 编理由、改计划 | L0、L2 证据、L3 决定记录 | 问答 API（每句指回证据 id） |
| L4b viewer/API | 甘特/layout/KPI 渲染、auth、对外 API | 算数、判定 | L0、L1 结果断面；可选调 L4a | HTTP API+页面 |
| 宿主 | 仿真器：事件源与状态宿主，经 L1 adapters 接入 | 生产判定本体 | L0、L1 | 事件流 |

```mermaid
flowchart TB
    subgraph side["并列消费者"]
        EX["L4a explain 解释"]
        VW["L4b viewer/API"]
    end
    L3["L3 plan → priority → solve"]
    L2["L2 judge + state + validate"]
    L1["L1 dataplat 数据平台"]
    L0["L0 contracts 契约"]
    HOST["simhost 仿真宿主"]
    L3 --> L2 --> L1 --> L0
    EX --> L2
    VW --> L1
    VW -.可选调用.-> EX
    HOST --> L1
```

### 8.3 module 清单（11 个）

| module | 层 | 职责 | 交互 | 拆分时带走/依赖 |
|---|---|---|---|---|
| contracts | L0 | schema+类型+事件 | 被所有人依赖 | 共享包，独立版本 |
| dataplat | L1 | 来源裁决、断面生产/存储 | 读原始源→吐断面 | 带 adapters；依赖 contracts |
| judge | L2 | 约束表+机制判定+证据 | 吃断面+候选动作→证据 | 依赖 contracts |
| state | L2 | StateKernel 推进/快照/重放 | 吃事件→新状态 | 依赖 contracts |
| validate | L2 | 独立复判结果 | 吃输入+结果断面→违规清单 | 依赖 contracts（可与 judge 分开部署保独立性） |
| plan | L3 | 产品/订单级需求、投料量、产能配额、纳期目标；不落 lot tier/score/band/rank | 读需求/产能断面→产品级目标契约 | 依赖 contracts |
| priority | L3 | 独立 priority system：plan 产品级需求翻译成 lot priority；结合 WIP/仕挂状态内部计算，叠加可审计人工 override | 读 plan 目标+WIP 断面+人工调整→lot priority 契约（周期更新） | 依赖 contracts；只认契约，不依赖 plan/solve 内部 |
| solve | L3 | scheduling+dispatching 求解器；dispatch 实时打分在此算，lot priority 是其中一项输入 | 读断面+lot priority+judge mask→计划/决定 | 依赖 contracts+judge 接口；不自算 lot priority |
| explain | L4a | 证据问答 | 读证据→答复 | 依赖 contracts |
| viewer | L4b | 渲染+API+auth | 读结果断面；调 explain | 依赖 contracts |
| simhost | 宿主 | 仿真事件源 | 吐事件/断面 | 依赖 contracts+dataplat adapters |

关键关系：

- **scheduling→dispatching**：scheduling 产出数小时计划（机台队列）；
  dispatching 事件触发执行，偏离计划必须经 judge 硬判定并记录原因，
  偏离率是健康指标。
- **explain↔viewer**：并列。viewer 点选 lot 调 explain 问答；
  explain 可独立 API 服务。两者都只向下读，互不依赖内部。
- **data platform 枢纽**：所有 module 只和断面交互。来源换了只动
  dataplat；候选清单整理永不回流 judge（REQ-F-27）。
- **人工 override 审计**：priority 接收的人工调整必须留谁改、何时
  改、改前改后。

数据流：原始源（主数据/站点清单/仕挂/日历）→ dataplat 来源裁决
→ 输入断面（hash 钉版）→ plan 产品级目标 → priority lot priority
（+人工 override）→ solve 挑动作；judge 判定 / state 推进与 solve
交互 → 计划/决定 → 结果断面落存储 → validate 独立复判（零违规
只管硬行，REQ-C-15）→ viewer 渲染 / explain 证据问答。事件回流：
机台空闲、lot 到达、故障、PM → state 推进 → 触发 dispatching
重新决策；新断面滚动生成。

### 8.4 现有 24 包归宿

| 包 | 归宿 | 理由 |
|---|---|---|
| schema | contracts | 41 数据集契约本体 |
| common | contracts（工具部分）/删（llm 部分并 explain） | 类型与工具 |
| data, mdm | dataplat | 来源与主数据整理正是 L1 |
| scheduling | judge+state | 约束表/机制/StateKernel 已在此 |
| kernel | 删（aps/dispatch/score 并 solve，erp 并 dataplat） | 微型世界，与新核心重复 |
| domain | 拆：checks→validate，cpsat→solve，gantt/kpis/loadmap→viewer 数据 | 混合包 |
| dispatch | solve（留强规则一份） | dispatching 模式 |
| planning | plan | 只保留产品/订单级目标；现 PlanningBaseline 里的 lot tier/score/band/rank 计算移出 |
| priority | priority | 独立接收 lot priority 计算与人工 override；双向依赖拆掉，改为单向契约 plan → priority → solve |
| optimize | solve（RL/CP-SAT/batching） | 求解器集合 |
| engines | 删/并 solve（实验性部分） | 与 optimize 重复 |
| explain | explain | 本体 |
| insight | 并 explain | 与 explain 同语义两份 |
| agents | 并 explain（brief/narrative/review）/删 orchestrator | LLM 编排归解释侧 |
| llm | 并 explain | LLM 客户端 |
| evidence | 并 explain/validate | 证据工具 |
| api | viewer | 页面+API 本体 |
| design | viewer（tokens）/validate（violations） | 拆分 |
| i18n | viewer | 文案 |
| timeline | viewer 数据 | 时间线模型 |
| txn | dataplat（store）/state（engine） | 存储与事务 |
| demo | 删（或 viewer 示例） | 演示 |
| smt | simhost 宿主 | 仿真事件源，降级 |

### 8.5 迁移顺序（九步，小步可验收）

1. 补 judge↔state 事实面（get_fact 全量），registry 接真实状态
   跑通——验收：四机制非 unknown。
2. dataplat 输入桥：仿真数据→输入断面（含候选清单）——验收：
   断面 schema 校验+hash。
3. 影子 validate 对账：现有派工结果独立复判——验收：违规清单
   与现网一致。
4. plan/priority 拆分：plan 输出退回产品/订单级，lot
   tier/score/band/rank 计算移入 priority，人工 override 审计字段
   定版，删 planning⇄priority 循环——验收：plan 契约无 lot 级
   字段；同一输入下 priority 输出 lot priority 可复算，override
   可追溯。
5. solve 接 judge mask 与 lot priority（强规则先行）——验收：
   48h 对拍 KPI 逐位一致；dispatch 实时打分单独记录构成。
6. state 切换为生产推进，仿真器降宿主——验收：事件重放等价。
7. 清场：删 kernel/engines/demo、合并 insight/agents/llm→explain
   ——每删一份先对拍（BD-14）。
8. viewer/auth 补齐（#149）——验收：未授权写拒绝。
9. 拆分预演：dataplat 独立进程跑通断面生产。
