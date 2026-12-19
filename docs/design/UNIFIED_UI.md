# 统一界面规格

> 状态（2026-12-15）：本文是 2026-12-04 的规格记录，本次更新未逐项复核其实现状态，也未改写结论；文中「现状」描述的是当时对照的 main，引用时以现行代码为准。文中提到的 PR #151 / #152 后来未合并关闭，内容经移植进入 main（#151 → #157、#152 → #158，见 `KNOWN_LIMITS.md`）。

日期：2026-12-04。对照当时的 `main`。截图在 `docs/design/audit/before/`，视口 1440×900，默认语言日语，`RESILIMES_MODE=mock`。样例车间页用 `RESILIMES_FAB=sample`；车间七个视图用 `RESILIMES_FAB=smt2020`（本地 `data/smt2020`，书 `base`，时间停在 2 日 00:00）。

本文只规定壳、导航和模板。排程器、KPI 口径、解释包边界不改。令牌仍以 `docs/design/tokens.json` 为源，设计系统正文仍以 `docs/DESIGN_SYSTEM.md` 为准。本文解决的是另一件事：各页各自长了一套顶栏。

## 1. 现状

产品有四份 HTML，加上控制台里的面板。它们不是同一套骨架。

| 路由或面板 | 文件 | 现在的骨架 |
| --- | --- | --- |
| `GET /` | `resilimes/demo/static/index.html` | 比赛控制台。落地页就是它 |
| 控制台内：計画 / 指標 / 検証 / 案件 / AI | 同一份 HTML，脚本在 `workshop/console/`、`product/quality/`、`product/cases/`、`ai.js` | 共用控制台顶栏和 280px 左轨 |
| 车间七视图（仅 `fab=smt2020`） | `workshop/overview/overview.js` | 同一顶栏；左轨被 `.layout.fab-wide` 关掉 |
| `GET /timeline` | `product/timeline/timeline.html` + `timeline.js` | 自己画顶栏。字体是 Avenir，色板是 Slate，不走控制台的 IBM Plex |
| `GET /report` | `product/report/report.html` | 横排「回控制台 + 三个链接 + 标题」 |
| `GET /import` | `product/import/import.html` | 与报告同一套 `report.css`，但是另一份顶栏标记 |
| 长期计划、优先度、主数据 | 无独立页面 | 只有文档和库。导航里要有入口，页面只展示已经存在的只读数据。`what-next` / `where-next` 从 `ScheduleOutput` 读出 |

没有 `/design` 画廊（`DESIGN_SYSTEM.md` 把它标成 Wave 2，代码里没有这条路由）。

### 1.1 控制台 `/`（样例车间）

顶栏 48px：标、ResiliMES、当直、版本、三条产品链接（報告書 / 工程表 / 取り込み）、班次时钟、主题、语言、数据徽章。下面一条横标签（計画、指標、検証、案件、AI エビデンス）。再下面是 `280px` 左轨（场景、装置灯、资材）加工作区。没有常驻的右侧对象面板；甘特点击走浮层（`#tip` / `#ctx-panel`）。

![控制台・計画](audit/before/console-plan.png)

- **計画**：左轨是筛选兼操作（场景「実行」）。工作区是四格 KPI、工序在制、当前计划甘特、底部推荐条。KPI 来自 `/api/scenarios` 的 overview，不是页面写死的。
- **指標**：同一左轨。工作区是「排程 KPI / 信頼度量」切换，未跑场景时是空态。

![控制台・指標](audit/before/console-metrics.png)

- **検証**：同一左轨。未跑场景时是空态，跑完后按约束列结果。

![控制台・検証](audit/before/console-checks.png)

- **案件**：同一左轨（和案件无关，仍然占着）。工作区是 CaseBook 文件选择和空态说明。没有服务端列表。

![控制台・案件](audit/before/console-cases.png)

- **AI エビデンス**：同一左轨。工作区是交接班、工厂文本记录列表。右缘是行内动作，不是对象面板。

![控制台・AI](audit/before/console-ai.png)

SMT2020 时默认标签变成车间「概況」，横标签前面多七项，左轨隐藏。顶栏徽章从「サンプル」换成「SMT2020」，时钟换成数据集起点 `2018-01-01 00:00 UTC`。横标签在 1440 宽上已经挤成两段意思：前七个是车间，后五个是比赛控制台，中间只靠一条空隙分开。

### 1.2 车间七视图（SMT2020，仍是 `/`）

共同部分：控制台顶栏 + 数据来源黄条 + 横标签 + 回放条（数据源一行、场景选择、−1 小时 / 再生 / +1 小时、时间滑块、步长）。回放条是这一组的筛选，不在别的页出现。内容区全宽，无左轨，无右面板。

| 视图 | 内容 | 截图 |
| --- | --- | --- |
| 概況 | 六格 KPI，瓶颈、滞留、装置状态、优先ロット、直近事件 | [overview](audit/before/workshop-overview.png) |
| 装置 | 高负荷家族芯片，装置行（状态灯 + 近 3 小时条）加右侧等待队列 | [tools](audit/before/workshop-tools.png) |
| 製品フロー | 路线上的ロット点图，右侧区域在制和最迟/最早 | [flow](audit/before/workshop-flow.png) |
| ロット | 搜索一行，左右两张表（VIP・特急 / 要注意） | [lots](audit/before/workshop-lots.png) |
| 炉バッチ | 卡片网格：配方、片数规、等待原因 | [batches](audit/before/workshop-batches.png) |
| イベント記録 | 种类芯片 + 搜索，左事件列表，右装置停止 | [events](audit/before/workshop-events.png) |
| 日次指標 | Schedule_Viewer 口径的指标表（1 日 / 2 日 / 48 小时，带分母）加活动、等待、负荷 | [kpis](audit/before/workshop-kpis.png) |

车间状态色走 `tokens.json` 的 `fab-*`（加工、段取り、待機、PM、停止、待ち），和工程表的九色不是同一套，文档里已经分开登记。标签带文字，不单靠颜色。

### 1.3 `/timeline` 工程ガント

`timeline.js` 在空的 `#timeline-app` 里画出整页。顶栏是「コンソールに戻る + 工程表 / 報告書 / 取り込み + 标题」，右侧语言按钮是实心黑底，不是控制台的下划线。其下：说明、视图工具条（装置別 / 製品・ロット、缩放、PNG、CSV）、折叠筛选、七格统计、图例、图。没有左导航，没有右面板。条的颜色是 Schedule_Viewer 的九态，图例把名字写在色块旁边。

![工程ガント](audit/before/timeline.png)

`timeline.css` 的 `:root` 用 Slate 字面量盖掉 `tokens.css`（`--ink: #1e293b` 等），并声明 Avenir Next。九个条色在 CSS 里又写了一遍（`--gold`、`--green`…），和 `tokens.json` 的 `gantt-*` 重复。Wave 1c 之后画布读的是 chart token；壳不应该再引入第三套。

### 1.4 `/report` 説明報告書

和工程表同一句式的横排导航，标题「説明報告書」。筛选是一行：シード、対象時間、ロット、表示、印刷。内容是一张纸（`.sheet`）。空态说明第一次显示要先记录运行。语言按钮同样是实心黑底。`report.css` 也在 `:root` 里用 Slate 盖掉令牌。打印样式留在这张纸上，不搬进壳。

![説明報告書](audit/before/report.png)

### 1.5 `/import` イベントログの取り込み

与报告共用 `report.css` 和同一横排导航，标题不同。筛选是文件选择 + 「読み込む」。内容仍是 `.sheet`。必填列说明在标题下，不在壳里。

![取り込み](audit/before/import.png)

打开的 PR [#151](https://github.com/Toygaolingxiao/ResiliMES-AI/pull/151) 改的就是 `import.js` / `import.html` 的表头判断，并把脚本版本改成 `?v=5`。迁这一页时要接上那份解析，不能用旧的 `import.js` 盖回去。

### 1.6 三套壳差在哪

1. 落地页是控制台。产品链接（报告、工程表、导入）是顶栏里的三个锚点，案件和品质埋在控制台标签里。
2. 控制台是「顶栏 + 横标签 + 左轨 + 工作区」。报告、导入、工程表是「横排文字导航 + 筛选条 + 一张纸或一张图」。车间是控制台顶栏，但左轨消失，多一条回放条。
3. 语言和主题各写一遍。报告和导入没有主题初始化脚本，工程表有。
4. 工程表和报告的 `:root` 覆盖令牌，字体也不一样。
5. 没有产品级左导航，所以 P1–P4 和主数据无处可放。

## 2. 原则

每条都写它服务排程解释产品的哪一件事。不照搬参考产品的皮肤。

1. **壳退到数据后面。** Apple Human Interface Guidelines 的 Deference：界面帮人看内容，不和内容抢。工程表、队列表、报告正文占满内容区；品牌只留在顶栏的标和名字上。首页不是宣传画。
2. **导航只有一处，当前位置始终标出来。** Apple HIG 的 Consistency，加上 Linear 的侧栏：同一个产品在每一页的同一位置，当前项有 `aria-current`。不再出现「回控制台」和三条横排链接这种第二套导航。
3. **结构分三层：产品、这一页、选中的对象。** Apple HIG 的 sidebar / content / inspector，也是 Palantir Foundry Workshop（以及 Gotham 的对象检视）的分法：列表或图留在原地，选中的对象在侧栏打开，不整页跳走。本仓库已有的决策 4（悬停显示、点击钉住、再点取消）就是这个面板的交互，甘特条的浮层仍然是登记过的例外。
4. **筛选是查询，留在内容上方，不做成第二套导航。** Grafana 的时间范围和变量条、Foundry 的对象集筛选都是这样：改筛选，下面的数跟着变，查询条件一直看得见。工程表的装置/ロット条件、报告的シード和対象時間、车间的回放条，都放进这一条，不散落到顶栏。
5. **运行上下文不随页面换掉。** Tesla 车机把车速和档位留在每一屏。这里的对应物是：数据源（サンプル / SMT2020）、班次或数据集时钟、书或场景名。它们待在顶栏。页面自己不再画一套时钟和语言开关。
6. **密度靠对齐，颜色只表示状态。** Bloomberg 终端用列和等宽数字换密度，颜色是代码并配图例。Grafana 的面板是一个标题加一个结论。Siemens Opcenter / Industrial Experience 把计划、排程、执行、质量放在同一个操作壳里，状态色按报警语义走，不拿来做装饰。这和本仓库已采用的 ISA-101（正常态中性，颜色留给异常）是同一件事。壳只用 `--ink`、`--muted`、`--accent` 和中性底。
7. **状态标签是色加字。** Apple HIG 要求不能只靠颜色传达。Schedule_Viewer 的图例是色块旁边写状态名。九个甘特色和车间的 `fab-*` 都保持「色块 + 文字」。严重度继续用 `.sev` 的 3px 左边，证据档位继续用 `.tier` 的字。
8. **新页面先选模板，不新做顶栏。** Linear 的列表/检视和 Grafana 的仪表盘/探索是重复的，不是每页一套。下面五套模板覆盖现有页面。再加页面时只填槽，不复制 `<header>`。
9. **数字带来源和分母，没有的就不画。** Palantir 的对象带着来源。本仓库设计系统第 1 条已经写了「证据高于装饰」。首页和各产品页只渲染接口已经返回的字段。长期计划、优先度、主数据今天没有独立优化器接口，页面写明这一点，不编产能、不编优先度分数、不编主数据版本史。
10. **焦点和键盘留在壳的契约里。** Apple HIG 的可访问性，Linear 的可发现焦点。沿用现有 `:focus-visible`、24px 最小目标、粘性顶栏不挡住焦点（WCAG 2.4.11，设计系统第 7 节）。壳不新加动效；已有的 110/180/240ms 和 `prefers-reduced-motion` 不动。

明确不采用的：Tesla 的大留白单指标屏（排程是表和图，不是时速）；Bloomberg 的功能键暗号（导航用产品名，默认日语）；把首页做成等大卡片墙。

## 3. 信息架构

落地页是产品首页，不是控制台。控制台降为「デモ」，留在导航底部。

日语标签用现场说法（長期計画、短期スケジュール、マスタ）。中文是长期计划、短期排程、主数据。现行演示里的 `/dispatch` 仍是对照臂页面，对拍后改读 `ScheduleOutput`。

```
ホーム                 /
長期計画               /planning
短期スケジュール       /timeline
優先度                 /priority
報告書                 /report
  案件                 /cases          → 控制台案件面板（同一壳，标签预选）
  品質                 /quality        → 控制台指標面板
  検証                 /verify         → 控制台検証面板
  AI                   /ai             → 控制台 AI 面板
マスタ                 /mdm
取り込み               /import
工場                   /workshop       仅当 /api/health 的 fab 为 smt2020
  概況 … 日次指標       /workshop?tab=  现有七个视图，不复制一份
デモ                   /legacy         现在的 /
```

分组在左导航里用短标题隔开，顺序固定：首页、P1–P4、P5、底座（主数据、导入）、条件项（工場）、デモ。P5 的子项默认展开。当前页 `aria-current="page"`。

日语是默认文案。中文和英文走现有 `i18n.json`，三语键对齐，缺键测试继续失败。新增键放在 `shell` 下，然后跑 `scripts/regen_i18n_review.py`。禁止词表不变（`tests/test_i18n.py` 的 `BANNED`）。

`/` 不再返回 `index.html`。`index.html` 改由 `/legacy` 提供，车间深链 `/workshop` 打开同一份文档并选中对应标签。旧的 `/assets/app.js`、`/assets/fab.js` 仍指向现在的脚本。

各产品页显示什么，以今天的接口为限：

| 页 | 数据 | 不做什么 |
| --- | --- | --- |
| `/` | `GET /api/health` 的数据源、模式、时钟；若 `/api/scenarios` 带 overview，则四格 KPI 用它的字段。产品列表是导航的同一份，不是另一套文案 | 不写死 83.3 这类数 |
| `/planning` | 样例车间：overview 的队列、在制、装置状态。SMT2020：场景列表和 bay，并写明没有滚动投片重算 | 不调用新的计划优化，不改 `smt/planning.py` 的计算结果 |
| `/timeline` | 现有 `/api/timeline`。这就是 P2 的甘特 | 不改窗口、统计、条的几何 |
| `/dispatch` | 九个偏离原因码，与 `resilimes/smt/simulate.py` 的 `DEVIATION_REASONS` 一致，文案在 i18n。测试锁住两边的名字相同 | 不新增派工，不改 `decide` |
| `/priority` | 样例 overview 的 `queues`。`score` 为空就显示空，旁边说明加权分尚未计算（`domain/floor.py` 的现况） | 不编 band / rank |
| `/report` `/import` | 现有接口和校验 | 不改报告哈希、不改导入解析 |
| `/cases` `/quality` `/verify` `/ai` | 现有面板和它们的文件/接口 | 不把案件改成可写，不改质量口径 |
| `/mdm` | `/api/scenarios` 的装置和资材（样例），或 bay（SMT2020）。标题写明这是本次运行读到的快照 | 不做版本史，不做 SAP 同步 |
| `/workshop` | 现有 `/api/fab/*` | 不改回放 |
| `/legacy` | 现有控制台全部行为，包括场景「実行」和恢复 | 只换壳，不换恢复回路 |

## 4. 应用壳

一份壳，所有页面引用。标记放在各页 HTML 里，文案由 `shell.js` 按 `resilimes.lang`（缺省 `ja`）填充。主题沿用 `resilimes.theme` 和 `tokens.css` 的 `data-theme`。

```
+------------------------------------------------------------------+
| 顶栏 48px：标 · ResiliMES · 数据源 · 时钟 · 语言 · 主题          |
+----------+-------------------------------------------+-----------+
| 左导航   | 页头：标题 + 一行状态（role=status）       | 详情面板  |
|          | 筛选条：本页的查询                          | 默认关    |
|          |-------------------------------------------| 选中后开  |
|          | 内容（下面五种模板之一）                    | 宽 320px  |
+----------+-------------------------------------------+-----------+
```

尺寸用设计系统已有的阶梯，避免给间距棘轮加数：

- 顶栏 `height: 48px`，左导航宽 `220px`，详情宽 `320px`。`height` / `width` 不进间距计数。
- 内边距和间隙只用 0 / 4 / 8 / 12 / 16。控件高度用 32 或 40 的 `min-height`，不写成 padding 的越阶像素。
- 字号只用 12 / 13 / 14 / 16 / 28 / 32。页标题 16px（`--text-title`），不新增 20px。
- 圆角 0 或 2px。颜色只用 `var(--…)`，壳的 CSS 里不写 hex、不写 `rgba`。
- 断点只用已登记的 1023（窄时左导航收成顶部的产品选择，内容区单列）。不新增断点。
- 字体用 `styles.css` 已有的 IBM Plex Sans / Mono 加 CJK 栈。工程表的 Avenir 只留在被换掉的旧顶栏里，迁移后删除。

壳的样式写进已计入棘轮的 `styles.css`，不新增 CSS 文件，这样 `test_counted_css_file_set_is_exact` 的文件集合不变。新增的 `shell.js` 会让 [#152](https://github.com/Toygaolingxiao/ResiliMES-AI/pull/152) 即将钉住的 JS 文件集合对不上，合并时在那一侧把 `shell.js` 加进名单，不在本规格里改计数器。

右详情面板：默认 `hidden`。列表或甘特选中一行时打开，内容是该对象的字段（ロット、装置、状态、来源）。再次点击同一对象或按 Escape 关闭。车间和工程表现有的悬停浮层保持原样，不强迫塞进这个面板；面板先给首页以外的列表页用。打印报告时面板和导航不出现（沿用报告页的 `@media print`）。

## 5. 页面模板

模板是内容区的类名，不是新的视觉主题。页头和筛选条属于壳，模板只管 `.app-content` 里面。

| 模板 | 类 | 用在 | 内容区 |
| --- | --- | --- | --- |
| 仪表盘 | `tpl-dashboard` | `/`、`/planning`、车间概況和日次指標 | 一条状态，然后 KPI 行（数 + 分母或副文），然后一块主内容（表或图）。KPI 不足四格就不凑 |
| 列表 | `tpl-list` | `/dispatch`、`/priority`、`/mdm`、`/cases`、`/quality`、车间ロット和イベント | 表。数字列右对齐、`tabular-nums`。行可选，选中打开详情。空态三段：没有什么、为什么、下一步 |
| 甘特 | `tpl-gantt` | `/timeline`、车间装置的时间条、控制台計画的甘特 | 工具条和筛选在壳的筛选槽。图例在图上方，九色或 `fab-*` 色块加文字。图本身的脚本不重写 |
| 文书 | `tpl-doc` | `/report` | 内容宽保持阅读宽度（现有 `.sheet`）。打印：颜色编码另有文字，长表表头重复（设计系统决策 5） |
| 表单 | `tpl-form` | `/import`、案件的文件选择 | 一个主操作。错误用现有 `.field-error`（说明、影响、下一步）。提交中禁用，沿用报告页的 seq + busy |

控制台 `/legacy` 使用壳的顶栏和左导航。它自己的场景左轨留在内容区，因为那是デモ的操作台，不是产品导航。横标签收进这一页的筛选槽，不再和产品导航抢顶栏。恢复、甘特比较、意图确认的 DOM id 和脚本行为保持，测试仍能找到 `#panel-recover`、`#status`、`#status-retry`。

## 6. 令牌怎么接

壳和模板只读语义令牌：`--ink`、`--muted`、`--ground`、`--card`、`--line`、`--accent`、`--text-success` / `--text-danger` / `--text-warning` / `--text-info` 及对应的 `--bg-*-subtle`、`--graphic-*`。深色走 `tokens.css` 已有的 `[data-theme="dark"]`。

甘特九色保持 `tokens.json` `chart.light` / `chart.dark` 的 `gantt-*`，不合并、不改色值：

| 令牌 | 浅色 | 含义 |
| --- | --- | --- |
| `gantt-processing` | `#FFD700` | 处理中・稼动 |
| `gantt-scheduled` | `#5B8DEF` | 计划 |
| `gantt-reserved` | `#FF69B4` | 预约 |
| `gantt-waiting` | `#82C213` | 待机 |
| `gantt-transport` | `#8080C0` | 搬送 |
| `gantt-setup` | `#FFA400` | 段取り |
| `gantt-down` | `#6b6258` | ダウン |
| `gantt-pm` | `#808080` | PM |
| `gantt-idle` | `#e7e2d8` | アイドル |

条上的字用已有的 `gantt-ink-dark` / `gantt-ink-light`（浅色条上的深字要过 4.5:1）。图例行是色块加 i18n 状态名。车间装置状态继续用 `fab-run`、`fab-setup`、`fab-idle`、`fab-pm`、`fab-down`、`fab-wait`，ロット区分用 `class-vip` / `class-hot` / `class-normal`。两套都不进壳的强调色。

迁移时删掉 `report.css` 和 `timeline.css` 里覆盖 `--ink`、`--muted`、`--line`、`--paper`、`--ground` 的 Slate 字面量，让这两页的壳读 `tokens.css`。条的填充继续由 `timeline.js` 读 chart token，不从壳的 CSS 取色。对比度和间距棘轮的预算不提高。若某一刀实测计数上升，停在那一刀里说明原因，再决定是否改基线；不悄悄改 `VIOLATION_BUDGET_BASELINE.json`。

## 7. 实施顺序

1. 本文（只加文档和 `audit/before/` 截图）。
2. 壳、左导航、`/` 首页、控制台改到 `/legacy`。更新把 `/` 当成控制台的测试，原因是本节的信息架构，不是放宽断言。`/timeline`、`/report`、`/import` 在这一刀仍是旧顶栏，但导航已经链到它们。
3. 工程表、报告、导入换上壳和对应模板。保留它们的接口、校验、缓存版本号规则。导入页避开 [#151](https://github.com/Toygaolingxiao/ResiliMES-AI/pull/151) 的解析改动；若那支 PR 先合并，这一刀在其之上改标记。
4. `/planning`、`/dispatch`、`/priority`、`/mdm`，以及 `/cases`、`/quality`、`/verify`、`/ai`、`/workshop` 深链。到此没有页面还用自己的顶栏。

每一刀：日语默认，中英键齐全，i18n 测试通过；`tests/test_explain_boundary.py` 和 explain-alone 不受影响（不改 `resilimes/explain`，壳不从解释包导入）；排程和 KPI 不改（种子 1 和 2、24 小时、默认 plan 与当时的 main 一致）；两套 `RESILIMES_SCHED_MODE` 全量测试通过。CI 绿了再用 merge commit 合并，不合 squash，不 force-push。

需要所有者做决定时停下来写在 PR 上，不自己选：例如要把案件改成服务端台账，或要给 P1 做真正的投片重算。那些都不在这轮。
