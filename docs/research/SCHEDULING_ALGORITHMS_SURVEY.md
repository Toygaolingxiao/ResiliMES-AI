# 主流排程与制造计划软件用什么算法

> **状态（2026-12-15 加注）**：本文是 2026-12-12 的外部算法/产品调研，文末建议是方向而非实现状态；本项目当前契约与约束语义见 `docs/specs/scheduling/`（PR #215，单一 `scheduling.io/v2`）与 `docs/design/CONSTRAINT_SEMANTICS.md`（#208），实现缺口以 Issue #211 为准。

- 日期：2026-12-12
- 交互版（Page）：[主流排程与制造计划软件的算法调研](https://cursor.com/canvas/store-3e67b1b8-cb15-40ec-9935-75f115a7f51c/cf9b646f-b7b9-49ee-982f-77c4afcb300a)
- 范围：按厂商逐个核对公开资料，说明计划、详细排程、实时派工三层各用什么算法，哪些确认、哪些只是推断，以及对 ResiliMES-AI 的取舍建议。

> **结论**：公开资料里没有哪家靠单一“最优算法”。共同点是分层加混合：计划层以启发式加 LP/MILP 为主；详细排程层以“规则/启发式构造 + 局部搜索或元启发式”为主，CP 与 MILP 只在 Quintiq、SAP PP/DS Optimizer、Flexciton、Aspen EO 等少数产品里是核心；实时派工层几乎全是加权规则，再用仿真验证。半导体领域最新的做法是 Flexciton 式“分解 MILP + 启发式 + 约 5 分钟滚动闭环”，RL 仍在产品化早期。

## 目录

- 三层问题，三类算法
- 算法族：厂商实际怎么用
- 厂商对照表
- 半导体：Q-time、批处理与实测效果
- 2023–2026 趋势
- 确认与推断的边界
- 对 ResiliMES-AI 的启示
- 来源

## 三层问题，三类算法

先分层再谈算法，否则会把 Kinaxis 的并发计划和 Flexciton 的 fab 调度放在一起比。

| 层 | 时间尺度 | 决策 | 主流算法 | 代表产品 |
|---|---|---|---|---|
| 投片控制（lot release） | 天–周 | 何时、投多少、投什么进 fab | CONWIP/负荷控制、规则化投片；公开资料最少（Mönch 专著有专章，本次只读了派工章）[44] | 各 MES/APS 自带，未见独立产品资料 |
| 计划层：S&OP / 主计划 / 供应网络 | 月–周–日（桶） | 产能、物料、库存、分配、来源选择 | 无限→有限产能启发式；成本型 LP/MILP；优先级分配；并发计划；DDMRP 缓冲定位 | SAP IBP/SNP、Oracle ASCP、Kinaxis、o9、Blue Yonder |
| 详细排程（有限能力） | 小时–天–周 | 每道工序在哪台设备、何时开始、顺序如何 | 前向/后向装载 + 规则；TOC/DBR；CP；MILP 分解 + 滚动；GA/SA/禁忌/大邻域搜索 | Asprova、Preactor、Quintiq、PlanetTogether、Flexciton |
| 实时派工（dispatching） | 秒–分钟 | 设备空闲时，队列里先做哪批 lot；批设备何时开批 | 加权复合规则（CR、EDD、FIFO、SPT…）；批处理规则（MBS、NACH）；预约；规则 + 仿真验证 | Applied RTD、FabTime、Camstar |
| 仿真 / 数字孪生 | 离线 / 近实时 | 规则参数、排程方案的验证与调参 | 离散事件仿真；SMT2020 测试床 | AutoSched + Fusion、SMT2020、Siemens Erlangen |

## 算法族：厂商实际怎么用

| 算法族 | 一句话 | 已确认的使用者 | 优势 | 局限与 fab 适配 |
|---|---|---|---|---|
| 前向/后向装载（无限/有限能力） | 逐订单、逐工序往最早/最晚的空档放；有限能力时检查资源日历与约束 | Asprova [1]、Preactor [5]、FLEXSCHE [26]、Odoo [27]、Infor APS [25] | 快、透明、可复现；排序键（交期/优先级）直接可解释 | 先放谁决定结果，易陷局部最优；工序间最大间隔（Q-time）只能事后检查或靠回退 |
| 派工规则 / 加权复合规则 | 资源空闲时给候选打分取最高：EDD、CR、SPT、ATC、FIFO 及其加权和 | PlanetTogether Optimize Rule [24]、Applied RTD [37]、FabTime [40]、SK hynix 的 WSPD [46]、兰光 [31] | 毫秒级；每个因子可归因 | 视野局部；调权重是长期运营负担（SK hynix 论文以此为动机）[46] |
| TOC / DBR | 先找瓶颈（鼓），其余工序服从瓶颈（绳 + 缓冲） | Asprova TOC 参数与自研线性逻辑 [2][4]、兰光（理念）[31] | 与 fab 的光刻/批处理瓶颈天然契合 | 瓶颈会漂移；仍要底层规则 |
| 约束规划（CP） | 区间变量 + 不重叠/累积约束 + 搜索与大邻域搜索 | Quintiq [8][9]、SAP PP/DS Optimizer（遗传 + CP）[14]、D365 调度引擎（约束传播，第三方转述）[51]、光刻区 CP 研究 [47]；通用库 CP-SAT [53]、CP Optimizer [54][55] | 时间窗、换产、工序间时间滞后表达自然；秒到分钟级给可行解 | 全厂规模需分解/滚动；无对偶信息，难直接给“为什么” |
| MILP + 分解 / 滚动窗口 | 按瓶颈工具集分解成子问题，启发式暖启动，周期重算 | Flexciton [33][34][35][36]、Aspen EO [23]、SAP SNP（CPLEX）[14]、Kinaxis Gurobi [17][18]、o9 [20] | 有目标界；可全局权衡 | 全 fab 单模型不可解，必须分解；调参与建模成本高 |
| 元启发式（GA/SA/禁忌/ALNS/POA） | 随机或邻域搜索，不断改进可行解 | SAP PP/DS Optimizer [14]、永凯 [29]、Optessa [32]、Quintiq POA/模拟退火 [9][11]、用友 [28]、XPlanner [30] | 好加约束；任意时刻可停 | 无最优界；随机性使复现与解释更难 |
| 仿真 / 数字孪生 | 离散事件仿真评估规则与方案 | Applied AutoSched + Fusion [38]、PlanetTogether 的时钟推进 [24]、Siemens Erlangen [48]、SMT2020 [58] | 能评估随机性（故障、波动）；调参 | 建模成本；仿真到现实的差距 |
| MRP / DDMRP / LP 主计划 | 物料展开、缓冲定位、成本最小化 LP | SAP SNP/IBP [14][56]、Oracle ASCP [15]、DDMRP（Dynamics 365 有库存定位功能）[57] | 解决“生产什么、何时备料” | 不管工序级顺序，与 fab 派工不在同一层 |
| 强化学习 / 机器学习 | 学习派工策略或规则权重 | Applied（产品化）[39]、SK hynix（真实 fab 试验调权）[46]、Siemens（专利）[63] | 能优化长期全局 KPI | 综述指出学界与工业界差距明显：Sim2Real、可解释、实时、安全 [45] |
| LLM | 生成规则/调度；对话与代理 | 研究：[59][60]；厂商代理与助手：[19][49] | 自然语言入口、解释 | 本次未见任何 LLM 直接做生产级调度求解的证据 |

> “In practice, most optimizers are a combination of ‘true’ optimization and heuristics.”  
> —— Quintiq 2024 网络研讨，第 10 条来源

> “MLS is a heuristic (rule of thumb) and not an optimization engine. It is however, a greedy (myopic) algorithm.”  
> —— Kinaxis 博客，第 16 条来源

## 厂商对照表

置信度：确认 = 我打开的官方文档、论文或专利明确写了；部分确认 = 官方页面只证实类别，或只看到摘要；推断/未核实 = 第三方转述或我的推断。

### 通用详细排程 / APS

| 产品 | 层级 | 核心算法（公开资料能确认的） | 证据 | 置信度 |
|---|---|---|---|---|
| Asprova APS | 详细排程 | 前向/后向分配 + 派工规则决定分配顺序 + 加权资源评价；TOC/DBR 参数模板；自研 TOC 逻辑使重算时间随 job 数线性增长（细节不公开）；另有 Optimization 选项在不拖期前提下做换产最小化、同品聚合 | [1][2][3][4] | 确认 |
| FLEXSCHE | 详细排程 | 每个订单指定 F（前向）/B（后向）割付；规则是“调度方法”的有序组合，可前后向混用；有工序驱动派工方式 | [26] | 确认 |
| Siemens Opcenter APS（Preactor） | 详细排程 | 订单逐个顺序装载（按交期/优先级/排序键选单，工序前向、后向或双向放置）；标准规则：APS Forwards / Backwards / Parallel Loading / Preferred Sequence，支持多遍规则；工序间最大间隔等约束 | [5][6] | 确认 |
| DELMIA Quintiq | 计划 + 排程（定制建模） | Quill 语言 + 数学规划、约束规划、自研 POA（大邻域搜索）、图规划；构造启发式 + 局部搜索 + 算法组合；2011 年资料列有模拟退火；自称“多数优化器是真优化与启发式的组合” | [8][9][10][11] | 确认 |
| DELMIA Ortems | 详细排程 / 主计划 | 有限能力优化引擎，宣称元启发式与 KPI 驱动；具体算法未见公开技术文档 | [65] | 部分确认 |
| PlanetTogether（AVEVA） | 详细排程 | 每个资源一条 Optimize Rule，在模拟时钟推进中从“已就绪”工序里挑加权得分最高者，全程遵守约束；可建 What-If 场景 | [24] | 确认 |
| Optessa | 序列优化 | 专利描述遗传算法（种群、交叉、变异、增量约束评估）；产品内现用算法占比未知 | [32] | 部分确认 |
| Infor CSI APS / Factory Track | 计划 + 排程 | APS：按需求拉式计划，带时间栅栏的多遍规划（失败后换遍次）；Factory Track 的“有限能力事件模拟 + 规则”仅来自摘要 | [25] | 部分确认 |
| AspenTech Plant Scheduler（EA/EO） | 流程工业排程 | 先用启发式得到可行排程；EO 版本用 MILP（全局或子问题）优化顺序、换产、批量 | [23] | 确认 |
| Odoo MRP | 轻量排产 | 对每个工单前向找最早可用时段，在主/备工作中心间取最早完成者；不是全局优化 | [27] | 部分确认 |
| Microsoft Dynamics 365 SCM | 资源调度 | 调度引擎被第三方描述为约束求解器（工序转变量，约束传播）；Planning Optimization 是外置主计划服务；官方算法细节未核实 | [51] | 推断/未核实 |

### ERP 与供应链计划

| 产品 | 层级 | 核心算法（公开资料能确认的） | 证据 | 置信度 |
|---|---|---|---|---|
| SAP PP/DS 启发式 | 计划 + 详细排程 | 无限产能 MRP 类启发式（如 SAP_PP_002）、详细排程启发式；PP/DS 策略可配置，也可自定义扩展 | [12][14] | 确认 |
| SAP PP/DS Optimizer | 详细排程 | SAP 2005 资料：遗传算法 + 约束规划；在无限 MRP 之后做有限排程，目标含延迟、makespan、换产、资源选择；现行版本细节未核实 | [13][14] | 确认 |
| SAP SNP Optimizer / IBP 时间序列优化 | 供应网络 / 主计划 | APO 时期：（混合整数）线性规划（CPLEX）；IBP 的时间序列供应优化为成本型 MILP，另有无限/有限启发式（仅见 SAP Learning 摘要） | [14][56] | 部分确认 |
| Oracle ASCP | 主计划 / 供应 | 约束启发式计划阶段 + 基于线性规划的优化阶段；优化目标可为库存周转、利润、准时交付 | [15] | 确认 |
| Kinaxis Maestro / RapidResponse | 并发计划 | 优先级驱动的启发式分配；MLS 多级 BOM 搜索官方自称“启发式、贪心、不是优化引擎”；近年加入 Gurobi 的 Advanced Solver Studio；MILP 前用 LP 松弛 + 约减启发式（并用 AlphaEvolve 改进） | [16][17][18][67] | 确认 |
| o9 Solutions | 主计划 / IBP | 启发式 SCS + Python 版 LP 求解器 LPS；支持 Gurobi、NVIDIA cuOpt；公开基准：3015 万变量 LP 在 B200 上 57.4 秒，约比 CPU 基线快 10 倍 | [20][21] | 确认 |
| Blue Yonder Factory Planner | 主生产 + 有限排程 | CAO（约束锚定优化）：先出无限产能计划，再围绕锚点资源前/后向规划得到有限产能计划，属启发式优化；内部细节不公开 | [22] | 确认 |

### 中国厂商

| 产品 | 层级 | 核心算法（公开资料能确认的） | 证据 | 置信度 |
|---|---|---|---|---|
| 永凯 APS | 排程 | 启发式规则 + TOC + 遗传算法；专利陈述中的遗传算法以工序编码，可行与不可行解各设精英池 | [29] | 确认 |
| 兰光 APS | 排程 | 可任意组合的启发式优先级规则（交期、优先级、加工时间…），生成多方案按指标择优；正排/倒排/瓶颈三种方式；人工锁定与拖拽 | [31] | 确认 |
| 用友 BIP 能力计划 | 有限能力排产 | 宣称支持禁忌搜索、自适应大邻域搜索和约束规则求解器；文章为营销体，无细节 | [28] | 部分确认 |
| XPlanner Core（易普优） | 排程引擎 | 官网列出：SPT/EDD 等启发式规则、LP/IP/分支定界、遗传/蚁群/禁忌，称混合 CP/MIP 与秒级滚动重排；性能数字为厂商宣称 | [30] | 部分确认 |
| 鼎捷 APS | 排程 | 官方文章只说“融合约束理论与智能算法”；“MIP + TOC”仅见第三方转述 | [66] | 推断/未核实 |

### 半导体专用

| 产品 | 层级 | 核心算法（公开资料能确认的） | 证据 | 置信度 |
|---|---|---|---|---|
| Applied SmartFactory RTD | 实时派工 | 基于规则的派工（图标式规则开发环境），分全局规则（交期、线平衡）与局部规则（区域吞吐） | [37][38] | 确认 |
| Applied AutoSched AP + Fusion | 仿真 / 预测 | 离散事件仿真；Fusion 让生产环境里的同一套 RTD 规则在 AutoSched 仿真里运行，用于安全验证与调参；AutoSched 内部为任务选择规则（来自摘要） | [38] | 部分确认 |
| Applied Activity Manager + RL | 事件驱动 + RL 产品化 | WSC 2025 论文：RL 经 Activity Manager/Formatter 连接 MES 与 AutoSched，在仿真中分布式训练，检测分布漂移后重训，用 GNN 处理可变输入，奖励权重可调以平衡 KPI | [39] | 确认 |
| Flexciton | 工具集/全局排程 | 混合 MILP + 启发式 + 分解；Seagate 光刻区约 5 分钟一次闭环，MES 取数、结果推送给派工系统；约束含 timelink、reticle、批处理、换产 | [33][34][35][36] | 确认 |
| INFICON FabTime Dispatch | 派工清单 + 预约 | 按 Priority-FIFO、临界比（CR）或自定义因子组合排序；下游设备“预约”机制，文章明确指出预约不保证按时到达 | [40][41] | 确认 |
| INFICON Factory Scheduler | 调度 | 宣称启发式、线性规划与智能搜索；未见技术文档 | [52] | 推断/未核实 |
| Siemens Opcenter Execution Semiconductor（Camstar） | MES 派工 + 排程 | 事件驱动规则派工（排队时间、优先级、设备资质）；排程靠与 Preactor 集成，结果回写生成派工队列；2504 版加入剩余处理时间用于 CR | [7][64][68] | 部分确认 |
| Critical Manufacturing MES | MES + APS | 文档区分：派工=局部优化，排程=多步多资源序列；算法未披露 | [50] | 部分确认 |
| PDF Solutions | 数据分析 | 资料显示 Exensio 是分析平台，用数据支持派工决策，并非排程求解引擎 | [69] | 部分确认 |

## 半导体：Q-time、批处理与实测效果

Q-time（CQT）的处理方式大致分六类，代价各不相同：

| 方法 | 机制 | 代价与证据 |
|---|---|---|
| 预约（reservation） | 只有下游所需工具都空闲才放行 lot 进 CQT 段 | 能保证不违规，但昂贵设备产能被白白占用 [42] |
| Kanban 式入口限量 | CQT 段内在制 lot 数达到阈值就在入口步骤停放 | 阈值难设：过低浪费产能，过高仍违规 [42] |
| CQT 感知派工：QTCR / QTS | QTCR 是临界比式指数：以剩余 CQT 松弛对剩余处理时间的比值排序；QTS 取到下一步松弛最小者 | SMT2020 数据集 2 上，违规可明显减少，周期与吞吐只小幅变差；与入口限量组合效果最好 [42] |
| 下游派工清单预约 | 上游开工时在下游设备的派工清单预留位置（FabTime） | 不保证到达；多下游设备、PM 恢复时间不确定都会破坏 [41] |
| 全局排程把 timelink 当约束/目标 | Flexciton：MILP + 局部改进，目标含批成本、排队时间与 timelink 违规数；指出排队常堆在 timelink 起点之前 | 需要全局视角（上下游工具集同时排）[35] |
| 滚动窗口 CP | 每隔固定间隔重解静态确定问题，只执行一段；CP 模型 + 缓冲时间 | 光刻区仿真中，两种 CP 模型的吞吐与拖期都优于现行做法和多种派工启发式；缓冲时间在随机环境下更稳 [47] |

批设备方面，最小批量规则（MBS）在队列达到阈值才开批；下一到达控制（NACH）比较“现在开批”与“等下一批 lot”。前瞻规则在中低负荷下通常优于 MBS，队列饱和时优势缩小 [62]。

| 场景 | 公开数字 | 出处与注意 |
|---|---|---|
| Flexciton × Seagate（离线基准，9 个历史数据集，计量工具集，对比其 SimModel） | 高优先级晶圆周期时间降 43% 以上；总周期时间降约 9%；吞吐升 7% | 论文 [36]；离线对比，非在线结果 |
| Flexciton × Seagate（光刻工具集，在线运行超过一年，首批结果） | lot moves 增 9.4%；lot 排队时间降 4.3%；reticle 移动降 5.3% | 论文 [33]；作者即厂商 |
| Applied RTD（厂商页面） | 年利润增 300–1200 万美元；工具利用率提 10%；操作员遵从度 99% | 厂商营销数字 [37]，无独立核实 |

## 2023–2026 趋势

| 趋势 | 已看到的事实 | 来源 |
|---|---|---|
| 求解器即服务 / GPU | Kinaxis 把 Gurobi 做成 Solver Studio 供客户自建优化；o9 公布与 NVIDIA cuOpt 的基准，大规模 LP 约 10 倍加速（厂商基准） | [17][21] |
| 用 AI 改进经典启发式 | Kinaxis 用 AlphaEvolve 演化 MILP 约减启发式：变量剔除规则从固定阈值变为按得分排序的自适应选择，在一个测试实例上运行时间与求解工作量更低（单实例） | [18] |
| LLM 助手与智能体 | Kinaxis Maestro Agents（2025-10-17）在计划环境里给出建议并声称“展示每个动作为何被推荐”，带人在回路护栏；SAP 称 Joule 将能解释 IBP 供应计划结果；o9 与 Blue Yonder 也有 2025 年发布（只读了公告标题与摘要） | [19][49][70][71] |
| 确定性调度 + 数字孪生验证 | Siemens Erlangen：保留 Opcenter 的确定性调度，AI 代理提出方案，在工厂数字孪生里验证后才执行 | [48] |
| RL 产品化与差距 | Applied 公开了 RL 产品化的工程要素；SK hynix 把 RL 用于调派工规则权重；2025 综述认为学界与工业界差距明显 | [39][46][45] |
| LLM 直接做调度（研究） | 有微调 LLM 直接输出作业车间调度、以及 LLM + 进化生成派工规则的论文；本次未见生产部署证据 | [59][60] |
| 可解释性 | 研究方向是把调度决策关联到交期、换产、缓冲等业务因素，而非暴露模型内部；Quintiq 2024 资料同时列出“用 ML 解释排程延迟、用 LLM 解释计划结果” | [61][10] |

## 确认与推断的边界

- 各厂商“核心算法”多出自宣传页或会议资料，只有论文、专利与产品手册才算较硬证据；表中已分档。
- 没看到任何公开资料披露 Applied RTD、Camstar、Critical Manufacturing 的内部评分公式，也没看到 TSMC、三星的内部调度实现。
- Opcenter APS（Preactor）新版是否加入求解器，我只核对了 17.01 版手册和 Siemens 产品页，未核实。
- CP-SAT 与 CP Optimizer 谁更强，我只看到来自竞品厂商的基准摘要，未打开原表，不下结论；建议用你自己的 Q-time 数据实测。
- Odoo、Dynamics 365、INFICON Factory Scheduler、鼎捷的细节主要来自第三方或搜索摘要，已标注。
- 厂商性能与收益数字（Applied、o9、XPlanner 等）都是自述，未经独立核实。

## 对 ResiliMES-AI 的启示

以下建议基于项目背景（派工、Q-time、甘特、explain、种子 KPI 回归），撰写时没有读代码，所以是方向而非改造清单。

| 方案 | 适配度 | 理由 |
|---|---|---|
| 规则派工 + Q-time 因子（QTCR/QTS）+ 入口准入 | 高 | 现有底座的自然延伸；每个因子可归因，利于 explain；可在 SMT2020 CQT 设置上对照 [42][58] |
| 瓶颈工具集滚动优化（CP-SAT 或同类） | 高（作可选模式） | 与 Flexciton/Seagate 及光刻区 CP 研究同构 [33][47]；需保持默认路径 KPI 不变 |
| 批处理规则 MBS / NACH | 高 | 炉管/湿法台常用，实现小，前瞻规则在中低负荷下优于 MBS [62] |
| 全 fab 单一 MILP | 低 | Flexciton 也必须分解成子问题 [34] |
| GA 等元启发式作主引擎 | 中低 | 能用但难复现、难解释，与 explain 目标冲突（推断） |
| 端到端 RL 派工 | 低（现阶段） | 综述显示部署门槛高 [45]；更务实的是用仿真离线调规则权重 [46] |
| LLM 直接排程 | 低 | 无生产证据；适合做解释与 what-if 入口 [19] |

### 建议的分层结构

- 投片控制（P1）：规则/重算，默认路径不变 → 规则派工 + Q-time 因子
- 瓶颈滚动优化器（可选模式；6–12 小时窗口）→ 以“推荐队列”交给规则派工
- 规则派工 + Q-time 因子（QTCR、QTS、入口准入）→ explain / 证据
- 瓶颈滚动优化器 → 通过“反事实重解”进入 explain / 证据
- 仿真验证（SMT2020、种子 1/2 回归）→ 虚线校验瓶颈滚动优化器与规则派工
- explain / 证据：记录、观测归因、不明

### 建议步骤

1. **先把 Q-time 变成派工的一等公民**：加入 QTCR（剩余松弛对剩余处理时间）与 QTS 因子，并在 CQT 段入口做按设备组可调的在制数上限；避免纯预约，因为它浪费产能 [42]。每次选择都能写成“该 lot QTCR 最小所以排第一”。
2. **把瓶颈局部优化做成可选模式**：只对光刻或炉管这类瓶颈工具集，在 6–12 小时窗口内滚动重解，约 5 分钟刷新，结果以推荐派工队列回写，不替代派工层 [33][34][47]。默认关闭，保证默认路径 KPI 与种子回归不变。求解器可先用 OR-Tools CP-SAT：区间变量表达时间滞后，Q-time 做成“软罚项 + 硬上限”两层（这是我的建模建议，不是某厂商做法）。
3. **批设备默认用 MBS 与 NACH 一族规则**：实现小、可解释；批组成留给优化器模式 [62]。
4. **解释层区分“规则打分”和“求解器决策”**：规则派工天然是因子分解；求解器的结论不要伪装成原因，应通过反事实重解（去掉某 lot 或某约束后重解）得到，标为观测归因，不能标为记录。Quintiq 的实践同样强调不要让优化器成黑箱，并逐案分析不理解的决策 [10]。
5. **评测方式学 Quintiq 的基准法**：用加权总 KPI 作裁判，以规则计划或人工计划为基线；公共对照用 SMT2020 的 CQT 设置 [10][42][58]。
6. **RL 与 LLM 的位置**：RL 先走 SK hynix 路线：仿真里离线调规则权重，不做端到端策略 [46]；上线前要有漂移检测与回退 [39][45]。LLM 只做解释、问答与 what-if 入口，和 Kinaxis、SAP 的方向一致 [19][49]。

> **本轮没覆盖到的**：投片控制层的公开资料最少，本次只读了 Mönch 专著的派工章；如果 P1 要做真正的投片优化，需要单独再查一轮（CONWIP、负荷控制、Flexciton 的投片层）。

## 来源

表中方括号数字对应这里的序号。

1. [Asprova Lesson 10：分配方向与派工规则](https://lib.asprova.com/en/component/content/article/12665-begginerslesson10.html?Itemid=283&catid=58)（lib.asprova.com）
2. [Asprova：超高速 TOC 排程逻辑](https://lib.asprova.com/en/library/profits/398-toc-scheduling-logic.html)（lib.asprova.com）
3. [Asprova：Optimization 选项](https://www.asprova.com/en/asprova/option/optimization.html)（asprova.com）
4. [Asprova Pocket Manual 15：TOC 与 Asprova](https://www.asprova.com/en/wp-content/en/asprova/pdf/PocketManual%2015%20TOC%20and%20Asprova.pdf)（asprova.com）
5. [Preactor 17.01 User Guide（Sequencer、标准规则）](https://docs.ufpr.br/~agnelo.vieira/Preactor/Preactor_Versao17_01_UserGuide.pdf)（docs.ufpr.br（Siemens 手册转载））
6. [Siemens Opcenter Advanced Scheduling 产品页](https://www.siemens.com/en-us/products/opcenter/advanced-planning-scheduling-aps/advanced-scheduling-software/)（siemens.com）
7. [Camstar Scheduling（与 Preactor 集成）](https://blogs.sw.siemens.com/opcenter/product-highlights-camstar-scheduling/)（blogs.sw.siemens.com）
8. [DELMIA Quintiq Optimized Planning](https://www.3ds.com/products/delmia/quintiq/optimized-planning)（3ds.com）
9. [Quintiq：5 signs of superior optimization（算法套件）](https://p1-cms-assets.imgix.net/files/base/keller/all/document/2018/07/scb.Quintiq_Briefing-Superior-Profit-Boosting-Optimization-EN.pdf)（Quintiq briefing PDF）
10. [Quintiq 2024 网络研讨：Unleash the Full Potential of the Optimizer](https://events.3ds.com/sites/default/files/unleash-full-potential-delmia-quintiq-optimizer-presentation.pdf)（events.3ds.com，2024-09-26）
11. [Quintiq 优化方法（A4CP 暑期学校 2011）](https://school.a4cp.org/summer2011/slides/Nightcap%20Presentation%20Quintiq.pdf)（school.a4cp.org）
12. [SAP Help：PP/DS Heuristics](https://help.sap.com/doc/saphelp_scm700_ehp02/7.0.2/en-US/46/7f3051ea67fa50e10000000a441470/content.htm?no_cache=true)（help.sap.com）
13. [SAP Help：PP/DS Optimization](https://help.sap.com/doc/saphelp_scm700_ehp02/7.0.2/en-US/4c/4e59e1eb096ad8e10000000a42189c/content.htm?no_cache=true)（help.sap.com）
14. [SAP（Sürie）：Optimization in Supply Chain Planning](https://www.sintef.no/globalassets/project/smartlog/seminarer/2005/supply-chain-optimization/sap.pdf)（sintef.no（SAP 2005 演示），2005）
15. [Oracle ASCP Implementation and User's Guide（Planning Modes）](https://docs.oracle.com/cd/E26401_01/doc.122/e48756/T309464T309471.htm)（docs.oracle.com）
16. [Kinaxis 博客：Multi-level search（MLS）](https://www.kinaxis.com/en/blog/motivation-multi-level-search-and-why-you-should-use-it)（kinaxis.com，2022-10-21）
17. [Kinaxis Maestro Solver Studio（Gurobi）](https://www.kinaxis.com/en/maestro-solver-studio)（kinaxis.com）
18. [Kinaxis 博客：用 AlphaEvolve 改进 MILP 约减启发式](https://www.kinaxis.com/en/blog/how-kinaxis-using-ai-build-better-supply-chain-software)（kinaxis.com）
19. [Kinaxis 发布 Maestro Agents](https://investors.kinaxis.com/news-releases/news-release-details/2025/Kinaxis-Accelerates-Agentic-Era-for-Supply-Chain-Orchestration-with-the-Launch-of-Maestro-Agents/default.aspx)（investors.kinaxis.com，2025-10-17）
20. [o9 Linear Programming Solver（LPS）与 SCS](https://o9solutions.com/academy/lps)（o9solutions.com）
21. [o9：GPU/cuOpt 供应链优化基准](https://o9solutions.com/articles/gpu-accelerated-supply-chain-optimization-nvidia)（o9solutions.com，2026-07-24）
22. [Blue Yonder Factory Planner（CAO）](https://edge.sitecorecloud.io/blueyonderie8e6-corporateefb0-prod6ccb-be06/media/project/blueyonder/corporate/files/resources/factory-planner.pdf)（blueyonder.com 资料）
23. [AspenTech：Aspen Plant Scheduler Family 手册](https://www.aspentech.com/-/media/aspentech/home/resources/brochure/pdfs/fy17/q4/11-7805-bro-aspen_plant_scheduler_family.pdf?sc_lang=en)（aspentech.com）
24. [PlanetTogether：Overview of Constraints and Scheduling Algorithms](https://cdn2.hubspot.net/hub/332602/file-2528175206-pdf/Overview-of-Constraints-and-Scheduling-Algorithms-in-PlanetTogether.pdf?t=)（PlanetTogether 白皮书）
25. [Infor CloudSuite Industrial APS Concepts Guide](https://docs.infor.com/csi/9.00.x/en-us/useradminlist/APSConcepts_42892.pdf)（docs.infor.com）
26. [FLEXSCHE：Scheduling](https://en.flexsche.com/product/gp/scheduling.html)（en.flexsche.com）
27. [Odoo 源码：mrp_workorder.py（Plan 按工单前向找空档）](https://github.com/odoo/odoo/blob/f399f99d/addons/mrp/models/mrp_workorder.py)（github.com/odoo/odoo）
28. [用友 BIP 超级版能力计划：有限能力排产](https://www.yonyou.com/subject/yonbip/news/5971)（yonyou.com）
29. [永凯 APS：遗传算法专利意见陈述书](https://www.yukontek.com/Other/NewsDetail/1/100000159.html)（yukontek.com，2012-08-09）
30. [XPlanner Core 约束求解算法基座](https://xplanner.ai/product-core.html)（xplanner.ai）
31. [兰光 APS：智能排产](https://www.lgcx.com/index.php?a=show&c=index&catid=26&id=105&m=content)（lgcx.com）
32. [Optessa 专利 US8509925B2（遗传算法排序）](https://patents.google.com/patent/US8509925B2/en)（patents.google.com）
33. [Flexciton/Seagate：光刻区部署 AI 调度器（WSC 2022）](https://informs-sim.org/wsc22papers/353.pdf)（informs-sim.org，2022）
34. [Flexciton 白皮书：Superior Scheduling](https://3890323.fs1.hubspotusercontent-na1.net/hubfs/3890323/New%20Site%20Resources/FXN_Flexciton_White_Paper_2022.pdf)（Flexciton，2022）
35. [Flexciton：带 timelink 的并行批调度（WSC 2021）](https://www.informs-sim.org/wsc21papers/149.pdf)（informs-sim.org，2021）
36. [Flexciton/Seagate：晶圆厂高级排程（WSC 2020）](https://informs-sim.org/wsc20papers/206.pdf)（informs-sim.org，2020）
37. [Applied SmartFactory RTD](https://appliedsmartfactory.com/productivity-solutions/rtd/)（appliedsmartfactory.com）
38. [Applied：用仿真整合派工与排程（Fusion）](https://appliedsmartfactory.com/semiconductor-blog/scheduling/dispatching-scheduling-algorithms-impact/)（appliedsmartfactory.com）
39. [Applied：Productization of RL in Semiconductor Manufacturing（WSC 2025）](https://www.informs-sim.org/wsc25papers/micsea105.pdf)（informs-sim.org，2025）
40. [INFICON FabTime Dispatch](https://www.inficon.com/en/products/intelligent-manufacturing-systems/fabtime-dispatch)（inficon.com）
41. [INFICON：Managing Time Constraints between Process Steps](https://www.inficon.com/cn/%E6%96%B0%E9%97%BB/managing-time-constraints-between-process-steps-in-wafer-fabs)（inficon.com）
42. [Integrating Critical Queue Time Constraints（CQT 派工，WSC 2020）](https://informs-sim.org/wsc20papers/194.pdf)（informs-sim.org，2020）
43. [Mönch 等：半导体制造调度综述（J. Scheduling 2011）](https://doi.org/10.1007/s10951-010-0222-9)（Springer，2011）
44. [Mönch/Fowler/Mason：Dispatching Approaches（专著第 4 章）](https://cse.tongji.edu.cn/_upload/article/files/57/2b/a419b6c140d3b3798e72b2ef601c/29eecbb6-fe5f-4635-a38c-b86c7aab5e66.pdf)（Springer（同济镜像））
45. [Stöckermann 等：半导体 RL 派工的验证与部署综述](https://www.tandfonline.com/doi/full/10.1080/21693277.2025.2582472)（Taylor & Francis，2025-11）
46. [SK hynix：基于仿真的 RL 优化派工规则（WSC 2022）](https://informs-sim.org/wsc22papers/169.pdf)（informs-sim.org，2022）
47. [Deenen 等：光刻区 CP + 滚动窗口调度](https://doi.org/10.1007/s10696-026-09666-5)（Flexible Services and Manufacturing J.，2026-05）
48. [Manufacturing Today：Siemens Erlangen 的确定性调度 + 数字孪生验证](https://manufacturing-today.com/tech-brief/industrial-ai-deterministic-factory/)（manufacturing-today.com，2026）
49. [SAP Sapphire 2025：Joule 与供应链 AI](https://news.sap.com/2025/05/ai-powered-innovations-network-centric-supply-chain-management/)（news.sap.com，2025-05）
50. [Critical Manufacturing：Advanced Planning & Scheduling 文档](https://help.criticalmanufacturing.com/12.0/tutorials/modules/advanced-planning-and-scheduling/)（help.criticalmanufacturing.com）
51. [Logan Consulting：D365 SCM 调度引擎（约束传播）](https://www.loganconsulting.com/blog/use-dynamics-365-supply-chain-management-to-improve-scheduling-engine-performance/)（loganconsulting.com（第三方））
52. [INFICON：Factory Scheduler](https://www.inficon.com/en/news/factory-scheduler-for-backend-manufacturing)（inficon.com）
53. [OR-Tools：CP-SAT Solver 文档](https://developers.google.com/optimization/cp/cp_solver)（developers.google.com）
54. [Laborie 等：IBM ILOG CP Optimizer for scheduling（Constraints 2018）](https://doi.org/10.1007/s10601-018-9281-x)（Springer，2018）
55. [IBM：CP Optimizer FailureDirectedSearch 参数](https://www.ibm.com/docs/en/icos/22.2.0?topic=fields-failuredirectedsearch-field)（ibm.com/docs）
56. [SAP Learning：IBP 时间序列供应计划（算法）](https://learning.sap.com/courses/discovering-sap-ibp-harmonized-planning-area/overview-of-time-series-supply-planning-with-hpa)（learning.sap.com）
57. [Microsoft Learn：DDMRP 库存定位](https://learn.microsoft.com/en-us/dynamics365/supply-chain/master-planning/planning-optimization/ddmrp-inventory-positioning)（learn.microsoft.com）
58. [SMT2020：半导体制造测试床](https://doi.org/10.1109/tsm.2020.3001933)（IEEE TSM，2020）
59. [LLMs can Schedule（arXiv 2408.06993）](https://arxiv.org/pdf/2408.06993)（arxiv.org）
60. [SeEvo：LLM + 进化生成动态作业车间派工规则](https://doi.org/10.1109/tfuzz.2025.3650586)（IEEE TFS，2025）
61. [Demystifying RL in Production Scheduling via XAI](https://arxiv.org/html/2408.09841)（arxiv.org）
62. [批处理前瞻策略综述（WSC 2000）](https://informs-sim.org/wsc00papers/187.PDF)（informs-sim.org，2000）
63. [Siemens 专利 EP4268026：RL 代理控制制造排程](https://data.epo.org/publication-server/rest/v1.2/patents/EP4268026NWB1/document.html)（data.epo.org）
64. [Opcenter Execution Semiconductor 2504 新特性](https://blogs.sw.siemens.com/opcenter/whats-new-in-opcenter-execution-semiconductor-2504/)（blogs.sw.siemens.com，2025）
65. [DELMIA Ortems Production Scheduler](https://www.3ds.com/products/delmia/ortems/production-scheduler)（3ds.com）
66. [鼎捷：APS 模块集成能力解析（营销文章）](https://www.digiwin.com/p/14489.html)（digiwin.com，2026-05-12）
67. [Kinaxis：Supply chain optimization（优化+启发式+AI）](https://www.kinaxis.com/en/supply-chain-optimization)（kinaxis.com）
68. [Siemens Opcenter Execution Semiconductor 产品页](https://www.siemens.com/en-us/products/opcenter/execution/semiconductor/)（siemens.com）
69. [PDF Solutions：Sapience Manufacturing Hub 概览](https://www.pdf.com/wp-content/uploads/2025/03/PDF_Sapience-Manufacturing-Hub_Overview_External-Short-vF.pdf)（pdf.com）
70. [o9：首个 GenAI 试点进入生产](https://o9solutions.com/news/o9-announces-that-the-first-of-its-genai-pilot-programs-is-now-in-production-with-a-leading-client)（o9solutions.com）
71. [Blue Yonder ICON 2025：AI Agents 与知识图谱](https://www.businesswire.com/news/home/20250505924588/en/Blue-Yonder-Transforms-Supply-Chain-Management-With-New-AI-Agents-and-Supply-Chain-Knowledge-Graph-at-ICON-2025)（businesswire.com，2025-05）
