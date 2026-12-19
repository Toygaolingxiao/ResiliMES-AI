# 05 · 测试计划

状态：设计稿（2026-12-19）。模块边界以 [`docs/ARCHITECTURE.md`](../../ARCHITECTURE.md) 为准。
四层测试对应 V 左侧阶段：单体↔详细设计、结合↔基本设计、系统↔系统式样、
验收↔要件。编号追溯完整见 §6。规则 `schedule()` 尚未写出完整机台时间轴，
ST-01 / ST-02 在构造接通前不得记为通过。

## 1. 通用纪律

- 种子：开发 1–5（RL 训练 3–5），保留 6–8、留出 9–18 不碰
  （REQ-NF-07）。
- 既有基线零漂移：新框架未启用时，现有 pytest、7 天 kpi-baseline、
  48h benchmark lock 全过且逐位不变（REQ-NF-04）。每步实装后先跑
  这组，再跑新测试。
- 失败不许改期望值蒙混：基线数字变化须有原因记录并重新冻结，
  冻结动作单独评审。

## 2. 单体测试（UT，对详细设计）

| 编号 | 内容 | 追溯 | 通过标准 |
|---|---|---|---|
| UT-01 | 每机制判定边界：等号、半开区间交接、空集、数据缺失 unknown、重复实例 | DD-JDG-01..06、REQ-C-13 | 全绿 |
| UT-02 | 约束表加载：坏 schema、未知参数、悬空引用、停用行语义 | DD-JDG、REQ-E-06、F-21 | 坏表全拒、好表全过 |
| UT-03 | 转移函数逐个：落定/完成/到达/截止/停机/tick，含过期事件 gen 判别 | DD-STA-02..08 | 全绿 |
| UT-04 | 状态不变量断言：五条不变量在随机动作序列下恒成立（属性测试） | DD-STA、REQ-E-07 | 无破坏 |
| UT-05 | 快照/恢复往返：序列化→恢复→状态 hash 一致 | DD-STA、REQ-F-23 | 逐位一致 |
| UT-06 | 判定纯函数性：同输入两遍结果与证据一致，状态未被改 | SPEC-JDG-06 | 一致 |
| UT-07 | 软罚计算：rank 位移、纳期 tardiness、权重生效 | DD-JDG-06、REQ-F-26 | 数值对 |
| UT-08 | 单向依赖：import DAG 检查（BD-01/07 边界） | BD-01/07 | 无违规导入 |

## 3. 结合测试（IT，对基本设计）

| 编号 | 内容 | 追溯 | 通过标准 |
|---|---|---|---|
| IT-01 | 断面→判定→排程→推进→输出→复算最小完整流程（合成小例，手工可算）。路径：`dataplat` → `state.hydrate` → `judge` → `schedule` → `validate` | BD-10、REQ-F-19 | 输出与手工期望一致，复算零违规 |
| IT-02 | 约束表开关对照：关一行重跑，差异只出现在该行相关事件，报告列明停用行 | BD-05、REQ-F-21 | 差异可解释 |
| IT-03 | 加一行同机制约束不改代码即生效 | REQ-F-21 | 生效且证据带新行 id |
| IT-04 | 判定一致性：采样动作，规则构造 / CP-SAT 候选 / RL 掩码 / `validate` 结论一致。四方共用 `judge.ConstraintRegistry` | REQ-C-12 | 采样全一致 |
| IT-05 | 中途快照恢复续跑 vs 不间断跑，终态与 KPI 一致 | REQ-F-23 | 逐位一致 |
| IT-06 | 三解法同断面各产输出并过复算；注入异常验证降级链 | REQ-F-25、SPEC-SOL-04 | 全过复算，降级记录完整 |
| IT-07 | 重放包往返：导出→导入→重跑，输出逐位一致 | REQ-NF-10 | 一致 |

## 4. 系统测试（ST，对系统式样）

| 编号 | 内容 | 追溯 | 通过标准 |
|---|---|---|---|
| ST-01 | SMT2020 断面端到端 48h 强规则运行，产出双视图 + 复算报告 | REQ-F-19、SPEC-VAL-01 | 跑通，报告完整 |
| ST-02 | **48h 对拍**：seeds 1–3、resilimes、plan+hard，8 个 LOCK_KEYS 与 `benchmark_ci_lock.json` 逐位比对；先核数据 hash 与参数包 hash | REQ-F-20 | 逐位一致 |
| ST-03 | 复算抓违规：注入硬违规计划、双视图不一致计划、unknown 数据计划，validator 须分别拒绝/报告 | REQ-F-24、C-11 | 全抓出，unknown 单独计数 |
| ST-04 | CP-SAT/RL 接入后同断面对照：Q-time 违规不高于规则基线（字典序底线） | REQ-F-15/25 | 不破底线 |
| ST-05 | 性能：判定耗时占比、单次 p95、断面构建与全厂构造时延 | REQ-NF-01/08 | 判定占比 ≤30%，时延达预算 |
| ST-06 | 确定性：同输入跑两遍，输出与 hash 逐位一致 | REQ-NF-09 | 一致 |

对拍基线方法：口径先行——策略、种子、视界、plan/hard 开关、参数
包 hash、数据文件 hash 六项全同才比 KPI；任一不同，比对作废重跑。
KPI 定义与现行 `finish()` 一致（on-time 分母为视界内到期 lot、
tardiness 加权、Q-time 违规只计新开窗 missed 等），不另起口径。
7 天 kpi-baseline 与历史引用数字（71/486.7/82.12）是不同口径，
分开报告不混用。

## 5. 验收测试（AT，对要件）

| 编号 | 内容 | 追溯 | 通过标准 |
|---|---|---|---|
| AT-01 | 验收锚点总检：ST-01+ST-02+ST-03 全过 | REQ-F-19/20/24 | 全过 |
| AT-02 | 33 类映射核对：逐行落点（进表/数据层），无遗漏 | REQ-F-22 | 33/33 |
| AT-03 | 客制表达核对：客制清单逐项标准机制表达或残差裁定记录 | REQ-C-14 | 逐项有着落 |
| AT-04 | 防识别核查：对外材料清单过红线（无指纹、泛化命名、启用行不整体公开） | REQ-NF-11 | 清单全过 |
| AT-05 | 评审门记录齐全：G1–G9 出口标准逐项判定，未过项明说 | 00 §4 | 记录完整 |

## 6. 追溯矩阵（完整性检查）

| 要件 | 式样 | 设计 | 测试 |
|---|---|---|---|
| REQ-F-19 全链 | SPEC-IN-01、STA-01/02 | BD-10、DD-STA | IT-01、ST-01、AT-01 |
| REQ-F-20 对拍 | SPEC-VAL-05 | DD-VAL-04 | ST-02、AT-01 |
| REQ-F-21 约束表 | SPEC-IN-02、JDG-05 | BD-05、DD-JDG | UT-02、IT-02/03 |
| REQ-F-22 机制分离 | SPEC-IN-04、JDG 机制表 | BD-05、03 §5 | AT-02 |
| REQ-F-23 重放 | SPEC-STA-06/07 | BD-08、DD-STA | UT-05、IT-05/07 |
| REQ-F-24 复算 | SPEC-VAL-02/03/04 | BD-07、DD-VAL | ST-03、AT-01 |
| REQ-F-25 同台 | SPEC-SOL-01..06 | DD-SOL | IT-06、ST-04 |
| REQ-F-26 软约束 | SPEC-JDG-04 | DD-JDG-06 | UT-07 |
| REQ-C-11 三值 | SPEC-JDG-02/03 | DD-JDG | UT-01、ST-03 |
| REQ-C-12 一致性 | SPEC-JDG-06、SOL-02 | BD-06 | IT-04 |
| REQ-C-13 边界 | SPEC-JDG-07 | DD-JDG-01..05 | UT-01 |
| REQ-C-14 客制 | SPEC-JDG 机制表 | 03 §5 | AT-03 |
| REQ-E-06 表加载 | SPEC-IN-02 | BD-05 | UT-02 |
| REQ-E-07 不变量 | SPEC-STA-05 | DD-STA 不变量 | UT-04 |
| REQ-E-08 语义可发现 | SPEC-VAL-05 | DD-VAL-04 | ST-02/03 |
| REQ-NF-08 性能 | SPEC-SOL-05 | DD-JDG 性能预算 | ST-05 |
| REQ-NF-09 确定性 | SPEC-STA-07、JDG-06 | BD-08 | UT-06、ST-06 |
| REQ-NF-10 可复现 | SPEC-IN-02 | DD-IN-01 | IT-07 |
| REQ-NF-11 防识别 | —（流程约束） | 00 §5 | AT-04 |
| REQ-F-27 候选清单归属 | SPEC-JDG-08 | BD-11、03 §8 | IT-01、UT-01 |
| REQ-C-15 硬软分界 | SPEC-JDG-09/10、VAL-06 | BD-11、05 §7 | UT-02、ST-03 |

完整性结论：补遗每条 REQ 至少一条 SPEC（NF-11 为流程约束，由 AT-04
直接验收）、每条 SPEC 至少一条 DD/BD、每条 DD 至少一个 UT/IT、
每条 REQ 至少一个 ST/AT。既有 REQ 的追溯沿用既有文档，本矩阵只
覆盖补遗新增。

## 7. 验收标准裁决（2026-12-18）

「零违规」只管硬约束；软约束看 KPI 对拍，两本账分开。验收时硬行
配置 hash 钉版，关任何硬行须单独说明（硬行原则上不许关，见
SPEC-JDG-09）；软行权重调整须记录在运行记录中。

## 8. 旧 33 类边界测试清单（汲取自旧册 §3 各卡 Tests 与 §5）

旧册每卡的 Tests 逐项映射到机制/行，作为 UT-01 每机制边界测试的
用例清单；实现到哪一机制，就把该机制对应行的用例写成测试，不许
只测等号漏掉缺失与重复实例。来源章节：旧册
CONSTRAINT_SEMANTICS.md §3 各卡 Tests 行。

| 旧类 | 机制 / 行 | 边界用例 |
|---|---|---|
| C01 | M04 `batch.lot_limit`/`batch.wafer_limit` | lot 限额、wafer 限额、等号、交错重叠批次分开查、wafer 数缺失 |
| C02 | M08 `sync.pairing` | 伙伴缺失、伙伴重复使用、机台不合格、数量比 |
| C03 | M03 `route.branch_return` | 正确返回、错误返回、无返回（视界末 incomplete）、嵌套分支 |
| C04 | M07 `dedication.linked_steps` | 同机台、异机台、停机超阈 re-pin、部分路线（单关联步） |
| C05 | M05 `tool_state.conditioning` | 等号触发、长间隔多 dummy、视界首 idle、dummy 越过下一产品 start |
| C06 | M06→M01 `instruction.recipe` | 匹配、不匹配、过期、必填步缺失、指示冲突 |
| C07 | M06→M01 `instruction.tool_set` | 单机台、集合、冲突取交集、过期、必填步缺失 |
| C08 | M05 `tool_state.cumulative_pm` | 等号可开始、跨阈值做完后强制保养、初始超阈不死锁、保养与加工重叠、增量缺失 |
| C09 | M01 `eligibility.qualification` | 合格、不合格、空集不可行、recipe 不在主数据 |
| C10 | M01 `eligibility.tool_mode` | 可用、排除、多 port 聚合、模式不明 unknown |
| C11 | M01 `eligibility.lot_lifecycle` | 终态 lot、活跃 lot、lot 不在主数据、生命周期词表别名归一 |
| C12 | M01 `eligibility.location.*` | 各子规则、优先级冲突与被压制证据、allow 与 deny 分开、场所不明 |
| C13 | M02 `window.hold` | 无限期 hold、release 前、等号、时刻畸形 |
| C14 | M05 `tool_state.consumable` | 已装、需切换预留、不可切换、需求缺失（不靠名字猜） |
| C15 | M01 `eligibility.inhibit` | 八种键形状（通用规则表非空列组合）、sublot 类型、lot 级例外、多规则命中、键未映射 |
| C16 | M05 `tool_state.setup` | 重叠、恰好间隔、首件策略、数量查表边界、dummy 矩阵项 |
| C17 | 数据层（M04 既有预留） | 冻结正确、机台被移、冻结事件缺失、他 lot 占冻结位、重复事件仍查 |
| C18 | M02 `window.release` | release 前、等号、date-only 时区/日始策略、值畸形 |
| C19 | M02 `window.planned_pm` | 窗内 start、窗前开始重叠入窗、窗末等号、相对分钟转换 |
| C20 | M06→M12 `instruction.priority` | 顺序恰合、位移罚、未指示 lot 插入不失效、过期指示 |
| C21 | M02 `window.calendar` | 非工作窗内、跨窗、边界相接、作用域日历不串用 |
| C22 | M01+M02 `eligibility.alarm_deny` | 生效前、生效等号、生效后、已清除、通配、运行中不追溯（细节见机制稿 M01） |
| C23 | M04 `capacity.parallel_batch` | 容量等号、重叠、半开交接、在制 lot 占容量 |
| C24 | M06→M01 `instruction.location` | 场所匹配、不匹配、过期、场所不明、指示冲突 |
| C25 | M04 角色变体 `capacity.segment_block` | follower 被挡、先行离开后放行、他 flow 不受挡、段未闭合 |
| C26 | M03 `route.order_skip` | 顺序、等号、允许 skip、禁止 skip、步不在主数据 |
| C27 | M11 `transfer.route_deny` | 允许、禁止、自环策略、allow-list 缺席、场所不明 |
| C28 | M09 `timelag.qtime` | 等号、迟到、重复进入新 instance、有始无终、嵌套窗 |
| C29 | M10 `aux.*` | 已指派、未指派、组别错、inactive、库存超容、跨机台重叠占用 |
| C30 | M03 `route.rework_return` | 正确返回、错误返回、无返回、重复 rework 分帧 |
| C31 | M07 `dedication.rework_return_tool` + 数据契约候选集 | 集内、集外、空集不可行、过期、必填步缺失；返工回原机台与 re-pin |
| C32 | 数据层时长函数 | 恰合、容差边界、合批数量规则、dummy 时长表、fallback 带 provenance |
| C33 | M11 `transfer.capacity` | 容量等号、超容、迟到（arrival 晚于下一步 start）、延迟出发、初始位置首搬、路线不明 |

旧册 §5 验收条的搬运口径：每行约束有规格（机制稿）、实现状态、
validator 规则与上表边界测试四件齐全才算落表完成；五方判定一致
由 IT-04 验收；unknown 率与 pass 率分开报（ST-03）；约束 pack 带
seed、参数 hash、密度、激活率、provenance，合成 pack 标注合成；
硬约束违规经 validator 独立复算为零（`REQ-C-15` / `05 §7`）；Q-time 等硬行结果先于软 KPI 增益报告。
