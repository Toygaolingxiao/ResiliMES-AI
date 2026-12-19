# ResiliMES-AI 缺口清单（大 / 中 / 小项目）

> 架构基准已改到 [`docs/ARCHITECTURE.md`](../ARCHITECTURE.md)。本清单仍是 2026-12-12 快照，计数不重算。条目里的 P3 / RTD 是当时的缺口分类，不是现行模块划分。

- **基准：** main `e503b18`，2026-12-12 逐项核对代码、文档与 issue 得出。之后合入的改动可能已经补上了其中一部分，请对照当前代码看。
- **用途：** 作为今后课题的备份清单，不是已排好的开发计划。
- **优先级：** 高 / 中 / 低 是整理时的判断，请按产品方向调整。高＝没有它就不能接真实数据或试点；中＝商用化前要补；低＝打磨项。
- **类别：** A＝仓库里有证据（依据列给文件路径或 issue 编号）；B＝对照商用 fab MES + APS 的常见期望判断的，仓库里没有写，是否真的需要取决于目标客户。
- **交互版：** [可筛选的页面](https://cursor.com/canvas/store-3e67b1b8-cb15-40ec-9935-75f115a7f51c/00bc497a-7df1-4800-a13c-7b187d2d498e)（需要登录 Cursor 才能打开）。

合计：**10 个大项目**，**32 个中项目**，**92 个小项目**（A 类 65 项，B 类 27 项）。按优先级：高 32，中 45，低 15。
- **计数守卫：** 上行总数与总览表由 `tests/test_gap_inventory_doc.py` 对本文逐项重算并与快照钉值核对（CI 的 docs-only 路径亦运行该测试）。守卫只保证本快照内部一致，不表示清单条目今日仍全部开放；有意增删条目时，须在同一 PR 内同步改上行、总览表与测试钉值。

## 2026-12-15 对账增补（不重数下表）

下表与各条目是 2026-12-12 基准（main `e503b18`）的快照，总数（10/32/92）
不因本增补重算。2026-12-13–15 合入与审计 #211 对账如下：

- **已落地（契约层）**：33 类约束语义（#208，[CONSTRAINT_SEMANTICS.md](../design/CONSTRAINT_SEMANTICS.md)）、typed Parquet/Arrow schema（#209，41 张数据集＝输入 39＋输出 2、308 字段，[DATA_SCHEMA.md](../design/DATA_SCHEMA.md)）、写入前校验门＋validate-before-cast（#210）、CI `data-schema` job 装 pyarrow 真跑且 skip 即失败＋dup PK/逆转区间写拒绝测试（#212）、style-budget 计数器认大写 CSS 拼写（#213，条目 7.4.2 的该绕过已关，其余绕过仍在）、README 2026-10-24 旧数字段内 stale 标记补齐（#214）、排程规格 v2 合并（#215，[specs/scheduling/](../specs/scheduling/)：单一 `scheduling.io/v2`、23 张逐表规格覆盖 41 张数据集、约束编号对齐 C01–C33、守卫测试进 CI 全绿；旧分支已删）。
- **仍开放**：schema 未配线（零生产消费者，未进 dispatch/KPI/RL/simulator，条目 1.4 的导入缺口不变）；validate 只是结构校验（缺列/多列/类型/null/PK 唯一/区间），不查 FK/值域/snapshot 纯度/unknown；33 类引擎未逐类实现、无 implementation status 对账、§5 验收未达成（条目 3.4 应按此读）；`RESILIMES_OPT_ENGINE` 开关未接线（设了静默无效）；GDPO 2h 训练护栏信号方差为 0（12h 起有方差，RL 对照需 12/24h＋统一奖励尺度；护栏失败记录完整：种子 14–18、−3.57pp、+106.8；torch/GDPO 训练测试 CI 仍跳过）；评估 runner 不在仓库、三臂无逐种子归档、EVAL 页眉矛盾；CMA-ES 不存在、GRPO 只有名字（条目 3.3.1 不因此关闭）；numpy 未声明依赖；Q-time 闸门等号口径不一。
- **已核实为真**：强基线是真代码；核心数字 CI 锁定（71 次可避免违规 29/29/13、486.7 完工/次、82.12% 准时、118/280）。审计 #211 的 P0-2 已关、Batch 1 已合。
- 条目 10.1.2 的计数漂移（测试数/行数）已在本次文档对账中改为不再写死；其余漂移仍按条目处理。

## 总览

| 大项目 | 中项目数 | 小项目数 | 其中高优先 | A 类（仓库证据） |
|---|---:|---:|---:|---:|
| 1. 数据接入与系统集成 | 5 | 13 | 8 | 9 |
| 2. 长期计划 P1（投片与交期） | 4 | 9 | 5 | 7 |
| 3. 短期排程 P2（瓶颈滚动计划） | 4 | 10 | 3 | 9 |
| 4. 实时派工 P3（RTD） | 2 | 5 | 2 | 4 |
| 5. 优先度 P4 | 2 | 5 | 2 | 4 |
| 6. 主数据管理 MDM | 2 | 6 | 3 | 5 |
| 7. 可视化、解释与界面 P5 | 4 | 17 | 2 | 10 |
| 8. 仿真孪生、评估与 AI | 3 | 7 | 1 | 5 |
| 9. 平台工程：安全、持久化、部署 | 4 | 14 | 5 | 9 |
| 10. 产品化、文档与试点 | 2 | 6 | 1 | 3 |

## 已经有的，不算缺口

下面这些已核对过代码，清单里不再重复列。

- **统一界面壳与导航**：/、/planning、/timeline、/dispatch、/priority、/report、/cases、/quality、/verify、/ai、/mdm、/import、/workshop、/legacy 都有路由（resilimes/api/app.py）。
- **派工决定核心**：dispatch/select.py、decide.py 与参数包、影子对比（smt/shadow.py），带 DecisionRecord 与九个偏离原因码。
- **硬 Q-time、冻结区、PM 日历**：smt/hard_qtime.py、freeze.py、pm_plan.py。CI 同时跑 plan 与 strict_qtime 两种模式。
- **解释层**：Evidence Schema 三档、FactRegistry、cases（owner / waiting）、factcheck、investigator。
- **优先度库**：priority/ 下有 bands、tiers、override、policy、view。缺的是接口与页面。
- **主数据版本日志与校验**：mdm/history.py（可回退）与 mdm/validate.py。
- **评估纪律**：预注册模板、留出种子登记、KPI 基线测试、设计棘轮。

## 1. 数据接入与系统集成

现在只能读 SMT2020 公开数据集和样例车间；和真实 MES / ERP / 设备之间没有可用的双向通道。

### 1.1 事件接入

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 1.1.1 | 事件契约 v1 | source + event_id + seq + occurred_at 等字段的版本化 schema，按 (source,event_id) 去重。 | 高 | A | issue #146 未做；resilimes/ 下没有 ingest 包 |
| 1.1.2 | 缺序检测与回放器 | seq 缺口检测，以及能把同一契约的事件文件或 HTTP 流回放进系统。 | 高 | A | issue #146；docs/PRODUCT_ARCHITECTURE.md §4「事件接入：现在没有」 |
| 1.1.3 | 实时推送通道 | 消息队列或 WebSocket/SSE，让页面和派工随事件更新。现在是页面主动拉取。 | 高 | A | resilimes/ 全部 .py 里没有 websocket/SSE；Redis 只在 txn/store.py 做锁 |
| 1.1.4 | 乱序、迟到、重复事件的容错 | 事件时间与接收时间分离，状态机按事件时间重建。 | 中 | B | 商用 MES 接入通用要求 |

### 1.2 MES / EAP 对接

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 1.2.1 | 批次履历与设备状态实时同步 | 从 MES 取 WIP、hold、设备 E10 状态。现在 live 模式只通过 Zetaris SQL 读取数据库表。 | 高 | A | resilimes/data/zetaris_source.py；docs/ASSUMPTIONS.md |
| 1.2.2 | 派工建议写回 MES | 把 what-next 回答和计划队列写回 MES / RTD，并带幂等键。 | 高 | B | api/ 里没有 what-next 或写回类端点 |
| 1.2.3 | SECS/GEM 等设备通信 | 架构文档把它划给 EAP/MES，本工具不直接做，只作字段语义参考。 | 低 | A | docs/PRODUCT_ARCHITECTURE.md §4 P3 |

### 1.3 ERP / SAP 对接

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 1.3.1 | 订单、BOM、路线、物料可用量同步 | 从 SAP PP 之类的系统读计划订单和生产订单。 | 高 | A | mdm/validate.py 文档明写 does not sync SAP；UNIFIED_UI.md /mdm「不做 SAP 同步」 |
| 1.3.2 | 计划日期与数量回写 | P1 的投片计划回写 ERP（BAPI / IDoc / OData 按客户版本选）。 | 中 | A | docs/PRODUCT_ARCHITECTURE.md §4 P1 只有设想 |

### 1.4 数据导入

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 1.4.1 | 主数据与 WIP 导入 | /import 现在只吃事件日志（lot, step, tool, event_type, timestamp），用来做解释。机台、路线、订单、在制品都不能导入。 | 高 | A | resilimes/explain/ingest.py 头部注释；product/import/import.js |
| 1.4.2 | 导入预览的已知误读 | 两行无表头文件首行被当表头；全空逗号行抬高列数；纯日期表头被当数据等 8 项。行不会丢，但提示可能不准。 | 低 | A | docs/design/KNOWN_LIMITS.md §1 |
| 1.4.3 | 数据质量监控与血缘 | 每次导入或同步后给出缺失、冲突、过期的报告，并保留来源。 | 中 | B | 商用 MES / APS 通用要求 |

### 1.5 真实数据验证

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 1.5.1 | 实厂数据试跑 | 目前所有结果来自 SMT2020 公开数据集、样例车间和合成压力场景，没有任何实厂数据的验证。 | 高 | B | README 数据来源；docs/SMT2020_PROVENANCE.md |

## 2. 长期计划 P1（投片与交期）

P1 目前是一个雏形：倒排 + 基线优先度 + 可选的投片提前。还不是产能计划。

### 2.1 投片决策

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 2.1.1 | 滚动重算的投片优化 | 现在的「重算」只是把每个投片时间往前挪 pull_h 小时，不会早于快照，也不看产能。这不是优化器。 | 高 | A | resilimes/smt/release_plan.py 头部注释；api/planning_api.py |
| 2.1.2 | 投料控制 L1（CONWIP / 瓶颈缓冲） | 按在制数上限或瓶颈队列工作量推迟投片。设计已写，代码没有。 | 高 | A | issue #170 §4 S5；smt/release_control.py 不存在 |
| 2.1.3 | 投片计划的版本、审批与下发 | 每次重算有记录，但没有审批、冻结、下发到下游的流程。 | 中 | A | api/planning_api.py 只有 runs / recompute |

### 2.2 产能模型

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 2.2.1 | 瓶颈机群可用产能 | 扣除 PM、预计停机、换型后的机群日历产能，作为 P1 的输入。 | 高 | A | PRODUCT_ARCHITECTURE.md §5「主要缺口：产能模型」 |
| 2.2.2 | 产能负荷图与瓶颈预警 | 按周 / 日显示机群负荷与需求，提示超载。/planning 现在只显示队列、在制、装置状态。 | 高 | A | docs/design/UNIFIED_UI.md §3 /planning |

### 2.3 交期与价值

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 2.3.1 | PlanningBaseline 契约 | 冻结的每 lot 基线（步 due、价值档、plan slack）交给 Priority。 | 高 | A | issue #177 OPEN；planning/baseline.py 已有雏形 |
| 2.3.2 | 交期承诺（ATP / CTP） | 给新订单回答「能不能接、什么时候交」。 | 中 | B | 商用 APS 通用能力 |
| 2.3.3 | 需求、预测、安全库存 | 订单池、需求预测、产出计划。属于 ERP/IBP 范围，是否自建要先定边界。 | 低 | B | PRODUCT_ARCHITECTURE.md §8（与 SAP PP/DS、IBP 的关系） |

### 2.4 方案比较

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 2.4.1 | 多方案 what-if 对比 | 同一周期下保存多个投片 / 产能方案，并排比较交期、负荷、风险。现有的只是 7 个预设扰动场景。 | 中 | A | api/app.py /api/scenarios；没有方案保存与对比接口 |

## 3. 短期排程 P2（瓶颈滚动计划）

P2 现在是「每个 tick 排到下一步」，没有向前几个小时的队列。这是排程线最大的空缺。

### 3.1 滚动计划

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 3.1.1 | 2–4 小时队列投影 | 每台机的有序队列，区分冻结区承诺与冻结区外预测。 | 高 | A | issue #138 Epic OPEN；#170 §5 S6 |
| 3.1.2 | 计划有效期与失效语义 | 队列带有效期和状态哈希，过期或缺失时 P3 退回本地规则。 | 高 | A | issue #176 / #170；smt/freeze.py 的冻结区只在仿真内 |
| 3.1.3 | 瓶颈检测与分族放置 | 自动找出瓶颈机群，并按机群放置 lot。现在光刻靠静态指定。 | 中 | A | issue #170 §5；L2 默认关，未实现 |
| 3.1.4 | 重排触发策略 | 什么偏离、多大阈值、多久重排一次。偏离原因码有九个，但没有「偏离超阈值就触发重排」的闭环。 | 中 | A | PRODUCT_ARCHITECTURE.md §2；dispatch/select.py 只记录偏离 |
| 3.1.5 | 计划稳定性指标 | 相邻两次计划的变动率（nervousness）。设计已列入 S6 验收，代码未见。 | 中 | A | issue #170 §5 S6 验收 |

### 3.2 Q-time 与可行性

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 3.2.1 | 默认模式 Q-time 可行 | README 称默认路径仍有 71 次可避免的 Q-time 违规；strict_qtime 模式才是硬门控。issue #138 提醒这是历史口径，需要在当前代码上复核。 | 高 | A | README.md 第 78 行；issue #138；CI 同时跑 plan 与 strict_qtime |

### 3.3 优化算法

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 3.3.1 | 全厂或子问题优化器 | CP-SAT 只用于样例车间的参考评分；SMT2020 路径没有。设计明确把全厂 MILP/CP-SAT 放在排除项，只许 Phase 4 做子问题。 | 中 | A | resilimes/domain/cpsat.py（仅被 agents/orchestrator.py 引用）；issue #170 §排除项 |
| 3.3.2 | 组批与换型联合优化 | 炉管批次凑批、换型矩阵、光罩的联合排序。现在是派工规则里的批次规则，不是排程层决策。 | 中 | B | README「Operation logic」；商用 APS 通用能力 |
| 3.3.3 | PM 与排程联合优化 | PM 现在是错开的固定日历，派工避让它；不会为了排程去挪 PM。 | 中 | A | resilimes/smt/pm_plan.py 头部注释（PM fixed） |

### 3.4 约束建模覆盖

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 3.4.1 | 光罩与搬送等次级资源 | smt/ 下有 reticle 相关代码，但是否覆盖全部场景、是否进入 P2 约束，没有文档证明。 | 低 | A | grep 命中 smt/fab.py、simulate.py；未逐项核实 |

## 4. 实时派工 P3（RTD）

派工逻辑成熟，但只活在仿真里；没有对外的 what-next 服务。

### 4.1 服务化

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 4.1.1 | what-next 接口 | MES 发请求、返回选中 lot 和原因，幂等、可回放、有 SLA。 | 高 | A | api/ 路由里没有；/dispatch 页面只列九个偏离原因码 |
| 4.1.2 | 跟随 P2 队首与偏离留痕 | 默认跟队首，偏离写原因码与记录。 | 高 | A | issue #138 / #176；dispatch/select.py 已能挂偏离原因 |
| 4.1.3 | 高可用与延迟预算 | 端到端 p99 < 1 s、主备、可用性 99.9%。仓库里的 ms 级数字只是仿真内计算时间。 | 中 | A | PRODUCT_ARCHITECTURE.md §4 P3 |

### 4.2 人机协同

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 4.2.1 | 派工员接受 / 拒绝反馈 | 记录人工是否采纳建议及原因，回流到案件和参数评审。 | 中 | B | 商用 RTD 通用要求；现有 cases 只有 owner 与 waiting |
| 4.2.2 | 参数包的在线治理 | ParameterPack 与影子对比已有；缺的是评审、灰度、回滚流程。 | 低 | A | resilimes/dispatch/params.py；smt/shadow.py |

## 5. 优先度 P4

库层（覆盖记录、政策包、视图）已经有了，但产品层没接上：页面空、没有接口。

### 5.1 覆盖与审计

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 5.1.1 | 覆盖的 API 与界面 | 计划员提 hot、改档位，填原因和到期时间。priority/override.py 有记录结构，api/ 没有 priority 路由。 | 高 | A | resilimes/priority/override.py；api/*.py 无 priority 路由；issue #181 OPEN |
| 5.1.2 | 覆盖持久化与回放 | 覆盖的保存、到期自动失效、事后回放。 | 中 | A | issue #181 §2.1 |
| 5.1.3 | /priority 页面显示真实档位与 rank | 页面现在只显示样例 overview 的队列，score 为空就空着，明写不编 band / rank。 | 高 | A | docs/design/UNIFIED_UI.md §3 /priority |

### 5.2 政策与价值

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 5.2.1 | 班次级政策包的操作入口 | PriorityPolicyPack（按订单类设档位下限与层序上限）只有代码，没有页面。 | 中 | A | resilimes/priority/policy.py |
| 5.2.2 | 和客户等级、订单类的对接 | order_class 与价值来自样例或数据集，不是 ERP 订单。 | 中 | B | PRODUCT_ARCHITECTURE.md §4 P4 |

## 6. 主数据管理 MDM

有版本历史和校验，但改动不进调度，能改的字段也很少。

### 6.1 版本与生效

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 6.1.1 | 改动真正影响排程 | 版本日志是独立叠加层，调度器仍然读已发布快照。让它生效会改变 KPI，需要先过评估协议。 | 高 | A | resilimes/mdm/history.py 头部注释；api/mdm_api.py「Not read by the dispatcher」 |
| 6.1.2 | 扩大可编辑的实体与字段 | 现在只有 tool、material 两类，字段只有 status、on_hand、state。路线、recipe 资格、PM 日历、换型矩阵、Q-time、班次日历都没有。 | 高 | A | mdm/history.py 中 ENTITIES 与 FIELDS |
| 6.1.3 | 生效时间与审批 | 按生效时间留版本、变更审批、复演时取当时版本。现在只记录谁、何时、改了什么，可回退。 | 中 | A | PRODUCT_ARCHITECTURE.md §4 主数据；mdm/history.py |
| 6.1.4 | 并发写保护 | 版本日志是整个 JSON 文件读改写，没有锁。两人同时改可能互相覆盖。 | 中 | A | mdm/history.py：_load / _save 无 lock（schedule_store.py 有 flock，mdm 没有） |

### 6.2 校验与同步

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 6.2.1 | 校验结果进入界面与门禁 | validate.py 能列出资格缺失、路线对不上等问题；是否在导入或发布前强制拦截，没有看到。 | 中 | A | resilimes/mdm/validate.py（thin checklist） |
| 6.2.2 | 与 SAP / MES 的主数据同步 | 真正的源头在外部系统。这里需要同步、差异比对、冲突处理。 | 高 | B | UNIFIED_UI.md /mdm「不做 SAP 同步」 |

## 7. 可视化、解释与界面 P5

这是最成熟的一块。缺口主要在「只读」「只看录制的一次运行」「没有通知」。

### 7.1 甘特图 /timeline

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 7.1.1 | 显示当前真实计划而不是录制回放 | 数据来自一次记录好的 SMT2020 运行，页面只读。 | 高 | A | resilimes/timeline/smt_book.py「Read-only」 |
| 7.1.2 | 冷启动时间 | 默认 book 冷建约 3 分钟，被淘汰后的 book 同样慢。 | 中 | A | timeline/smt_book.py 头部注释 |
| 7.1.3 | 交互式调整 | 拖拽 lot、锁定、手工插单并重算。现在只能右键问「为什么」。 | 中 | B | 商用 APS 甘特通用能力 |
| 7.1.4 | 计划与实际叠加 | 同一条时间轴上看计划条与实绩条的偏差。 | 中 | B | PRODUCT_ARCHITECTURE.md §4 P5 提到，未见页面 |
| 7.1.5 | 条数上限与规模 | 窗口条数上限默认 8000，lot 有显示上限。已在页面标注，但大厂全量要靠服务端聚合。 | 低 | A | timeline/model.py limit=8000；docs/TIMELINE_SCOPE.md |

### 7.2 解释与案件

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 7.2.1 | 统一 explain 契约 | version / tier / factcheck / degraded 的单一契约和 schema 测试。 | 中 | A | issue #147 |
| 7.2.2 | 反事实手段只有三种 | 解释器能提的手段只有 prioritise、clear_down、skip_pm。 | 中 | A | resilimes/explain/explainer.py 第 32 行 LEVERS |
| 7.2.3 | 案件协作 | 已有 owner 与 waiting 状态；没有指派通知、评论、升级、SLA、关闭验收。 | 中 | A | docs/CASES.md；explain/cases.py |
| 7.2.4 | 接第三方排程器时的结果级归因 | 拿不到决策记录时只能做延误分解，再用孪生复演。读外部数据的路径还很薄。 | 中 | B | PRODUCT_ARCHITECTURE.md §4 P5 |

### 7.3 告警与输出

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 7.3.1 | 告警与通知 | Q-time 即将违规、设备 down、案件超时时通知到邮件 / Slack / 值班系统。代码里没有任何通知通道。 | 高 | B | resilimes/ 下未见 webhook / smtp / slack 类代码 |
| 7.3.2 | 报告与数据导出 | 报告页有打印样式；CSV / Excel / PDF 导出、定时发送未见。 | 中 | B | api/ 无导出端点 |
| 7.3.3 | KPI 趋势与班次交接看板 | 跨班次、跨周的趋势和交接报告页面化。handover 后端有，页面未见。 | 中 | B | resilimes/insight/handover.py；product 页面里没有交接页 |

### 7.4 前端工程

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 7.4.1 | Console 模块化 | console.js 约 2,800 行，状态与视图耦合，目标降到 800 行以内。 | 中 | A | issue #148 |
| 7.4.2 | 设计棘轮的已知绕过 | 大小写、var() 迂回、JS 内联样式、同 PR 改基线等，属于检测而非锁。 | 低 | A | docs/design/KNOWN_LIMITS.md §2 |
| 7.4.3 | 工場页需要 SMT2020 数据 | 用样例车间时 /workshop 会提示需要 SMT2020。 | 低 | A | docs/design/UNIFIED_UI.md /workshop |
| 7.4.4 | 浏览器端自动化测试 | CI 只有 mypy、pytest、smoke_test --mock、KPI 基线；没有浏览器 e2e。 | 中 | A | .github/workflows/ci.yml；tests/ 无 e2e / browser 文件 |
| 7.4.5 | 无障碍与大屏 / 移动 | 已有键盘焦点与减少动画；车间大屏、平板巡检视图没有。 | 低 | B | UNIFIED_UI.md 只定义桌面 1280–1920 |

## 8. 仿真孪生、评估与 AI

评估纪律很扎实（预注册、留出种子、负结果也归档）。缺口在孪生的校准和 AI 的实际价值。

### 8.1 孪生

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 8.1.1 | 孪生与实厂校准 | 用真实履历校准加工时间、故障分布、搬送时间，并持续比对孪生与现实的偏差。 | 高 | B | 只有 SMT2020 数据集；无校准模块 |
| 8.1.2 | simulate.py 拆分 | 单文件近 3,000 行，派工已抽成 dispatch/，其余仍在里面。 | 低 | A | resilimes/smt/simulate.py 2,958 行 |
| 8.1.3 | 多场景蒙特卡洛与鲁棒性评估 | 同一计划在多种故障 / 扰动抽样下的分布，而不是单一种子。 | 中 | B | 已有 stress_gen，但没有面向计划的鲁棒性指标 |

### 8.2 评估协议

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 8.2.1 | 预注册 A/B 的首次完整落地 | S4 预注册模板已合入；L1 投料控制 A/B 还没跑，因为 L1 没做。 | 中 | A | docs/SCHED_PREREG.md；issue #170 S4–S5 |
| 8.2.2 | 噪声地板 | 每种子 56 个到期 lot，5 种子 95% CI 约 ±5.9pp，小于 3pp 的改进不可证伪。需要更大样本。 | 中 | A | issue #170 §0 |

### 8.3 AI 层

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 8.3.1 | AI 值班长的实际价值 | 默认触发条件下被调用 0 次，同预算杠杆搜索是平的。README 自己写明这是结果，不是漏接线。 | 中 | A | README.md 第 44–47 行；study_zero_call/ |
| 8.3.2 | 不依赖外部服务的 LLM 路径 | live 模式依赖 Nightshift 与 Zetaris；没有可本地部署的评估和回退配置。 | 低 | A | resilimes/config.py live 模式必需项 |

## 9. 平台工程：安全、持久化、部署

这一块是从演示走向生产的最大门槛。写接口没有鉴权，状态主要放在本地文件。

### 9.1 鉴权与审计

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 9.1.1 | 写接口鉴权 | /api/intents/confirm、/api/recover、/api/mdm/changes、/api/mdm/revert、/api/planning/recompute、/api/schedule-runs 都没有 Depends / 中间件鉴权。 | 高 | A | issue #149 OPEN；resilimes/api/*.py 无 auth |
| 9.1.2 | 审计里的操作人可伪造 | actor 是请求体里自填的字符串，默认 planner。审计记录有，但身份不可信。 | 高 | A | api/mdm_api.py ChangeBody.actor；api/planning_api.py RecomputeBody.actor |
| 9.1.3 | 角色与权限 | 计划员、班长、查看者的分级，以及覆盖、回退、导入的权限。 | 高 | B | 商用 MES / APS 通用要求 |
| 9.1.4 | SSO / 企业身份 | OIDC、SAML、AD 集成。 | 中 | B | 企业部署通用要求 |

### 9.2 持久化

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 9.2.1 | 数据库 | 排程运行存 JSON 文件夹（schedule_store.py），主数据版本存 JSON，投片重算存目录；Redis 只在可选时做锁。没有关系型数据库。 | 高 | A | resilimes/schedule_store.py；mdm/history.py；api/planning_api.py release_dir；docker-compose.yml 只有 redis |
| 9.2.2 | 备份、保留与迁移 | 文件目录的备份策略、保留期限、schema 迁移。 | 中 | B | 生产运维通用要求 |
| 9.2.3 | 多用户并发一致性 | 排程运行有 flock；主数据版本日志没有锁。 | 中 | A | schedule_store.py 有锁；mdm/history.py 无 |

### 9.3 部署与运维

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 9.3.1 | 生产 profile | demo 与 production 配置分离：鉴权、审计、日志级别、资源上限。 | 高 | A | issue #149「demo 模式保持现有体验」 |
| 9.3.2 | 健康检查与指标 | 只有 /api/health。没有 Prometheus 指标、追踪、告警规则。 | 中 | A | api/app.py 路由表 |
| 9.3.3 | 容器与编排 | 只有单容器 Dockerfile（默认 mock 模式）和一个 redis 的 compose。没有 Helm、多副本、滚动升级。 | 中 | A | Dockerfile；docker-compose.yml |
| 9.3.4 | 多厂 / 多租户 | fab 是进程级设置（settings.fab），不是请求级租户。 | 中 | A | api/app.py _guard_fab / settings.fab |
| 9.3.5 | 大规模压测 | 最大已测规模是 SMT2020 的 1,313 台设备 / 2,156 个 lot 和 1,000 lot 的合成厂。真实 fab 的 WIP 更大、事件频率更高。 | 中 | B | README；docs/SCALE_APPENDIX.md |

### 9.4 接口治理

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 9.4.1 | API 版本与契约测试 | /api/* 没有版本前缀；timeline/v1、cases/v1 是载荷里的版本号，不是路由版本。 | 低 | A | api/app.py 路由表 |
| 9.4.2 | 秘密管理与审计日志留存 | 密钥靠环境变量；尚无专门的密钥库与访问记录。 | 低 | B | resilimes/config.py |

## 10. 产品化、文档与试点

仓库来自黑客松，文档量很大，但面向使用者的材料还是空白。

### 10.1 文档与上手

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 10.1.1 | 使用手册与上手流程 | 按角色（计划员、班长、IE）写操作手册、术语表和排障指南。现有文档多是设计、预注册和评审。 | 中 | B | docs/ 目录主要是设计与研究 |
| 10.1.2 | 文档与代码漂移 | PRODUCT_ARCHITECTURE.md 仍写测试 632 个、app.js 3,533 行；实际测试与结构已变。 | 低 | A | docs/PRODUCT_ARCHITECTURE.md §5；issue #135 评议 |
| 10.1.3 | 产品叙事与比赛遗留 | README 与 docs 里仍有大量 hackathon、提交清单、视频脚本。 | 低 | A | docs/hackathon、SUBMISSION_CHECKLIST.md、DEMO_VIDEO_SCRIPT.md |

### 10.2 试点与验收

| 编号 | 小项目 | 说明 | 优先级 | 类别 | 依据 |
|---|---|---|---|---|---|
| 10.2.1 | 试点方案与成功标准 | 选一个瓶颈区域，定义基线、对照期、验收 KPI 和退出条件。 | 高 | B | PRODUCT_ARCHITECTURE.md §1「有试点方再把 P3 做成服务」 |
| 10.2.2 | 客户数据保密与合规 | 实厂数据的脱敏、传输、保存、出境约束。 | 中 | B | 半导体客户通用要求 |
| 10.2.3 | 商用定位与边界 | 与 SAP PP/DS、IBP、现有 MES 厂商的分工，对外怎么讲。 | 中 | A | PRODUCT_ARCHITECTURE.md §8；issue #176 |

## 核对边界

- 已读 README、docs/ 主要文档、issue #116 #135 #138 #146–#149 #170 #176 #177 #181、api/ 路由、mdm、priority、planning、CI 与 Dockerfile。核对时当前没有未合并的 PR。个别条目写明「未逐项核实」。
- README 的 71 次 Q-time 违规等数字是文档写的，issue #138 要求按当前代码复核后才能当现状用。
- 本文件只记录缺口，不改任何代码或测试。
