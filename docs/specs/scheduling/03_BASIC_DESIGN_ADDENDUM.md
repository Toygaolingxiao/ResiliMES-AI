# 03 · 基本设计补遗

状态：设计稿（2026-12-19）。模块边界以 [`docs/ARCHITECTURE.md`](../../ARCHITECTURE.md) 为准。与既有 `03_BASIC_DESIGN.md` BD-01..04 一致，续编
BD-05 起。定包结构、组件划分、依赖方向、接口签名、约束表与机制
划分、状态模型概要。字段级细节在 `04_DETAIL_DESIGN.md`。

## 1. 与 BD-01..04 的关系

- BD-01 按模块分包：`contracts`、`dataplat`、`judge`、`state`、
  `validate`、`plan`、`priority`、`schedule`、`explain`、`console`。
  `smt` 降为 `simhost`。不再使用 `resilimes/scheduling/` 单包。
- BD-02（内存契约与 schema v2 同步）沿用。内存契约现行实现在
  `resilimes.contracts`。
- BD-03（Wave1/Wave2）沿用；Wave1 的 ConstraintRegistry
  内部定为「约束表 + 12 机制判定」，HeuristicScheduler 内部定为
  「规则构造 + 状态推进内核」。
- BD-04（Rust 迁移边界）沿用；状态推进内核加入纯值对象纪律覆盖
  范围（见 BD-08）。
- 基本设计 §4.3 已改为按机制 + 表行判定，检查顺序按 K 编号段。
  旧 C 编号只进证据的 `legacy_ids` 字段。

## 2. 新增裁定

| 编号 | 裁定 | 理由 |
|---|---|---|
| BD-05 | **约束表是数据不是代码**：行含 id/机制/来源层/硬软/开关/参数/作用范围/数据来源/legacy_ids/版本；机制判定在代码实现一次 | REQ-F-21/22；换 fab 换表 |
| BD-06 | **判定与推进分离**：判定纯函数不改状态；推进只接受已判定 allowed 的动作并原子落定。求解器在两者之间选动作 | REQ-C-12、SPEC-JDG-06；四方共用判定 |
| BD-07 | **validator 独立代码路径**：复算不复用规则构造的增量索引与缓存，从断面 + 输出重建状态逐事件判定；共用的是机制语义定义与约束表，不是运行期数据结构 | REQ-F-24；防同源错误互相掩盖 |
| BD-08 | **状态推进内核 Sans-I/O**：事件队列、转移函数为纯值对象进出，无回调、无全局可变状态；随机源显式注入 | BD-04 延伸；REQ-F-23 快照/重放 |
| BD-09 | **时间双口径隔离**：框架内 int64 毫秒；与现有仿真器对拍在适配层做秒↔毫秒转换，转换函数唯一，落在 `contracts.timebase` | REQ-F-01/20；防口径漂移 |
| BD-10 | **最小完整流程先行**：实装顺序为断面→判定（M01/M02/M03/M09 先行）→规则排程→推进→复算→对拍；CP-SAT/RL 在全链立住后接入 | 先能跑再扩；验收锚点优先 |

## 3. 包结构（增量）

```text
resilimes/
├── contracts/        # ScheduleInput / ScheduleOutput、hash、时间换算
├── dataplat/
│   ├── cut/          # CutBuilder，只出 ScheduleInput
│   └── adapters/     # 唯一允许读 smt.fab 的层
├── judge/
│   ├── table.py      # 约束表
│   ├── protocol.py   # CandidateAction / Verdict / Evidence
│   ├── registry.py
│   └── mechanisms/
├── state/            # 水合、推进、快照
├── validate/         # 独立复算
├── plan/             # 产品 / 订单级
├── priority/         # lot 优先度
├── schedule/         # schedule() 唯一排程入口
├── explain/
├── console/
└── simhost/          # 现 smt，评价宿主
```

依赖约束：`contracts` 只依赖标准库；`dataplat.cut` 不水合 state、
不装约束表；`judge` 只依赖 `contracts`；`state` 依赖 `contracts`
与 `judge`；`validate` 不依赖 `schedule`；`schedule` 是唯一写
`ScheduleOutput` 的模块。单向导入测试强制。

## 4. 接口签名（基本设计级）

```python
# judge/protocol.py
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
    # 实体与时刻：entities 按机制取适用项，如 lot/步/机台/recipe/场所、
    # 合批成员、伙伴 lot、辅助资源个体、搬运路线；不适用项不填。
    entities: tuple[tuple[str, str], ...]  # (实体种类, 实体 id)
    action_start_ms: int  # 候选动作区间 [start, end)
    action_end_ms: int
    basis_at_ms: int | None  # 判定依据事件时刻；无单一依据时刻时为 None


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


# schedule/engine.py
def schedule(
    inp: ScheduleInput, *, seed: int = 0, table: ConstraintTable | None = None
) -> ScheduleOutput: ...


# validate/output.py
def validate_output(
    inp: ScheduleInput, table: ConstraintTable, out: ScheduleOutput
) -> ValidationReport: ...
```

判定结果带全部阻塞证据（SPEC-JDG-02）。复算报告与冲突定位需要全量；
性能靠短路模式开关（规则构造热路径可只取首个，语义不变）。

现行代码：`Evidence` 已含 `row_id` / `mechanism` / `verdict` /
`instance_id` / `expected` / `actual` / `legacy_ids`。`entities` 与
`basis_at_ms` 按 SPEC-JDG-10 补齐。

## 5. 约束表与机制划分

机制 M01–M12、表 schema、开关语义、站点客制标准实现、K 编号段，
全部引用 [`CONSTRAINT_MECHANISMS.md`](../../design/CONSTRAINT_MECHANISMS.md) §2–§5、§8，
本补遗确认并冻结为基本设计输入。要点：

- 开关 `enabled=false` = 不参与判定，与 unknown 严格分开。
- 参数按机制 schema 校验，加载全量校验，悬空引用加载失败。
- 表版本 = 行内容 hash，运行记录钉住。
- 唯一机制变体：M04 角色互斥（段封锁），参数化实现。
- 缺口一期四行（纳期、min lag、量测抽检、campaign）随全链跑通后
  第一批启用；二期预留行 enabled=false 占位。
- 现行默认表启用 M02 / M03 / M09 / M12。M01 资格判定在候选清单
  已由 `dataplat` 写入后，以查表行进入默认表。

## 6. 状态模型概要

状态分五组（字段全清单在详细设计 DD-STA）：

1. **lot 组**：当前步、就绪时刻、等待标记、所在机台、绑定机台、
   rework 计数、完工时刻、纳期/价值（运行期副本）。
2. **tool 组**：运行中成员、当前 recipe、占用至、世代计数（防
   过期完成事件）、件开始/时长。
3. **queue 组**：按 family 的等待队列与深度、空闲机台表。
4. **Q-time 组**：开窗目标步、截止、来源步、继承标记、世代计数、
   待处理标记。
5. **日历与事实组**：停机/PM 窗口表（输入）、事件堆、时钟、
   `FactEntry` 只读事实面（judge 查表用）。KPI 累计器与状态分离。

现行 `SchedulingState` 已含 `clock_ms`、`seq`、`lots`、`tools`、
`families`、`heap`、`facts`。水合由 `state.hydrate.hydrate_from_cut`
完成。

状态推进以事件堆为骨：完成、停机起止、到达、Q-time 截止、tick、
唤醒。事件集与现行仿真器对照臂一致，保证对拍可比。

## 7. 数据流

```text
原始快照 ─adapters→ CutBuilder ─→ ScheduleInput ─┐
约束表 ──加载校验──→ ConstraintEngine           ├→ schedule()
主数据 ──cache────→ MasterDataRegistry          │    │ 选动作
                                                │    ↓
                              StateKernel ←─apply/advance 循环
                                                │
                              ScheduleOutput ─→ Validator ─→ 报告/生效裁决
```

规则构造循环内：求解器提候选 → Engine.check → allowed 才 apply；
advance 推进到下一事件时刻。validator 不走此循环，独立复算。

## 8. 系统分层与 module 划分（BD-11 起，2026-12-19 改订）

依据：REQ-F-27（候选清单归数据平台）、REQ-C-15（硬软分界）、
12 机制+约束表、产品是排程系统。本节与 [`docs/ARCHITECTURE.md`](../../ARCHITECTURE.md)
一致。不设独立 dispatch / RTD 模块。

总原则：

1. **分层在上，分包在下。** 层是依赖规矩与契约，包/module 是
   层内的实现单元。
2. **层间只经断面契约交互**（typed schema 定义的不可变快照+事件），
   module 之间不直接 import 对方内部。
3. **主干纵向、消费并列。** L0→L1→L2→L3 是生产主干；解释与
   console 是并列消费者，挂主干侧面。
4. **时间尺度不是层。** plan / priority / schedule 是三个独立
   module。规则构造内部按时间选动作，属于 schedule。
5. **拆分预埋。** 每层边界即未来独立 module 边界；L0 是唯一共享包。
6. **lot 优先度与构造时打分分开**（BD-13）。

### 8.1 新增裁定

| 编号 | 裁定 | 理由 |
|---|---|---|
| BD-11 | **分层定版**：主干 L0 契约→L1 dataplat→L2 判定+状态+复算→L3 plan / priority / schedule；解释与 console 并列挂侧面；仿真器降为 simhost | 依赖单向、层间只经断面 |
| BD-12 | **plan→priority→schedule 单向**：plan 只出产品/订单级目标；priority 产出 lot priority 并叠加可审计 override；schedule 只消费 lot priority | 人工调整是 priority 的核心功能 |
| BD-13 | **两种分数分开**：① lot priority 由 priority 周期算出；② 规则构造在候选动作上现算的实时分数。①回答 lot 本来多重要，②回答这一刻上哪个更合适 | 静态重要性与当时工厂状态分开 |
| BD-14 | **多份实现留一删余**：同语义多份实现保留定版的一份，其余删除；每删一份先对拍证明等价 | 多套排程器是漂移源 |

### 8.2 分层定义

| 层 | 职责 | 不做什么 | 依赖 | 对外契约 |
|---|---|---|---|---|
| L0 契约 | schema、ID/时间、ScheduleInput / ScheduleOutput、约束表 schema | 任何业务逻辑 | 无 | schema 版本号+hash |
| L1 dataplat | 来源裁决、产出断面、结果落存储 | 判定、排程 | L0 | ScheduleInput / 结果计划 |
| L2 判定+状态+复算 | judge、state、validate | 挑动作、整理来源 | L0、L1 断面 | check/mask→证据；事件→新状态；违规清单 |
| L3 计划与求解 | plan、priority、schedule | 突破硬约束、改断面 | L0、L1、L2 | 产品级目标 → lot priority → ScheduleOutput |
| L4a 解释 | 读证据答为什么 | 编理由、改计划 | L0、L2、L3 | 问答 API |
| L4b console | 甘特/KPI/API | 算数、判定 | L0、L1 结果；可选调 L4a | HTTP API+页面 |
| 宿主 | simhost：时钟、日历、KPI | 生产判定本体 | L0、L1 | 事件流 |

### 8.3 module 清单

模块表见 [`docs/ARCHITECTURE.md`](../../ARCHITECTURE.md)。`schedule` 是唯一排程核。`what-next` / `where-next` 是 `ScheduleOutput` 的两个视图。

数据流：原始源 → dataplat 断面 → plan → priority → schedule
（judge 判定 / state 推进）→ ScheduleOutput → validate → console / explain。
滚动重排是再次切断面、再次排程。

### 8.4 现有包归宿

| 包 | 归宿 | 理由 |
|---|---|---|
| schema | contracts | 41 数据集契约本体，合并尚未完成 |
| data, mdm | dataplat | 来源与主数据 |
| scheduling | 已删除 | 转发包已撤 |
| kernel/aps.py、dispatch.py、erp.py | 已删除 | 已被新核取代 |
| kernel/score.py | 暂留 | smt 与 planning 仍引用 |
| domain | 样例车间恢复回路，对拍后拆 | 仍被 console / recover 使用 |
| dispatch | 对照臂，对拍后撤 | 现行 KPI 仍走这条路径 |
| planning | plan | lot 级字段待移入 priority |
| priority | priority | 保持 |
| optimize | schedule 的可选解法 | 默认关闭 |
| explain / insight / evidence / llm | explain | 同语义合并 |
| api / demo / timeline / design / i18n | console | 页面改读 ScheduleOutput |
| smt | simhost | 留下仿真与 KPI |

### 8.5 迁移顺序

1. 真断面进入 dataplat。
2. judge 只查表判定。
3. schedule() 写出规则 ScheduleOutput。
4. validate 独立复算。
5. simhost 对拍现行 KPI。
6. 对拍通过后，console 改读计划，撤掉对照臂里的第二套排程器。
