# 约束机制与约束表设计

状态：设计稿（2026-12-17）。旧体系：33 类约束（C01–C33），源于既有系统
的功能点清单，不是机制清单。本稿把它重构成「约 12 种机制 + 一张可配置
约束表」：机制在代码里实现一次，实例和开关在表里，事实在 MES 里。

## 1. 设计原则

1. **机制与实例分离。** 代码只实现机制（M01–M12）。某个 fab 用哪几条、
   参数多少、开还是关，全部是约束表里的行。加一行不改代码；换 fab 换表。
2. **事实 / 语义 / 配置三层。** 事实归 MES（lot 在哪台机台跑过、rework
   记录、hold 状态），要在 MES 显示的东西就记在 MES；约束语义归约束层
   （事实推出什么限制、违反算不算不可行、例外怎么处理）；配置归约束表
   （开关、参数、作用范围）。按机制分类，不按数据存在哪个系统分类——
   旧 C31 就是反例：名字带系统痕迹，机制其实是 dedication。
3. **一张表，多方共读。** `schedule`、优化器（CP-SAT 建模）、RL action mask、
   独立 validator 读同一张约束表、调用同一套机制判定。任何一方不许硬编码
   自己的约束副本。同一个 action 在同一状态下，各方结论必须一致。
4. **三值可行性保留。** 判定结果 `allowed / denied / unknown`。主数据缺失
   永远不静默当 allowed；生产排程把 unknown 当 denied，报告里单独计数。
5. **边界语义写在机制里，不写在实例里。** 等号过不过、区间半开
   `[start, end)`、重复实例分开查、缺失事件算不算违规——这些是机制的
   定义，实例只能选机制声明过的选项（如 C19 的两种窗口语义），不能自创。
6. **站点客制优先用标准机制表达。** 表达不了的残差要明说，并决定是留扩展点
   还是放弃；不许为了装下某个实例偷偷给机制加特例分支。
7. **对外只展示机制层和通用层。** 站点客制规则只标「站点配置」，小众
   约束泛化命名；整套配置的组合本身是指纹，不整体公开。

## 2. 机制层定义

12 种机制。每种给：输入、判定、状态、对应求解器原语、旧 C 编号。

### M01 候选集掩码（eligibility mask）

- 输入：候选动作 (lot, step, tool, recipe, location)；一组集合来源
  （资格矩阵、指定集合、排除集合、场所谓词、通用规则表，见 §3）。
- 判定：tool 必须落在所有硬来源的交集内；任一来源为空集 = 不可行
  （不是无限制）；来源数据缺失 = unknown。recipe 维同理（指定 recipe）。
- 状态：无（静态或带有效期的集合）。证据记录每个来源的贡献和被压制的来源。
- 原语：eligibility 掩码；CP-SAT 里是 optional interval 的存在性限制。
- 旧编号：C06（recipe 维）、C07、C09、C10、C11（lot 维资格）、C12、
  C15、C22（带生效时间的负掩码）、C24、C27（路线维掩码）。

**报警负掩码细节（汲取自旧册 §3 C22 卡）。** 行
`eligibility.alarm_deny` 的判定对象是 (tool, lot pattern, recipe
pattern) 三元匹配，时间维与 M02 共用同一生效区间：

- 生效与等号：候选 start 严格晚于生效时刻、且早于清除时刻（若有）
  时 denied。start 恰等于生效时刻按行内声明的边界策略判；未声明时
  缺省放行，即生效视为发生在该 start 之后。start 恰等于清除时刻
  放行（清除区间为半开，清除时刻起不再禁止）。
- 清除：清除时刻可空；为空表示在本视界内不自动解除，只能由新的
  清除记录结束。清除只影响清除时刻及以后的 start，不改写清除前
  已判 denied 的证据。
- 通配：pattern 语言显式声明；缺省只有 `*` 是通配符，其余字符按
  字面匹配，不做隐含的正则或大小写折叠。需要其它通配语义时在行
  参数里声明 pattern 语言，不靠 pattern 内容猜。
- 不追溯：报警生效时已经在加工的事件不追溯 denied，只禁止生效后
  新开始的匹配候选；已运行事件在证据里不记本行违规。
- 畸形即 unknown：pattern 畸形或生效/清除时刻畸形时判定为 unknown
  （生产口径按 denied 拦截、报告单独计数，见 §1 原则 4），不静默
  当作无报警。畸形若在约束表加载期即可检出，按 §9 迁到加载失败
  整表拒绝，不留到运行时逐候选 unknown。

### M02 时间窗掩码（time-window mask）

- 输入：动作区间 `[start, end)`；一组时间窗，每窗声明语义：
  `no_start_in_window` 或 `no_overlap_window`；或单边界（最早开始）。
- 判定：start 不早于所有最早开始界；不落入禁始窗；区间不与禁重叠窗
  相交。边界等号：start == 窗口结束、start == release 均通过。
- 状态：日历区间树（按作用域：global / fab / tool / lot）。
- 原语：时间窗掩码；CP-SAT 里是 start/end 的域限制或 forbidden intervals。
- 旧编号：C13、C18、C19、C21；C22 的时间维、C17 的冻结区间部分。

### M03 路线与栈（route precedence + flow stack）

- 输入：lot 路线序列、当前指针、分支/rework 定义（入口步、返回步）、
  skip 规则、min/max lag（见 M09）。
- 判定：下一步 start ≥ 上一步 end；进入分支/rework 压栈帧，离开只能在
  声明的返回步且子流程完成；skip 只许显式规则或声明的无 recipe 策略。
  horizon 结束时栈未清空 = incomplete，不静默通过。
- 状态：lot 路线指针、pass 计数、流程栈（帧带 instance id 和进入原因）。
- 原语：precedence（linear 不等式）+ automaton（栈状态转移）。
- 旧编号：C03、C26、C30。重入流是本机制的结构属性，不是单独约束。

### M04 累积容量（cumulative capacity）

- 输入：资源 id、容量、每个预留的区间和需求量（批次数、wafer 数、
  搬运量、库存占用）。
- 判定：任一时刻活跃需求和 ≤ 容量；等号通过。区间半开，交接时刻不重叠。
- 状态：资源占用剖面（profile）。
- 原语：CP-SAT `cumulative`；库存水位型用 `reservoir`。
- 旧编号：C01（批次双限：lot 数和 wafer 数是两个 M04 资源）、C23、
  C33 的容量维、C29 的库存容量维、C17 的占用维、C25（见 §3）。

### M05 设备状态转移（tool state transition）

- 输入：设备当前状态（上一 recipe、已装耗材、累积计数器、上次产品结束
  时刻）；候选动作；转移代价/触发规则（setup 矩阵、切换时间、dummy
  触发阈值、保养阈值与增量）。
- 判定：`next_start ≥ prev_end + setup(prev,next) + interval(prev)`；
  耗材不匹配须先完成切换预留；idle 间隔 ≥ max_idle 须插入 dummy 分割；
  计数器 > 阈值禁止开始，跨阈值的一件可做完、其后强制保养预留并清零。
  矩阵缺项 = unknown（除非配置声明为零）；数量查表用声明的插值/钳制，
  不许静默取最小值。
- 状态：设备上一 recipe/lot/end、耗材状态、计数器、dummy 到期时刻。
- 原语：circuit（序列）+ table/element（查表）+ 条件预留。
- 旧编号：C05、C08、C14、C16。

### M06 外部指示（external instruction）

- 输入：上游下发的指示记录（对象 lot/step、指示内容、有效期、来源、
  硬/软标记、来源优先级）。
- 判定：指示本身不直接判定，它**编译**成其它机制的输入：指定设备/场所/
  recipe → M01 的一个集合来源；指定顺序 → M12 的软目标；过期指示不生效；
  指示目标不存在 = unknown。指示的语义以指示记录为准，不以排程事件的
  flag 为准。
- 状态：指示存储（带有效期和来源）。
- 原语：无直接原语，是配置/数据层到机制层的编译器。
- 旧编号：C06、C07、C20、C24 的数据来源维（判定维分别归 M01/M12）。

### M07 记忆 / 绑定（dedication）

- 输入：绑定组定义（关联步集合或触发事件）、lot 已记录的绑定机台、
  re-pin 规则（如机台 down 超阈值）。
- 判定：组内首步选定的机台记为 `remembered_tool`，后续关联步只能用它；
  re-pin 触发时更新记忆并留证据。触发事件可以是「关联步首步」，也可以是
  「rework 后回原机台」——后者的事实（上次在哪台跑）记在 MES，约束层
  只消费。
- 状态：lot 按绑定组记的 remembered_tool。
- 原语：element（查记忆）+ M01 掩码（单元素集合）。
- 旧编号：C04、C31。

### M08 同步配对（synchronisation）

- 输入：配对规则（主体 lot、伙伴 lot 的选取规则和数量比、共同步、
  合格机台）、伙伴 lot 状态。
- 判定：主体、伙伴、机台原子预留，同 start；伙伴按 lot id 消费，
  不许重复使用；end 同步与否由配置声明。伙伴缺失/状态不明 = unknown。
- 状态：配对预留、伙伴消费记录。
- 原语：interval 等式约束 + reservoir（伙伴库存消费）。
- 旧编号：C02；批次同进同出是 M08 的同族实例（与 M04 双限组合）。

### M09 区间时限（time-lag window）

- 输入：区间定义（起始步、结束步、instance id）、下限/上限时限。
- 判定：`end_step_end − start_step_start ≤ limit`（max 型，等号通过）；
  min 型为 `≥ limit`。区间内含加工、等待、setup、搬运。重复进入是新
  instance；窗可嵌套；horizon 内有始无终按声明策略记 incomplete/violation。
  派工前 shield：估算剩余最短路径，动作使时限不可达则 deny/flag。
- 状态：活跃时限窗（opened-at、deadline）。
- 原语：precedence 带 min/max lag（generalized precedence）。
- 旧编号：C28。due date 是本机制以订单为区间的实例（见 §5）。

### M10 辅助资源预留（auxiliary resource）

- 输入：所需资源组、资源个体（active 标记、位置）、机台库存容量、
  装卸/预留区间。
- 判定：须为整个加工区间预留一个具体的、active 的、组别正确的资源
  个体；一个个体同时只能服务一台机台；机台库存占用不超容量（M04）。
  未指派 = denied；资源不明 = unknown，永不通过。
- 状态：资源个体位置、active 标记、预留区间、机台库存。
- 原语：no-overlap（每个个体一条时间线）+ cumulative（库存）。
- 旧编号：C29。模具、探针卡、操作员技能都是本机制实例（操作员是
  cumulative 型个体池）。

### M11 搬运（transfer）

- 输入：当前位置、目的位置、路线表（allow/deny 语义显式声明）、搬运
  时间、路线容量、出发策略。
- 判定：路线不在 allow 集（allow 模式）或在 deny 集 = denied；
  `[departure, arrival)` 预留路线容量（M04）；arrival ≤ 下一步 start；
  初始位置到首台机台也要建模；容量零 = 不可搬运（除非配置声明零为
  无限）；路线不明 = unknown，不是零时间。
- 状态：lot 当前位置、路线占用剖面。
- 原语：precedence（搬运时间）+ cumulative（容量）+ M01（路线掩码）。
- 旧编号：C27、C33。

### M12 软优先级（soft priority）

- 输入：期望顺序/rank、期望机台、权重、有效期、置信度。
- 判定：不进掩码，进目标函数。偏离量 = rank 位移 + 机台不匹配，
  按权重罚。未被指示的 lot 插入不使 rank 失效；批次成员按一个队列项计
  （配置声明时）。
- 状态：指示存储（同 M06）。
- 原语：目标函数项。
- 旧编号：C20。hot lot 分级、WIP 平衡目标也是本机制实例。

### 不是机制的东西

旧 33 里有三件不是约束，是输入数据，新体系里归数据层，不进约束表：

- **时长函数**（旧 C32）：`duration(product, step, tool, recipe, qty)`
  查表 + 容差校验。原语 element。它决定所有预留的区间长度，但本身是
  函数不是约束；缺项 = unknown，fallback 平均值须带 provenance。
- **生命周期过滤**（旧 C11）：终态 lot 不可排，是 M01 的 lot 维资格，
  数据来自 MES 生命周期状态。
- **冻结占用**（旧 C17）：在制 lot 绑定机台/步/实际开始时刻，是初始
  条件，落成 M04 的一条既有预留 + M02 的固定区间；缺失冻结事件是
  validator 的完整性检查，不是派工约束。

## 3. 站点客制逐项的标准实现

### C12 优先级 resolver → M01 交集 + 来源优先级字段

旧语义：七种子规则（例外指定、记忆/MES 指定、先行 lot 返回机台、派工
预留、在途目的地、flow 场所 allow-list、lot 场所 allow/deny）按声明
的优先级顺序裁决，记录胜出者和被压制者。

标准实现：每种子规则编译成 M01 的一个集合来源，来源带
`priority`（整数）和 `mode`（`intersect` / `override`）：

- 默认全部 `intersect`：候选集 = 各来源交集。绝大多数子规则（场所
  allow-list、例外指定、记忆指定）本来就是交集语义，不需要裁决顺序。
- 真正需要「高优先级压过低优先级」的来源标 `override`：存在 override
  来源时，候选集 = 最高 priority 的 override 来源集合，再与所有
  intersect 来源取交集。
- 证据照旧记录：每个来源的集合、是否被 override 压制、最终交集。
  「被压制的规则冲突也要留证据」由证据记录满足，不需要 resolver。

残差：旧语义里「胜出规则违规时低规则冲突不被隐藏」——新实现里交集
为空时证据列出每个来源，定位冲突来源的能力不降。真正的残差只有一种：
某子规则的集合本身依赖另一子规则的裁决结果（条件集合）。目前七种里
没有这种；若将来出现，用 M06 编译期的条件展开处理，不给 M01 加分支。
结论：resolver 退役，变成数据字段。

### C15 八种键形状 → 通用规则表（键列可空 = 通配）

旧语义：八种键形状的 inhibit 规则 + lot 级例外。

标准实现：一张规则表，键列为
`(product, flow, step, tool, machine_recipe, process_def, sublot_type)`，
每列可空，空 = 通配。八种形状就是八种非空列组合，不再是代码里的
八个分支。判定：候选动作匹配任一规则（非空列全等）且无针对该规则的
lot 级例外 → denied。例外表 `(rule_id, lot)` 独立存放。

残差：无。匹配性能靠键列索引（见 §7）。新键维度加一列即可，
不改判定代码。结论：八种形状退役，变成表结构。

### C20 上游优先级指示 → M06 + M12

标准实现：指示记录进 M06 存储，编译为 M12 软目标（rank 位移罚 +
机台不匹配罚，权重来自指示的置信度字段）。声明为硬的指示编译为
M01 来源（指定机台）或 M03 顺序约束，不走软通道。
残差：无。旧语义本就是软约束，混在硬约束表里是分类问题，不是机制问题。

### C24 上游场所指示 → M06 + M01 场所谓词

标准实现：指示编译为 M01 的一个场所谓词来源（tool.location == 指示
场所），带有效期。场所内选哪台自由。无指示 = 该来源不参与交集；
机台场所不明 = unknown。
残差：无。

### C25 先行段封锁 → M04 段资源 + 角色字段

旧语义：先行 lot 进入声明段后，同 flow 的 follower 在先行 lot 离开段
之前不得开始段内步。

标准实现：段 = 一个 M04 资源，容量语义带角色：先行 lot 持有时
follower 需求不可满足；follower 之间互不阻塞（先行离开后多个
follower 可同时在段内）。落成机制参数 `holder_role: pilot` +
`blocked_role: follower` 的互斥资源，不是普通 cumulative（普通
cumulative 容量 1 会把 follower 之间也串行化，过约束）。

残差：角色互斥是 M04 的一个参数化变体，需要机制层支持
「持有者角色 × 被阻塞角色」矩阵。这是 12 种机制里唯一为站点客制规则
开的参数，但它同时能表达量测段封锁、工程 lot 段封锁等同族规则，
不是单点特例。段成员资格来自声明的步集合，不用名字模式匹配。
结论：保留为 M04 变体，实例行标「站点配置」。

### C02 配对同步 → M08

标准实现：M08 原生表达——主体/伙伴/机台原子预留、同 start、伙伴按
id 消费、数量比、end 同步可配置。伙伴选取规则（按产品、按批次、
指定 id）是实例参数。
残差：无。配对同步在行业里小众但机制通用（任何「两个 lot 必须同批
同始」的工艺都是它），对外泛化命名为「配对同步」，不写具体工艺名。

### C14 耗材匹配 → M05 状态 + M01 兜底

旧语义：recipe 需特定耗材已安装，或切换预留先完成。

标准实现：耗材是 M05 设备状态的一维：状态 = 已装耗材集合，
转移 = 切换预留（占时，参数为切换时间矩阵）。不允许切换的机台
（无切换能力或切换被禁）退化为 M01 资格掩码。recipe 需求来自
typed 数据，不从名字猜。
残差：无。文献里本就多并入 setup/资格，本设计与之一致。

### C31 rework 回原机台 → M07 实例，事实归 MES

标准实现：M07 绑定组，触发事件 = rework，绑定值 = MES 记录的上次
加工机台。MES 存事实并显示；约束表里一行实例声明「rework 后绑定
原机台」及 re-pin 策略（原机台 down 时怎么办——旧语义没写，新表
必须声明，这是旧 C31 的一个语义缺口，迁移时补）。
残差：无。旧名字退役；候选集非单元素的情况（旧文档写「Several
tools mean any one may be chosen」）与真实语义不符，迁移时按真实
语义（单机台绑定）落表，旧文档该句作废。

## 4. 约束表 schema

```python
class Mechanism(StrEnum):
    M01_ELIGIBILITY
    M02_TIME_WINDOW
    M03_ROUTE_STACK
    M04_CUMULATIVE
    M05_TOOL_STATE
    M06_INSTRUCTION
    M07_DEDICATION
    M08_SYNC
    M09_TIME_LAG
    M10_AUX_RESOURCE
    M11_TRANSFER
    M12_SOFT_PRIORITY


class SourceLayer(StrEnum):
    STANDARD  # 教科书/求解器标准
    SEMI_GENERIC  # 半导体通用
    SITE_CONFIG  # 站点配置（站点客制规则）


class ConstraintRow(BaseModel):
    id: str  # 稳定 id，如 "qtime.zone_a"
    mechanism: Mechanism
    name: str  # 泛化命名，不含工艺/产品指纹
    source_layer: SourceLayer
    hardness: Literal["hard", "soft"]
    enabled: bool  # 开关，语义见下
    params: dict  # 按 mechanism 的参数 schema 校验
    scope: Scope  # 作用范围：fab/area/family/flow/step 集合
    data_source: Literal["mes", "master", "upstream", "config"]
    legacy_ids: list[str]  # 旧 C 编号，可空（新约束）
    version: int  # 行版本，变更递增
    # M01 来源专用
    priority: int = 0
    mode: Literal["intersect", "override"] = "intersect"


class ConstraintTable(BaseModel):
    table_version: str
    rows: list[ConstraintRow]
    # pack 元数据：seed、parameter hash、density、activation rate、provenance
    pack: PackMeta
```

**开关语义（2026-12-18 裁定口径更新，见 `SPEC-JDG-09`）。** 硬约束行原则上禁止关闭（生产加载器默认拒绝 `hardness="hard"` 且 `enabled=false`；仅在显式消融实验开关开启时允许停用并强制记入运行报告）。软约束行 `enabled=false` = 该行不参与目标罚分（不是 unknown），仍保留在表内并计入 pack hash；来源裁决产生的每 lot 每 ope 候选机台清单按 `REQ-F-27` / `SPEC-JDG-08` 归 L1 数据平台产出，L2 `M01` 仅消费清单执行掩码判定。

**参数校验。** 每种 mechanism 有自己的 params schema（pydantic
判别联合），表加载时全量校验：未知参数、类型错、必填缺失 → 加载
失败，不带病运行。参数里的 id 引用（机台、flow、步）加载时对主数据
做存在性检查，悬空引用 = 加载失败（区别于运行时数据缺失的 unknown）。

**版本。** 行版本随内容变更递增；表版本 = 全部行内容 hash。
运行记录（book）钉住表版本，复现实验时表必须逐字节一致。

## 5. 缺口约束进表

标准对照发现的 9 项缺口，按机制归位和期次：

| 缺口 | 机制 | 期次 | 说明 |
|---|---|---|---|
| due date / 交期 | M09（订单区间）+ M12（tardiness 罚） | 一期 | 论文实验需要订单级指标；硬 deadline 与软 due date 分开两行 |
| min time lag | M09（min 型） | 一期 | 与 Q-time 同机制，参数方向不同，几乎零成本 |
| 量测抽检 skip | M03（skip 规则）+ 抽样策略参数 | 一期 | 数据集本身含抽样概率；skip 判定进 M03，抽样决策是策略层 |
| campaign 最小连续运行数 | M05（序列状态计数） | 一期 | setup 矩阵的同族扩展；数据集含此数据 |
| lot 拆分/合并 | M03 + M04（子 lot 数量守恒 reservoir） | 二期 | 改变 lot 身份模型，影响面大，先预留行 |
| 物料 pegging | M04 reservoir（库存水位） | 二期 | 需物料主数据；预留行，enabled=false |
| 操作员技能 | M10（个体池 cumulative） | 二期 | 需人力数据；预留行 |
| no-wait / blocking | M09（lag=0 等式）/ M04（占机变体） | 二期 | 特定工艺段；预留行 |
| 冻结期分级 | M02（frozen/slushy/liquid 三区窗口） | 二期 | 流程约束；与 C17 冻结占用衔接，预留行 |

预留行 = 表里有行、schema 合法、enabled=false、params 可为空模板。
这样缺口在表里可见、可计数，不靠文档记忆。

## 6. 迁移路径

### 6.1 33 类逐行映射

| 旧 | 机制 | 新表行（示例 id） | 备注 |
|---|---|---|---|
| C01 批次大小 | M04 ×2 | `batch.lot_limit`, `batch.wafer_limit` | 双限两个资源 |
| C02 配对同步 | M08 | `sync.pairing` | 泛化命名 |
| C03 分支返回 | M03 | `route.branch_return` | 与 C30 同机制 |
| C04 设备记忆 | M07 | `dedication.linked_steps` | |
| C05 conditioning dummy | M05 | `tool_state.conditioning` | 泛化命名 |
| C06 指定 recipe | M06→M01 | `instruction.recipe` | recipe 维掩码 |
| C07 指定设备 | M06→M01 | `instruction.tool_set` | |
| C08 累积保养 | M05 | `tool_state.cumulative_pm` | |
| C09 设备能力 | M01 | `eligibility.qualification` | 逐台资格矩阵是数据补齐问题 |
| C10 排除设备 | M01 | `eligibility.tool_mode` | port 聚合规则进 params |
| C11 排除 lot | M01（lot 维） | `eligibility.lot_lifecycle` | 数据归 MES |
| C12 场所限制 resolver | M01 多来源 | `eligibility.location.*`（每子规则一行） | resolver 退役，见 §3 |
| C13 hold/release | M02 | `window.hold` | |
| C14 耗材匹配 | M05（+M01 兜底） | `tool_state.consumable` | |
| C15 多维 inhibit | M01 通用规则表 | `eligibility.inhibit` | 八种键形状退役 |
| C16 setup/interval | M05 | `tool_state.setup` | |
| C17 WIP 冻结 | 数据层（M04 既有预留） | —（不进表） | 初始条件 |
| C18 release 时间 | M02 | `window.release` | 与 C13 同机制不同来源 |
| C19 PM 窗口 | M02 | `window.planned_pm` | 两种窗口语义进 params |
| C20 优先级指示 | M06→M12 | `instruction.priority` | 唯一软约束归位 |
| C21 非工作日历 | M02 | `window.calendar` | 作用域显式 |
| C22 在线报警禁止 | M01 + M02 | `eligibility.alarm_deny` | 带生效时间的负掩码 |
| C23 并行容量 | M04 | `capacity.parallel_batch` | |
| C24 场所指示 | M06→M01 | `instruction.location` | |
| C25 先行段封锁 | M04 角色变体 | `capacity.segment_block` | 标 SITE_CONFIG |
| C26 顺序与 skip | M03 | `route.order_skip` | |
| C27 禁止搬运路线 | M11（M01 路线维） | `transfer.route_deny` | |
| C28 Q-time | M09 | `timelag.qtime` | 含 shield |
| C29 辅助资源 | M10（+M04 库存） | `aux.reticle` 等 | 对外泛化为辅助资源 |
| C30 rework 返回 | M03 | `route.rework_return` | 与 C03 同机制 |
| C31 rework 回原机台 | M07 | `dedication.rework_return_tool` | 事实归 MES；补 re-pin 策略 |
| C32 时长函数 | 数据层 | —（不进表） | element 查表 |
| C33 搬运容量 | M11（+M04） | `transfer.capacity` | |

33 个全部有着落：29 个进表（C12 拆多行、C01 拆两行），C17/C32
归数据层，C11 进表但数据归 MES。机制分布：M01×9 行来源、M02×5、
M03×3、M04×5、M05×4、M06×4（编译层）、M07×2、M08×1、M09×1、
M10×1、M11×2、M12×1（行数含拆分，合计多于 33 是拆行所致）。

### 6.2 旧文档退役

1. 新机制文档（M01–M12 形式化定义 + 边界语义）替代旧 33 类卡片，
   旧卡片的边界细节（等号、重复实例、缺失事件）逐条搬进对应机制，
   不许在迁移中丢失。
2. 旧文档加退役横幅，指向新文档和映射表；C 编号保留为 legacy_ids，
   不再新增。
3. 规格层（io/v2）里引用 C 编号处改为引用机制 + 行 id，legacy 编号
   只作追溯。

### 6.3 实现顺序与验收

| 步 | 内容 | 验收 |
|---|---|---|
| 1 | 约束表 schema + 加载校验 + 33 类映射落表（全 enabled，行为等价声明） | 表加载通过；映射表逐行可查；停用行报告正确 |
| 2 | M01/M02/M03/M09 判定实现（掩码与时限，覆盖行数最多） | 每机制边界测试（等号、unknown、重复实例）；与旧卡片语义逐条对照 |
| 3 | M04/M05/M07/M10/M11 预留与状态实现 | 同上；占用剖面与 validator 独立复算一致 |
| 4 | M06 编译层 + M12 软目标 + M08 同步 | 指示过期/冲突/override 证据完整 |
| 5 | 四方共读接线：派工、CP-SAT、RL mask、validator 同表 | 采样 action 四方结论一致；unknown 单独计数 |
| 6 | 缺口一期四行启用（due date、min lag、抽检、campaign） | 实验对照：开/关各跑一遍，KPI 差异可解释 |

每步验收的共同条：硬约束违规经 validator 独立复算近零；unknown 率
与 pass 率分开报；pack 带 seed、参数 hash、密度、激活率、provenance。

## 7. 风险与取舍

**表达力损失。** 三处真损失，都已明说：(1) C12 条件集合型子规则
（集合依赖另一规则裁决）新体系不直接支持，靠 M06 编译期展开，
展开不了的要改数据建模；(2) M04 角色互斥是为段封锁开的参数，
机制纯度降一档，换来不串行化 follower；(3) 软约束统一进 M12
目标函数，旧 C20「声明为硬」的指示要改走 M01/M03，配置迁移时
逐条确认。其它客制项无表达力损失，属分类归位。

**性能。** M01 通用规则表匹配是主要热点：键列索引（按非空列组合
建哈希索引）后单次判定 O(命中规则数)。M04 占用剖面用区间树，
判定 O(log n)。RL mask 每步要对全部候选动作判定，机制判定必须
增量化（状态变更只重算受影响行）；若全量重算，mask 成本随行数
线性增长——表行数预计 40–60 行，可控，但要在实现步 5 实测。

**RL mask 接口变化。** 旧接口按 C 编号出 mask，新接口按机制出
mask 并附行 id 证据。影响：(1) 观测空间里约束相关特征要重编，
旧 checkpoint 不兼容，实验要重跑基线；(2) unknown 在 mask 里
单独一维（不与 denied 合并），策略能学到「数据缺失」与「真禁止」
的区别；(3) 软约束不进 mask，进 reward 的罚项，权重来自表里
params，调权重 = 改表不改代码。

**组合指纹。** 整张启用行清单 + 参数是某工厂 的指纹。对外材料只
展示机制层、标准/半导体通用行和合成 pack；SITE_CONFIG 行不整体
公开，单行引用时泛化命名、改参数。站点表与公开示例表物理分开，
不靠纪律靠文件位置。

## 8. 编号重排（2026-12-17 追加）

旧 C01–C33 的顺序是原系统功能点的历史顺序，无机制含义。新编号按
「派工判定时被问到的先后」排，读者顺着编号读就是一次判定走完的
顺序；同机制相邻，机制之间按静态→动态→软目标递进：

| 新号段 | 机制 | 内容 | 旧号来源 |
|---|---|---|---|
| K01–K09 | M01 候选集掩码 | 资格、设备模式、lot 生命周期、inhibit 规则表、场所子规则、报警负掩码、指定设备、指定 recipe、场所指示 | C09 C10 C11 C15 C12 C22 C07 C06 C24 |
| K10–K14 | M02 时间窗掩码 | release、hold、PM 窗口、日历 | C18 C13 C19 C21 |
| K15–K17 | M03 路线与栈 | 顺序/skip、分支返回、rework 返回 | C26 C03 C30 |
| K18–K19 | M07 记忆/绑定 | linked steps、rework 回原机台 | C04 C31 |
| K20–K24 | M04 累积容量 | 批次双限、并行容量、段封锁（角色变体） | C01 C23 C25 |
| K25–K28 | M05 设备状态转移 | setup、累积 PM、conditioning、耗材 | C16 C08 C05 C14 |
| K29 | M10 辅助资源 | 辅助资源预留与库存 | C29 |
| K30 | M08 同步配对 | 配对同步 | C02 |
| K31 | M09 区间时限 | Q-time（+ min lag 一期新增 K32） | C28 |
| K33–K34 | M11 搬运 | 路线禁止、搬运容量 | C27 C33 |
| K35 | M12 软目标 | 优先级指示（+ 纳期罚函数一期新增 K36） | C20 |

规则：
- 编号只作阅读顺序与引用锚点，身份以行 id（如
  `eligibility.qualification`）为准；新增行插队用小数号或段尾追加，
  不重排已有编号。
- M06 外部指示是编译层，不占号段；指示行按编译目标归入对应机制段
  （指定设备进 K01 段、优先级进 K35）。
- C17/C32 归数据层，无新号；legacy_ids 保留旧 C 号供追溯。
- 缺口一期四行入段：min lag K32、纳期 K36、量测抽检归 M03 段尾、
  campaign 归 M05 段尾。

## 裁决补充（2026-12-18）：旧 C31 拆两行

旧 C31 实际混了两种机制，拆开记录，不再共用一个编号：

1. **候选集覆盖**：当前 operation 上上游已整理好的机台清单，可覆盖
   路线主数据定义的候选集。按断面契约（REQ-F-27）归数据平台整理，
   排程器只见整理后的清单；空集/缺失处置是数据契约边界条款，
   不进约束表。
2. **返工回原机台**：lot 返工后下次必须回同一机台，事实记在上游
   系统，语义是绑定（M07）。re-pin 策略（原机台长期不可用怎么办）
   待补，实装时定。

## 旧册退役与汲取清单（2026-12-18 裁决）

旧 33 类文档（CONSTRAINT_SEMANTICS.md）仅作开发途中参考，退役为
历史归档，不再是语义基准。退役前汲取五样，不全盘搬运。五样已搬
（2026-12-18），落点如下，旧册只剩历史归档作用：

| 汲取项 | 状态 | 落点 |
|---|---|---|
| C22 生效/清除/通配/不追溯/畸形 unknown 细节 | 已搬 | 本文件 §2 M01 报警负掩码细节 |
| 33 类 Tests 清单 | 已搬 | `docs/specs/scheduling/05_TEST_PLAN.md` §8 |
| unknown 逐类触发条件（含迁到加载失败的迁移声明） | 已搬 | 本文件 §9 |
| horizon 未完成报告格式与视界末二分 | 已搬 | `docs/specs/scheduling/02_SYSTEM_SPEC_ADDENDUM.md` §7 |
| 证据字段的实体与时刻 | 已搬 | 02 补遗 §7（SPEC-JDG-10）与 03 补遗 §4 Evidence 字段 |

入口索引与分表中的旧编号引用随搬运处置：C 编号只作 `legacy_ids`
追溯，不再作语义基准。

## 9. unknown 逐类触发与加载失败迁移（汲取自旧册 §3 各卡 Unknown 行）

旧册每卡一条 Unknown 触发条件，逐项映射如下。迁移声明：凡在约束表
加载期即可检出的配置层问题——行参数里的 id 引用悬空、定义缺失、
pattern/时间窗畸形、语义开关未声明——一律迁到**加载失败、整表
拒绝**（与 §4 参数校验一致），不再运行时逐候选报 unknown；只有
运行时事实缺失（状态、场所、计数、伙伴等随断面变化的数据）保留
unknown。来源类行已按 SPEC-JDG-08 移出约束表归断面数据契约的，
其空集/缺失处置按数据契约边界条款，不进本表判定。

| 旧类 | 机制 / 行 | unknown 触发（旧册 §3） | 新处置 |
|---|---|---|---|
| C01 | M04 `batch.*_limit` | 限额或 wafer 数缺失 | 限额是行参数，缺失/畸形加载失败；成员 wafer 数是事实，缺失 unknown |
| C02 | M08 `sync.pairing` | 伙伴定义或伙伴 lot 状态缺失 | 定义缺失加载失败；伙伴状态不明 unknown |
| C03 | M03 `route.branch_return` | 分支定义缺失 | 加载失败（定义是配置） |
| C04 | M07 `dedication.linked_steps` | 关联步定义缺失 | 加载失败 |
| C05 | M05 `tool_state.conditioning` | max idle 或 dummy recipe 缺失 | 行参数/recipe 引用缺失加载失败 |
| C06 | M06→M01 `instruction.recipe` | recipe id 畸形或不可解析 | 指示数据契约校验拒绝该指示并报来源；不静默放行 |
| C07 | M06→M01 `instruction.tool_set` | 指定机台不在主数据 | 同上，指示校验拒绝 |
| C08 | M05 `tool_state.cumulative_pm` | 增量、阈值或初始计数器缺失 | 阈值是行参数，缺失加载失败；增量表缺项与初始计数器是事实/主数据，unknown |
| C09 | M01 `eligibility.qualification` | recipe 不在资格主数据 | unknown（空集是 denied/不可行，与缺失区分，见 M01） |
| C10 | M01 `eligibility.tool_mode` | 模式或聚合规则缺失 | 聚合规则未声明加载失败；机台模式不明 unknown |
| C11 | M01 `eligibility.lot_lifecycle` | lot 不在 lot 主数据 | unknown（数据契约侧先行拦截时按契约报） |
| C12 | M01 `eligibility.location.*` | 场所或规则目标缺失 | 规则目标悬空加载失败；机台场所不明 unknown |
| C13 | M02 `window.hold` | hold 数据畸形（含 release 时刻无效） | unknown（事实数据畸形，不当作已 release） |
| C14 | M05 `tool_state.consumable` | recipe 耗材需求缺失 | unknown（不从 recipe 名字猜需求） |
| C15 | M01 `eligibility.inhibit` | 规则键未映射或所选 recipe 未映射 | 规则键未映射加载失败；候选所选 recipe 未映射 unknown |
| C16 | M05 `tool_state.setup` | setup 或 interval 表项缺失 | unknown，除非行参数声明缺项为零 |
| C17 | 数据层（M04 既有预留） | 绑定机台或实际开始时刻缺失 | 断面完整性检查拒绝/报告，不进派工判定 |
| C18 | M02 `window.release` | release 时间戳畸形 | unknown；date-only 须声明时区与日始规则，未声明按畸形处理 |
| C19 | M02 `window.planned_pm` | 窗口不可解析 | 加载失败（日历是配置） |
| C20 | M06→M12 `instruction.priority` | 指示目标缺失 | 指示校验拒绝该指示；软目标不产生 unknown 拦截 |
| C21 | M02 `window.calendar` | 声明作用域的日历缺失 | 加载失败（作用域已声明而日历不在表/主数据） |
| C22 | M01+M02 `eligibility.alarm_deny` | pattern 或报警时刻畸形 | 加载期可检出的畸形整表拒绝；运行时下发的报警记录畸形 unknown（见 M01 报警细节） |
| C23 | M04 `capacity.parallel_batch` | 容量缺失 | 行参数缺失加载失败 |
| C24 | M06→M01 `instruction.location` | 机台场所缺失 | unknown（无指示是不参与交集，与场所有指示但不明区分） |
| C25 | M04 角色变体 `capacity.segment_block` | 先行 lot 身份或段步集合缺失 | 段步集合缺失加载失败；先行身份不明 unknown |
| C26 | M03 `route.order_skip` | 步不在路线主数据 | unknown（不删除该步蒙混） |
| C27 | M11 `transfer.route_deny` | 路线表语义或场所缺失 | allow/deny 语义未声明加载失败；目的地场所不明 unknown |
| C28 | M09 `timelag.qtime` | 区步映射缺失 | 加载失败（映射是行参数引用） |
| C29 | M10 `aux.*` | 资源组或容量缺失 | 组定义/容量参数缺失加载失败；具体资源不明 unknown，永不放行 |
| C30 | M03 `route.rework_return` | rework 定义缺失 | 加载失败 |
| C31 | M07 `dedication.rework_return_tool`；候选集覆盖归数据契约 | 候选机台不在主数据 | 数据契约校验拒绝/报告；空集是不可行不是无限制 |
| C32 | 数据层时长函数 | 周期数据或数量缺失 | unknown，除非声明 fallback 且带 provenance 记录 |
| C33 | M11 `transfer.capacity` | 路线时间或容量缺失 | unknown（路线不明不是零时间）；容量为行参数时缺失加载失败 |

计数口径不变：保留为 unknown 的，生产排程按 denied 拦截，报告
单独计数，不与业务违规合并（§1 原则 4）。

## 待确认（助手建议方向，未裁决）

- 状态补齐机制所需字段（多 Q 窗、栈、绑定组）再接线；先补事实通道。
- 接口签名闭合：约束表/配置进 Scheduler 签名；CandidateAction 补
  partner/aux/route 位置。
- 宏观设计降为 opt-in 提案，不进基线；对拍跑通前新增设计文档
  排在接线之后。
- 追溯矩阵按自家规则重做或改规则；进表计数、K 段空槽更正。
- M09 数据缺失静默 allowed 改回 unknown。
