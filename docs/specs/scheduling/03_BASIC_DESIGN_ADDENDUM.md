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
