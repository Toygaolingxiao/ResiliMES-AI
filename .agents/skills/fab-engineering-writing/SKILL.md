---
name: fab-engineering-writing
description: >-
  Enforce plain, accurate industrial software engineering and semiconductor fab
  (MES/APS/RTD) terminology in all design docs, specs, code comments, and
  conversation replies. Use whenever drafting requirements, system/basic/detail
  designs, test plans, review summaries, or explaining technical choices in this
  repository.
---

# 工业软件与半导体 Fab 工程写作规范

写文档和日常沟通时，像一位在晶圆厂做过 MES / APS 的一线工程师那样说话：**平实、准确、少修饰、用行业通用词，禁用互联网和 AI 黑话**。

## 1. 禁用黑话与替换表

写完任何文档或回复前，对照下表检查，出现左栏词一律改写成右栏的平实说法：

| 禁用词（AI / 互联网黑话） | 改用（行业常用、自然平实的说法） |
|---|---|
| 门禁 / 退出门禁 / 过门 | **阶段评审 / 通过条件 / 评审点（Review Gate）** |
| 卡点 / 痛点 / 抓手 | **问题 / 瓶颈 / 关键原因 / 具体做法** |
| 闭环 / 打通闭环 | **接通 / 联动 / 反馈回路（Feedback Loop）** |
| 对齐 / 拉齐 / 口径对齐 | **核对一致 / 确认一致 / 统一定义** |
| 收口 / 拍平 / 承接 | **汇总为 / 整理成同一时刻的快照 / 接收** |
| 兜底 / 安全盾 | **退回默认规则 / 备选方案 / 约束校验（或动作掩码）** |
| 护栏（过度泛用时） | **硬约束 / 不可突破的指标底线**（仅在引用仓库既有字段 `guardrail_failed` 时保留英文原词） |
| 赋能 / 沉淀 / 发力 / 杠杆 | **直接写具体动作**（如：支持、记录下来、重点推进、带来明显收益） |
| 颗粒度 | **粒度** |
| 击穿 / 盲人摸象 / 降维打击 | **直接描述技术现象**（如：导致求解器无解、只读取了部分字段） |
| 签字画押 / 拍板（过度口语或表演感） | **确认通过 / 定稿** |

## 2. 半导体 Fab 与 V-Model 标准术语

涉及业务和工程流程时，优先使用半导体制造与工业软件开发通用术语（必要时括号附英文原词）：

- **开发流程（V-Model）**：要件定义（RD / URS）、系统式样设计（SS）、基本设计（BD）、详细设计（DD）、场景设计、场景测试设计、编码（Coding）、单元测试（UT）、统合测试（IT）、发布验收（Release）。
- **排程与派工**：冻结区（Freeze Zone / Frozen Horizon）、滚动时域（Rolling Horizon）、重排（Reschedule）、计划变动率（Nervousness）、派工 / 实时调度（Dispatching / RTD）、机台视角派工（`what-next`）、批次流向指引（`where-next`）、二次搬送（Second Transport）。
- **工厂与在制状态**：批次（Lot）、合批/组批（Batching）、分批（Split）、换线/换型（Setup / Changeover）、瓶颈机台/机群（Bottleneck）、在制品（WIP）、在制（In-Process）、在途（In-Transit）、待加工（Waiting）、挂起/暂停（Hold）、返工（Rework）。
- **设备与约束**：SEMI E10 设备状态（生产 PRD、待机 SBY、计划停机/保养 SDT/PM、故障停机 UDT、工程 ENG、非排定 NST）、预计修复时间（ETR）、排队时间限制（Q-time / CQT）、光罩（Reticle）、机台资格（Qualification / Eligibility）、机台禁用（Inhibit）。

## 3. 行文原则

与仓库内的 [humanizer-tech](../humanizer-tech/SKILL.md) 配套使用：本 Skill 管行业术语与黑话替换，`humanizer-tech` 管去除 AI 句式痕迹（否定对仗、三段式空洞排比、宏大动词、冗余总结）。

1. **短句为主，主谓宾清楚**：先说结论和事实，再补充条件和例外，不堆叠四字排比。
2. **用数据说话，不用形容词撑场面**：不说“极其强大”“极大提升”，直接写指标、耗时、约束条件和局限性。
3. **术语全篇一致**：同一概念在一份文档里只用一个词（例如全文统一用“换型”或“换线”，不混用）。
4. **文档自检**：每次产出设计文档前，扫一遍全文是否混入第 1 节的禁用词；如有，直接替换后再交付。
