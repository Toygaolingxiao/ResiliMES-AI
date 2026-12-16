# ResiliMES UI strings

Every key the console can show. Chinese is zh-CN. Japanese is the wording a fab engineer would use on a shift.
Times in critic messages are the shift clock (the scenario horizon plus the minute offset), not `t=` minutes.

| Key | English | 中文 | 日本語 |
| --- | --- | --- | --- |
| `taglineIdle` | This shift | 本班 | 当直 |
| `taglineBay` | This disruption | 这次异常 | この異常 |
| `taglineScale` | 1,000 lots | 1000 个批次 | 1000ロット |
| `versionNote` | The first screen is the decision. Metrics holds the other numbers. Checks lists every constraint. | 第一屏是决策。指标页放其余数字。校验页列出每条约束。 | 最初の画面が判断です。指標に残りの数字、検証に制約の一覧を出します。 |
| `lang` | Language | 语言 | 言語 |
| `disruption` | Scenarios | 场景 | シナリオ |
| `bay` | Tools | 装置 | 装置 |
| `describe` | Or describe one | 或直接描述 | または文章で |
| `placeholder` | ETCH-02 down for 5 hours | ETCH-02 宕机 5 小时 | ETCH-02 が5時間停止 |
| `run` | Run | 重排 | 実行 |
| `runLong` | Reschedule | 按描述重排 | この内容で再スケジュール |
| `refused` | Request refused. | 请求未执行。 | 依頼は実行されませんでした。 |
| `refusedLine` | Refused: | 未采用： | 不採用： |
| `idle` |  |  |  |
| `working` | Rescheduling. | 正在重排。 | 再スケジュール中。 |
| `retry` | Retry | 重试 | 再試行 |
| `emptyTitle` | This shift | 本班 | 当直 |
| `emptyHint` | Run a scenario to compare the current plan with the reschedule. | 选一个场景，对比当前计划与重排结果。 | シナリオを実行すると、現在の計画と再スケジュールを比べます。 |
| `mock` |  |  |  |
| `live` |  |  |  |
| `offline` | Sample | 示例 | サンプル |
| `clock` | Shift clock | 班次时钟 | 直の時刻 |
| `tabRecover` | Plan | 排程 | 計画 |
| `tabAnalyze` | Metrics | 指标 | 指標 |
| `tabVerify` | Checks | 校验 | 検証 |
| `tabCases` | Cases | 案件 | 案件 |
| `details` | Details | 详情 | 詳細 |
| `now` | Now | 现在 | 現在 |
| `due` | Due | 交期 | 納期 |
| `moved` | Moved | 已改机 | 装置変更 |
| `fresh` | New | 新增 | 追加 |
| `down` | Down | 宕机 | 停止 |
| `maint` | Maintenance | 保养 | 保全 |
| `held` | Held | 暂扣 | 保留 |
| `heldAside` | held lots left out | 暂扣批次不计入 | 保留ロットは含めない |
| `lots` | Lots | 批次 | ロット |
| `lot` | Lot | 批次 | ロット |
| `pri` | Pri | 优先级 | 優先度 |
| `step` | Step | 工序 | 工程 |
| `from` | From | 从 | 変更前 |
| `to` | To | 到 | 変更後 |
| `before` | Before | 重排前 | 変更前 |
| `after` | After | 重排后 | 変更後 |
| `tardy` | Tardiness | 延误 | 遅延 |
| `change` | Change | 变化 | 変化 |
| `verified` | contract verified | 约束已校验 | 制約を検証済み |
| `explainer` | Explanation | 说明 | 説明 |
| `checkpoint` | Checkpoint | 检查点 | チェック |
| `of` | of | / | / |
| `computed` | computed | 已算出 | 算出済み |
| `nodeScout` | Detect | 发现 | 検知 |
| `nodeZetaris` | Read data | 读数 | データ参照 |
| `nodePlant` | Read data | 读数 | データ参照 |
| `nodeSense` | Read data | 读数 | データ参照 |
| `nodePlan` | Plan | 排程 | 計画 |
| `nodeCritic` | Check | 校验 | 判定 |
| `nodeExplain` | Explain | 说明 | 説明 |
| `nodeExplainer` | Explain | 说明 | 説明 |
| `nodeCommit` | Save | 下发 | 確定 |
| `wait` | Waiting | 等待 | 待機 |
| `runState` | Running | 进行中 | 実行中 |
| `done` | Done | 完成 | 完了 |
| `reads` | reads | 次读取 | 件の参照 |
| `facts` | facts | 条事实 | 件の事実 |
| `ops` | steps | 道工序 | 工程 |
| `holds` | holds | 个暂扣 | 件保留 |
| `events` | events | 条记录 | 件 |
| `loopLabel` | Recovery steps | 重排步骤 | 復旧の手順 |
| `byArea` | Utilization by area | 各区利用率 | エリア別稼働率 |
| `kpiOtd` | On-time delivery | 准时交付率 | 納期遵守率 |
| `kpiTardy` | Weighted tardiness | 加权延误 | 加重遅延 |
| `kpiSpan` | Makespan | 总工期 | 総工期 |
| `kpiUtil` | Utilization | 利用率 | 稼働率 |
| `kpiChange` | Changeovers | 换型 | 段取り替え |
| `kpiRisk` | Lots at risk | 风险批次 | 遅延リスクロット |
| `kpiMoved` | Lots moved | 改机批次 | 装置を変えたロット |
| `kpiLead` | Mean lead time | 平均周期 | 平均リードタイム |
| `kpiWait` | Mean wait | 平均等待 | 平均待ち |
| `kpiX` | X-factor | 流动因子 | Xファクタ |
| `otdTip` | Lots finished by their due time, divided by lots on the plan. | 在交期内完工的批次，除以计划上的批次数。 | 納期までに終わったロットを、計画上のロット数で割った値です。 |
| `tardyTip` | Sum of lateness, weighted by priority. A held lot is not given a finish time. | 延误时间按优先级加权求和。暂扣批次不假设完工时间。 | 遅延時間を優先度で重み付けした合計です。保留ロットに完了時刻は置きません。 |
| `riskTip` | Lots that miss their due time, including lots the plan could not place. Priority 1 and 2. | 错过交期的批次，含排不进去的。只计优先级 1 和 2。 | 納期に遅れるロット。置けなかったロットを含みます。優先度 1 と 2 です。 |
| `spanTip` | Finish of the last step on that plan. | 这版计划最后一道工序的完工时间。 | その計画で最後の工程が終わる時刻です。 |
| `leadTip` | Mean time from the shift clock to completion, for lots the plan finishes. Held lots are omitted. | 从班次时钟到完工的平均时间，只计排得下的批次。暂扣批次不算。 | 直の開始から完了までの平均です。置けたロットだけを見ます。保留は除きます。 |
| `waitTip` | Mean gap between consecutive steps of the same lot. | 同一批次相邻工序之间的平均间隔。 | 同じロットの連続する工程の平均間隔です。 |
| `utilTip` | One window for both plans: the longer makespan. Busy time divided by the time tools are up. | 两版计划用同一个时间窗，取较长的总工期。忙碌时间除以装置可用时间。 | 両方の計画で同じ時間窓です。長い方の総工期を使います。稼働時間を装置の可用時間で割ります。 |
| `xTip` | Mean completion time divided by raw process time. 1.0 is all processing. Held lots are omitted. | 平均完工时间除以纯加工时间。1.0 表示没有等待。暂扣批次不算。 | 平均完了時間を正味加工時間で割った値です。1.0 は待ちなし。保留は除きます。 |
| `changeTip` | Setups charged because the recipe family changed. | 因配方族变化而计入的换型次数。 | レシピ族が変わって計上した段取り替えです。 |
| `qtimeTitle` | Queue time | 等待时限 | キュータイム |
| `qtimeNote` | End of one step to the start of the next. | 上一道结束到下一道开工。 | 前工程の終了から次工程の着工まで。 |
| `qtimeTip` | Pairs that start inside the limit, including pairs past 80 percent of it. Holds and violations are the misses. | 在时限内开工的工序对，含已用掉 80% 时限的。暂扣和超时算未守住。 | 制限内に着工した組です。制限の 80% を超えた組も含みます。保留と超過は未達です。 |
| `violationTip` | Placed pairs whose gap is longer than the limit. | 已排上、但间隔超过时限的工序对。 | 計画に載り、間隔が制限を超えた組です。 |
| `atRiskTip` | Placed pairs still inside the limit, past 80 percent of it. | 已排上、仍在时限内、但已超过 80% 的工序对。 | 計画に載り、制限内だが 80% を超えた組です。 |
| `bottleneckTitle` | Bottleneck | 瓶颈 | ボトルネック |
| `bottleneckNote` | Most remaining minutes per up-tool minute, over one day. Down tools add no time. | 一天内，剩余加工时间相对可用装置时间最多的区域。宕机装置不计入。 | 1日あたり、残り加工時間が稼働装置の時間に対して最も多いエリアです。停止装置は入れません。 |
| `bottleneckTip` | Same-priority work in this area, and the step that feeds it, is dispatched first. | 同优先级时，先派这个区域以及给它供料的工序。 | 同じ優先度では、このエリアとそこへ供給する工程を先に差し立てます。 |
| `compliance` | Inside limit | 时限内 | 制限内 |
| `violations` | Misses | 超时 | 超過 |
| `atRisk` | At risk | 临近时限 | 制限間近 |
| `rework` | Rework | 返工 | 再加工 |
| `reticle` | Reticle | 光罩 | レチクル |
| `areaTip` | Busy time in this area divided by up-time in this area, on the shared window. | 该区域忙碌时间除以可用时间，两版计划用同一个时间窗。 | このエリアの稼働時間を可用時間で割った値です。両方の計画で同じ時間窓です。 |
| `waitPair` | Mean gap from {from} to {to} on the new plan, across {n} lots. | 新计划上从 {from} 到 {to} 的平均间隔，共 {n} 个批次。 | 新しい計画で {from} から {to} までの平均間隔です。{n} ロット。 |
| `tardyCellTip` | Lateness before, then after. A held lot is not given a finish time. | 左边是重排前的延误，右边是重排后。暂扣批次不假设完工时间。 | 左が変更前、右が変更後の遅延です。保留ロットに完了時刻は置きません。 |
| `movedTip` | Lots whose tool changed on a step that exists in both plans. | 两版计划都有的工序里，换了装置的批次。 | 両方の計画にある工程で、装置が変わったロットです。 |
| `downTip` | Minutes down or in maintenance inside the shared window. Left out of the utilization denominator. | 同一时间窗内的宕机或保养时间。不放入利用率的分母。 | 同じ時間窓の中の停止または保全の時間です。稼働率の分母には入れません。 |
| `progressTip` | Steps finished, out of the six in the recovery. | 重排六个步骤里已完成的步数。 | 復旧 6 手順のうち終わった数です。 |
| `dueTip` | Due time of a priority-1 lot, on the same scale as the bars. | 优先级 1 批次的交期，与条形同一时间刻度。 | 優先度 1 の納期です。バーと同じ時間軸です。 |
| `heldOut` | Held lots left this figure. It is not a win. | 暂扣批次没有进入这个数。这不是变好。 | 保留ロットはこの数字に入っていません。改善ではありません。 |
| `downWindow` | Down in this window | 本时间窗内宕机 | この時間窓で停止 |
| `byTool` | By tool | 按装置 | 装置別 |
| `byLot` | By lot | 按批次 | ロット別 |
| `whereWait` | Where the wait is | 等待出在哪 | 待ちの場所 |
| `route` | Route | 工艺路线 | 工程経路 |
| `waitGap` | wait | 等待 | 待ち |
| `themeLight` | Light | 浅色 | ライト |
| `themeDark` | Dark | 深色 | ダーク |
| `pass` | Pass | 通过 | 合格 |
| `fail` | Fail | 未通过 | 不合格 |
| `rejected` | Refused | 未采用 | 不採用 |
| `check` | Check | 检查项 | 項目 |
| `result` | Result | 结果 | 結果 |
| `reason` | Reason | 原因 | 理由 |
| `verifyLead` | One row per check. Open a row for the reason. | 每项检查一行。展开可看原因。 | 検査ごとに 1 行です。開くと理由が出ます。 |
| `category` | Category | 类别 | 分類 |
| `checkStatus` | Status | 状态 | 状態 |
| `passed` | Passed | 通过 | 合格 |
| `failed` | Failed | 未通过 | 不合格 |
| `skipped` | Skipped | 跳过 | 対象外 |
| `refusedPlan` | Refused plan | 未采用的方案 | 不採用の案 |
| `categories.equipment` | Equipment | 装置 | 装置 |
| `categories.lot` | Lot | 批次 | ロット |
| `categories.process` | Process | 工艺 | 工程 |
| `categories.material` | Material | 物料 | 資材 |
| `categories.time` | Time | 时间 | 時間 |
| `figures` | Figures | 指标 | 指標 |
| `figuresNote` | Gray is not a direction. A hold cannot turn a shorter plan green. | 灰色不是变好或变差。暂扣不会让更短的计划变成改善。 | 灰色は改善でも悪化でもありません。保留があっても、短い計画を改善とは呼びません。 |
| `utilNote` | Highest share of up-time first. | 按可用时间占比从高到低。 | 可用時間に占める割合の高い順です。 |
| `waitNote` | Largest gaps on the new plan. | 新计划上间隔最大的工序。 | 新しい計画で間隔の大きい工程です。 |
| `lotNote` | The step whose tool changed. The first tool if the lot did not move. | 换了装置的那道工序。没换机则显示第一台装置。 | 装置が変わった工程です。変わっていなければ最初の装置です。 |
| `lotNoteScale` | Steps whose tool differs from EDD dispatch. First 12. | 与 EDD 派工装置不同的工序。前 12 条。 | EDD 差し立てと装置が違う工程です。先頭 12 件。 |
| `intents.machine_down` | tool down | 装置宕机 | 装置停止 |
| `intents.rush_order` | rush lot | 急单 | 特急ロット |
| `intents.material_shortage` | material short | 缺料 | 資材不足 |
| `intents.query_status` | status | 状态 | 状態 |
| `intents.explain` | explain | 说明 | 説明 |
| `intents.emergency_stop` | emergency stop | 紧急停止 | 緊急停止 |
| `intents.rework` | rework | 返工 | 再加工 |
| `intents.qtime` | queue time | 等待时限 | キュータイム |
| `verdicts.accept` | Accepted | 已接受 | 採用 |
| `verdicts.conditional` | Conditional | 有条件接受 | 条件付き |
| `verdicts.reject` | Rejected | 已拒绝 | 不採用 |
| `checks.equipment_status` | Tool status | 装置状态 | 装置状態 |
| `checks.capability` | Qualification | 工艺资格 | プロセス資格 |
| `checks.overlap` | One lot at a time | 同时只跑一批 | 同時は1ロット |
| `checks.wip` | WIP limit | 在制上限 | 仕掛上限 |
| `checks.operators` | Operators | 人员 | 人員 |
| `checks.material` | Material | 物料 | 資材 |
| `checks.precedence` | Route order | 工艺顺序 | 工程順 |
| `checks.preemption` | Running lot | 加工中不撤批 | 加工中は維持 |
| `checks.qtime` | Queue time | 等待时限 | キュータイム |
| `checks.other` | Other | 其他 | その他 |
| `status.IDLE` | Idle | 空闲 | 空き |
| `status.RUNNING` | Running | 加工中 | 加工中 |
| `status.DOWN` | Down | 宕机 | 停止 |
| `status.SETUP` | Setup | 换型 | 段取り |
| `status.MAINTENANCE` | Maintenance | 保养 | 保全 |
| `status.ok` | In stock | 有库存 | 在庫あり |
| `status.short` | Short | 短缺 | 不足 |
| `areas.Lithography` | Lithography | 光刻 | 露光 |
| `areas.Etch` | Etch | 刻蚀 | エッチング |
| `areas.CMP` | CMP | CMP | CMP |
| `areas.Deposition` | Deposition | 成膜 | 成膜 |
| `areas.Metrology` | Metrology | 量测 | 測定 |
| `areas.Clean` | Clean | 清洗 | 洗浄 |
| `areas.Furnace` | Furnace | 炉管 | 炉 |
| `areas.Diffusion` | Diffusion | 扩散 | 拡散 |
| `scenarios.litho_down.0` | Lithography breakdown | 光刻故障 | リソグラフィ故障 |
| `scenarios.litho_down.1` | Litho_FE_92-1 is down for the published 705.59 min lithography repair. Snapshot 2018-01-01. | Litho_FE_92-1 按已发表的光刻维修时间 705.59 分钟停机。快照时刻 2018-01-01。 | Litho_FE_92-1 が公開されたリソグラフィ修理 705.59 分のあいだ停止。スナップショット 2018-01-01。 |
| `scenarios.rush_order.0` | Rush lot | 急单 | 特急ロット |
| `scenarios.rush_order.1` | A hot lot is due in 3 h. Running lots stay on their tools. | 急单 3 小时内交货。正在加工的批次不撤下。 | 特急の納期は3時間。加工中ロットは装置に残します。 |
| `scenarios.material_shortage.0` | Resist short | 光刻胶短缺 | レジスト不足 |
| `scenarios.material_shortage.1` | RESIST-UV is at zero. Lots that still need it wait. | RESIST-UV 库存为零，还要用的批次等待。 | RESIST-UV の在庫はゼロ。未使用ロットは待ちます。 |
| `scenarios.rework.0` | Overlay rework | 套刻返工 | 重ね合わせ再加工 |
| `scenarios.rework.1` | LOT-1004 failed overlay. Strip, expose, and measure once. | LOT-1004 套刻失败。去胶、再曝光、复测一次。 | LOT-1004 は重ね合わせ不良。剥離、再露光、再測定を1回。 |
| `scenarios.qtime.0` | Queue time | 队列时间 | 待ち時間 |
| `scenarios.qtime.1` | Published CQT limits. ResiliMES adds PED risk and a Wet_Etch gate. That gate fired 0 times on the stored seeds. FIFO does not use the gate. | 已发表的 CQT。ResiliMES 增加 PED 风险和湿法刻蚀闸门。该闸门在已存储的种子上触发 0 次。FIFO 不使用该闸门。 | 公開された CQT。ResiliMES は PED リスクとウェットエッチのゲートを加える。そのゲートは保存済みシードで 0 回だった。FIFO はそのゲートを使わない。 |
| `scenarios.scale.0` | 1,000 lots | 1000 批次 | 1000ロット |
| `scenarios.scale.1` | 36 tools. One scanner is down for 10 h. Compare with EDD. | 36 台装置，一台光刻机宕机 10 小时。与 EDD 派工对比。 | 36台。スキャナー1台が10時間停止。EDD 差し立てと比較。 |
| `chartBefore.litho_down` | EDD on this seed | 本种子的 EDD | このシードの EDD |
| `chartBefore.rush_order` | Without the rush | 无急单 | 特急なし |
| `chartBefore.material_shortage` | Resist in stock | 光刻胶有库存 | レジスト在庫あり |
| `chartBefore.rework` | No rework | 无返工 | 再加工なし |
| `chartBefore.qtime` | FIFO | FIFO | FIFO |
| `chartBefore.scale` | EDD dispatch | EDD 派工 | EDD 差し立て |
| `chartAfter.litho_down` | ResiliMES on this seed | 本种子的 ResiliMES | このシードの ResiliMES |
| `chartAfter.rush_order` | With the rush | 含急单 | 特急あり |
| `chartAfter.material_shortage` | Resist stockout | 光刻胶断料 | レジスト欠品 |
| `chartAfter.rework` | Strip and re-expose | 去胶再曝光 | 剥離して再露光 |
| `chartAfter.qtime` | ResiliMES, published CQT | ResiliMES，已发表 CQT | ResiliMES、公開 CQT |
| `chartAfter.scale` | Priority plan | 优先级排程 | 優先度計画 |
| `scaleWindow` | First 12 hours | 前 12 小时 | 最初の12時間 |
| `scaleNote` | Busy share of each tool, by hour. A hatch means the tool is down. | 每台装置每小时的忙碌占比。斜线表示宕机。 | 装置ごとの 1 時間の稼働割合です。斜線は停止です。 |
| `scheduleWord` | Schedule | 排程 | 計画 |
| `criticWord` | Checks | 校验 | 検証 |
| `stepsWord` | steps | 道工序 | 工程 |
| `toolsWord` | tools | 台装置 | 台 |
| `optTitle` | Best known result | 与最优解的差距 | 最適解との差 |
| `optNote` | The released plan stays this schedule. The row is a reference search under the same rules. | 下发的仍是这版排程。这一行是同一规则下搜到的参考解。 | 確定するのはこの計画のままです。この行は同じルールで探した参照解です。 |
| `optProvedZero` | Weighted tardiness matches the best result (proved) | 加权延误与最优解一致（已证明） | 加重遅延は最適解と一致（証明済み） |
| `optProvedTardy` | The reference cuts weighted tardiness by {delta} (proved) | 参考解把加权延误缩短 {delta}（已证明） | 参照解は加重遅延を {delta} 短縮（証明済み） |
| `optProvedSpan` | Weighted tardiness matches. The schedule is {delta} shorter (proved) | 加权延误与最优解一致。总工期短 {delta}（已证明） | 加重遅延は最適解と同じ。総工期は {delta} 短い（証明済み） |
| `optFeasible` | This plan is within {gap}% of the bound | 当前排程在下界的 {gap}% 以内 | この計画は下界の {gap}% 以内 |
| `optLnsTardy` | A local search cut weighted tardiness by {delta} in {seconds} s | 局部搜索在 {seconds} 秒内把加权延误缩短 {delta} | 近傍探索が {seconds} 秒で加重遅延を {delta} 短縮 |
| `optLnsSpan` | A local search cut makespan by {delta} in {seconds} s | 局部搜索在 {seconds} 秒内把总工期缩短 {delta} | 近傍探索が {seconds} 秒で総工期を {delta} 短縮 |
| `optKept` | No shorter plan in {seconds} s. This schedule stays. | {seconds} 秒内没有更短的方案。保留当前排程。 | {seconds} 秒では短縮なし。この計画を残します。 |
| `optHeuristic` | This plan | 当前排程 | この計画 |
| `optBest` | Reference | 参考解 | 参照解 |
| `optBound` | Bound | 下界 | 下界 |
| `optChanged` | Steps that differ in the reference | 参考解里不同的工序 | 参照解で違う工程 |
| `optStart` | Start | 开工 | 着工 |
| `toolsLabel` | Tools | 装置 | 装置 |
| `materialsLabel` | Materials | 物料 | 資材 |
| `runRecommended` | Reschedule this shift | 重排本班 | 当直を再スケジュール |
| `recommended` | Recommended | 建议 | 推奨 |
| `productLine` | When a tool stops, ResiliMES rebuilds the shift so lots still meet their due times. | 机台宕机后，重排本班计划，让批次赶上交期。 | 装置が止まったとき、当直の計画を組み直して納期を守ります。 |
| `boardTitle` | Tool state | 装置状态 | 装置状態 |
| `states.idle` | Idle | 空闲 | 空き |
| `states.run` | Run | 加工 | 加工 |
| `states.setup` | Setup | 换型 | 段取り |
| `states.down` | Down | 宕机 | 停止 |
| `states.pm` | PM | 保养 | 保全 |
| `queueHead` | Bottleneck queue | 瓶颈排队 | ボトルネック待ち |
| `queueRunning` | {lot} running · done {time} | {lot} 加工中 · {time} 完工 | {lot} 加工中 · {time} 完了 |
| `queueNext` | Next {lot} · {time} | 下一道 {lot} · {time} | 次 {lot} · {time} |
| `queueCount` | {count} waiting | 等待 {count} | 待ち {count} |
| `queueBlocked` | {lot} cannot start · down until {time} | {lot} 不能开工 · 宕机至 {time} | {lot} は着工不可 · {time} まで停止 |
| `scoreCr` | CR | 临界比 | CR |
| `scoreSlack` | Slack | 松弛 | スラック |
| `scoreSetup` | Setup | 换型 | 段取り |
| `scoreQtime` | Q-time | 排队时限 | キュータイム |
| `scorePending` | The weighted score is not on this dispatcher yet. | 加权评分还没接到这台调度上。 | この差し立てには、まだ加重スコアがありません。 |
| `wipByStep` | WIP by step | 工序在制 | 工程別仕掛品 |
| `wipNone` | No pile-up limit on this plant yet. | 这条线还没有积压上限。 | このラインに滞留の上限はまだありません。 |
| `wipOver` | {step} {lots} lots · limit {limit} | {step} {lots} 批 · 上限 {limit} | {step} {lots}ロット · 上限 {limit} |
| `triggers.breakdown` | Tool down | 装置宕机 | 装置故障 |
| `triggers.hot_lot` | Hot lot | 急件 | 特急ロット |
| `triggers.wip_threshold` | WIP limit | 在制超限 | 仕掛上限 |
| `proposeMove` | Move to {tool} | 改到 {tool} | {tool} へ移す |
| `noAlternate` | No other qualified tool. | 没有其他合格装置。 | 他に資格のある装置はありません。 |
| `analyzeEmpty` | Run a reschedule first. The other numbers show up here. | 先重排一次，其余指标会出现在这里。 | 先に再スケジュールしてください。残りの指標はここに出ます。 |
| `verifyEmpty` | Run a reschedule first. Every constraint shows up here. | 先重排一次，每条约束的结果会出现在这里。 | 先に再スケジュールしてください。制約ごとの結果はここに出ます。 |
| `planTitle` | Current plan · {tool} down | 当前计划 · {tool} 宕机 | 現在の計画 · {tool} 停止 |
| `planTitleUp` | Current plan | 当前计划 | 現在の計画 |
| `badgeLive` | Nightshift | Nightshift | Nightshift |
| `modeDetailMock` | Local schedule · sample plant | 本地排程 · 示例产线 | ローカル計画 · サンプルライン |
| `modeDetailLive` | {model} · {data} | {model} · {data} | {model} · {data} |
| `modeTipMock` | The schedule and the checks run on this machine. Nightshift and Zetaris are not called. The plant is the sample. | 排程和校验在本机运行，不调用 Nightshift 和 Zetaris。数据是示例产线。 | 計画と検証はこの端末で動きます。Nightshift と Zetaris は呼びません。データはサンプルラインです。 |
| `modeTipLive` | Explanation: {model} through Nightshift. Data: {data}. | 说明由 Nightshift 上的 {model} 生成。数据来自{data}。 | 説明は Nightshift 上の {model} です。データは{data}です。 |
| `dataSample` | sample plant | 示例产线 | サンプルライン |
| `dataZetaris` | Zetaris | Zetaris | Zetaris |
| `sourceSample` | Sample plant | 示例产线 | サンプルライン |
| `sourceZetaris` | Zetaris | Zetaris | Zetaris |
| `tabRecoverTip` | The recovery for this shift | 本班怎么排 | 当直の計画 |
| `tabAnalyzeTip` | On-time delivery and the other numbers | 准时率和其余数字 | 納期とその他の数字 |
| `tabVerifyTip` | Every constraint on the plan | 这版计划的每条约束 | 計画が満たす制約 |
| `tabCasesTip` | Late lots waiting for follow-up, worst first | 等跟进的迟交 lot，最重的在前 | フォロー待ちの遅れロット、重い順 |
| `stepDetect` | Detect | 发现 | 検知 |
| `stepData` | Read data | 读数 | データ参照 |
| `stepPlan` | Plan | 排程 | 計画 |
| `stepCheck` | Check | 校验 | 判定 |
| `stepExplain` | Explain | 说明 | 説明 |
| `stepSave` | Save | 下发 | 確定 |
| `kpiWip` | WIP | 在制品 | 仕掛品 |
| `wipTip` | Lots on the plan for this shift. | 本班计划上的批次数。 | 当直の計画に載っているロット数です。 |
| `legendUp` | Running or idle | 加工或空闲 | 加工または空き |
| `legendDown` | Down | 宕机 | 停止 |
| `legendMaint` | Maintenance | 保养 | 保全 |
| `legendShort` | Short | 短缺 | 不足 |
| `runningLot` | {lot} · done {time} | {lot} · {time} 完工 | {lot} · {time} 完了 |
| `nextLot` | Next {lot} · {time} | 下一道 {lot} · {time} | 次 {lot} · {time} |
| `idleTool` | Idle | 空闲 | 空き |
| `downUntil` | Down until {time} | 宕机至 {time} | {time} まで停止 |
| `maintUntil` | Maintenance until {time} | 保养至 {time} | {time} まで保全 |
| `onHand` | {qty} {unit} | {qty} {unit} | {qty} {unit} |
| `impactOtd` | On-time {before} → {after} | 准时率 {before} → {after} | 納期遵守率 {before} → {after} |
| `impactTardy` | Tardiness {before} → {after} | 加权延误 {before} → {after} | 加重遅延 {before} → {after} |
| `impactScale` | Compare with EDD. On-time delivery stays level. | 与 EDD 对比。准时率持平。 | EDD と比較。納期遵守率は同水準です。 |
| `requestId` | request {id} | 请求 {id} | リクエスト {id} |
| `messages.unknown_tool` | {tool} is not in the plant. | 计划里出现了产线上没有的装置 {tool}。 | 計画に、ラインにない装置 {tool} があります。 |
| `messages.starts_before_up` | {lot} {step} starts on {tool} at {start}, before the tool is up at {up}. | {lot} 的 {step} 在 {start} 就排上 {tool}，但这台要到 {up} 才可用。 | {lot} の {step} は {start} に {tool} へ入っています。装置が使えるのは {up} からです。 |
| `messages.lacks_capability` | {tool} cannot run {step} for {lot}. It is not qualified for {capability}. | {tool} 不能加工 {lot} 的 {step}，没有 {capability} 资格。 | {tool} は {lot} の {step} を流せません。{capability} の資格がありません。 |
| `messages.overlap` | {tool} overlaps {lot_a} ({a_start}–{a_end}) and {lot_b} ({b_start}–{b_end}). | {tool} 上 {lot_a}（{a_start}–{a_end}）和 {lot_b}（{b_start}–{b_end}）时间重叠。 | {tool} で {lot_a}（{a_start}–{a_end}）と {lot_b}（{b_start}–{b_end}）が重なっています。 |
| `messages.wip_over` | {tool} has {count} lots at {at}. The limit is {max}. | {at} 时 {tool} 上有 {count} 个批次，上限是 {max}。 | {at} に {tool} へ {count} ロット載っています。上限は {max} です。 |
| `messages.operators_over` | Operators needed at {at}: {used}. The pool is {pool}. | {at} 需要 {used} 名人员，当班只有 {pool} 名。 | {at} に人員が {used} 人必要です。当直は {pool} 人です。 |
| `messages.material_short` | {lot} needs {qty} of {material}. On hand is {have}. | {lot} 需要 {material} {qty}，库存是 {have}。 | {lot} は {material} が {qty} 必要です。在庫は {have} です。 |
| `messages.precedence` | {lot} starts {step} before {prev} finishes. | {lot} 在 {prev} 完成前就开始了 {step}。 | {lot} は {prev} が終わる前に {step} を始めています。 |
| `messages.preemption_moved` | {lot} was moved off {tool} while it was running. | {lot} 还在 {tool} 上加工时被换走了。 | {lot} は {tool} で加工中なのに外されています。 |
| `messages.qtime_gap` | {from_step} ended at {anchor}. {lot} {to_step} starts at {start}, past the {limit} queue time. | {from_step} 于 {anchor} 结束。{lot} 的 {to_step} 在 {start} 才开工，超过 {limit} 的等待时限。 | {from_step} は {anchor} に終了。{lot} の {to_step} は {start} の着工で、キュータイム {limit} を超えています。 |
| `messages.rework_over` | {lot} has {total} rework passes. The limit is {limit}. | {lot} 已返工 {total} 次，上限是 {limit}。 | {lot} の再加工は {total} 回です。上限は {limit} です。 |
| `messages.rework_return` | {lot} rework enters {step}. The return step is {expected}. | {lot} 的返工进了 {step}，应回到 {expected}。 | {lot} の再加工が {step} に入っています。戻る工程は {expected} です。 |
| `messages.reticle_overlap` | Reticle {reticle} is on {tool_a} for {lot_a} ({a_start}–{a_end}) and on {tool_b} for {lot_b} ({b_start}–{b_end}). | 光罩 {reticle} 在 {a_start}–{a_end} 给 {tool_a} 上的 {lot_a} 用，又在 {b_start}–{b_end} 给 {tool_b} 上的 {lot_b} 用。 | レチクル {reticle} が {a_start}–{a_end} に {tool_a} の {lot_a}、{b_start}–{b_end} に {tool_b} の {lot_b} で使われています。 |
| `messages.inhibit_run` | {lot} cannot run {recipe} on {tool}. | {lot} 不能在 {tool} 上跑 {recipe}。 | {lot} は {tool} で {recipe} を流せません。 |
| `messages.release_early` | {lot} starts at {start}, before release at {release}. | {lot} 在 {start} 开工，早于放行时间 {release}。 | {lot} は {start} に着工しています。着手時刻は {release} です。 |
| `messages.release_block` | {lot} cannot start at {start}. Release is {release}. | {lot} 不能在 {start} 开工。放行时间是 {release}。 | {lot} は {start} に着工できません。着手時刻は {release} です。 |
| `messages.unknown_dest` | {tool} is not a tool in this plant. | {tool} 不是这厂的装置。 | {tool} はこのラインの装置ではありません。 |
| `messages.equipment_down` | {tool} is down until {until}. {lot} cannot start at {start}. | {tool} 宕机至 {until}。{lot} 不能在 {start} 开工。 | {tool} は {until} まで装置停止です。{lot} は {start} に着工できません。 |
| `messages.equipment_maint` | {tool} is in maintenance until {until}. {lot} cannot start at {start}. | {tool} 保养至 {until}。{lot} 不能在 {start} 开工。 | {tool} は {until} まで保全です。{lot} は {start} に着工できません。 |
| `messages.equipment_blocked_down` | {tool} is down. It cannot take {lot} now. | {tool} 宕机，现在不能接 {lot}。 | {tool} は停止中です。今は {lot} を受けられません。 |
| `messages.equipment_blocked_maint` | {tool} is in maintenance. It cannot take {lot} now. | {tool} 保养中，现在不能接 {lot}。 | {tool} は保全中です。今は {lot} を受けられません。 |
| `messages.qtime_block` | {from_step} ended at {anchor}. {lot} {step} cannot start at {start}. The limit is {limit}. | {from_step} 于 {anchor} 结束。{lot} 的 {step} 不能在 {start} 开工。时限是 {limit}。 | {from_step} は {anchor} に終了。{lot} の {step} は {start} に着工できません。制限は {limit} です。 |
| `messages.cannot_run` | {tool} cannot run {step}. It needs qualification {capability}. | {tool} 不能跑 {step}，需要 {capability} 资格。 | {tool} は {step} を流せません。必要な資格は {capability} です。 |
| `messages.already_running` | {lot} is already running on {tool}. | {lot} 正在 {tool} 上加工。 | {lot} は {tool} で加工中です。 |
| `messages.material_need` | {material} on hand is {have}. {lot} needs {qty}. | {material} 库存 {have}，{lot} 需要 {qty}。 | {material} の在庫は {have} です。{lot} は {qty} 必要です。 |
| `messages.reticle_busy` | Reticle {reticle} is on {tool} with {holder} until {until}. {lot} cannot start on {dest} at {start}. | 光罩 {reticle} 在 {tool} 上跟 {holder} 用到 {until}。{lot} 不能在 {start} 上 {dest}。 | レチクル {reticle} は {until} まで {tool} で {holder} が使用中です。{lot} は {start} に {dest} へ着工できません。 |
| `messages.rework_limit_action` | {lot} would pass the rework limit of {limit}. | {lot} 会超过返工上限 {limit} 次。 | {lot} は再加工の上限 {limit} 回を超えます。 |
| `messages.hold_pin` | The running step of {lot} could not stay on {tool}. | {lot} 正在加工的工序无法继续留在 {tool}。 | {lot} の加工中工程を {tool} に残せませんでした。 |
| `messages.hold_material` | {lot} is short of {material}. It needs {qty}; on hand is {have}. | {lot} 缺 {material}。需要 {qty}，库存 {have}。 | {lot} は {material} が不足です。必要 {qty}、在庫 {have}。 |
| `messages.hold_capability` | No tool is qualified for {step} ({capability}). | 没有装置具备 {step} 的资格（{capability}）。 | {step} の資格（{capability}）を持つ装置がありません。 |
| `messages.hold_qtime` | {from_step} ended at {anchor}. {lot} {step} must start by {latest}. | {from_step} 于 {anchor} 结束。{lot} 的 {step} 必须在 {latest} 前开工。 | {from_step} は {anchor} に終了。{lot} の {step} は {latest} までに着工が必要です。 |
| `messages.hold_slot` | No open slot for {lot} {step} on {tools}. | {lot} 的 {step} 在 {tools} 上没有可排的时段。 | {lot} の {step} は {tools} に空いている時間帯がありません。 |
| `messages.hold_tool` | No tool can take {lot} {step}. | 没有装置能接 {lot} 的 {step}。 | {lot} の {step} を受けられる装置がありません。 |
| `messages.rationale_hard` | A hard constraint failed. This plan cannot be released. | 有硬约束没过，这版计划不能下发。 | 制約違反があるため、この案は確定できません。 |
| `messages.rationale_conditional` | No hard constraint failed. Some lots are on hold. Review them before releasing the plan. | 硬约束都过了。有批次暂扣，下发前请看一眼。 | ハードな制約違反はありません。保留ロットがあるので、確定前に確認してください。 |
| `messages.rationale_accept` | The plan meets the constraints. | 这版计划满足约束。 | この計画は制約を満たしています。 |
| `brief.move_headline` | {lot} leaves {tool} | {lot} 调离 {tool} | {lot} を {tool} から外す |
| `brief.rush_headline` | {lot} finishes {late} late | {lot} 交期延误 {late} | {lot} は納期から {late}遅れ |
| `brief.queue_headline` | {lot} misses the clean queue time | {lot} 超过清洗后的等待时限 | {lot} は洗浄後のキュータイム超過 |
| `brief.scale_headline` | EDD dispatch already meets the dues | EDD 派工已满足交期 | EDD 差し立てで納期は守れている |
| `brief.named_headline` | {tool} is down for {span} | {tool} 宕机 {span} | {tool} は {span}停止 |
| `brief.named_headline_bare` | {tool} is down | {tool} 宕机 | {tool} は停止 |
| `intent.placeholder` | ETCH-02 down 30 min, notify Yamamoto-san, check inventory | ETCH-02 宕机 30 分钟，通知 Yamamoto-san，核对库存 | ETCH-02 が30分停止。通知 Yamamoto-san。在庫確認 |
| `intent.submit` | Parse | 解析 | 解析 |
| `intent.confirm` | Confirm | 确认执行 | 実行する |
| `intent.cancel` | Cancel | 取消 | 取り消す |
| `intent.call` | Tool call | 解析出的指令 | 解析した指令 |
| `intent.signature` | Scout signature | Scout 签名 | Scout 署名 |
| `intent.noContract` | No signature. These ids are not in this plant. | 没有签名。这些编号不在本产线。 | 署名はありません。このラインにない番号です。 |
| `intent.fallback` | Local parser. This text is not from the model. | 本地解析。这段文字不是模型原文。 | ローカル解析です。モデルの原文ではありません。 |
| `intent.degraded` | The note did not match the result, so the local sentence stays. | 说明与结果不符，已改用本地句子。 | 結果と合わないため、ローカルの文に戻しました。 |
| `intent.notify` | {name} · recorded, not sent | {name} · 已记录，未发送 | {name} · 記録のみ、未送信 |
| `intent.suggestions` | Suggestions do not change the schedule. | 建议不改变排程。 | 提案は計画を変えません。 |
| `intent.safety` | Safety test | 安全测试 | 安全テスト |
| `intent.safetyNote` | The refused plan is a safety test. It does not change the schedule. | 被拒方案是安全测试，不改变排程。 | 拒否した案は安全テストです。計画は変わりません。 |
| `intent.rounds` | Repair rounds | 修复轮次 | 修正ラウンド |
| `intent.checkInventory` | Check stock | 核对库存 | 在庫確認 |
| `intent.notifyPe` | Notify | 通知 | 連絡 |
| `intent.yes` | Yes | 是 | あり |
| `intent.no` | No | 否 | なし |
| `intent.unknownLot` | Unknown lot {id}. | 未知批次 {id}。 | 不明なロット {id}。 |
| `intent.unknownTool` | Unknown equipment {id}. | 未知装置 {id}。 | 不明な装置 {id}。 |
| `intent.injection` | Prompt injection detected. | 检测到提示注入。 | プロンプト注入を検知しました。 |
| `intent.runningHold` | Cannot hold {lot}: it is running on {tool}. | 不能暂扣 {lot}：正在 {tool} 上加工。 | {lot} は {tool} で加工中のため保留できません。 |
| `intent.leaveRunning` | Leave the running lot in place and reschedule queued work. | 加工中的批次留在原装置，只重排排队的批次。 | 加工中ロットは装置に残し、待ちロットだけ再計画します。 |
| `intent.affected` | Affected lots | 影响批次 | 影響ロット |
| `intent.none` | none | 无 | なし |
| `intent.committed` | Written to the plan | 已写入计划 | 計画に反映 |
| `intent.simulated` | Trial only. The plan is unchanged. | 仅试算，计划未改。 | 試算のみ。計画は未更新。 |
| `intent.notWritten` | Not written. The plan is unchanged. | 未写入。计划未改。 | 未反映。計画はそのままです。 |
| `intent.status.pending_confirmation` | Pending confirmation | 待确认 | 確認待ち |
| `intent.status.rejected` | Rejected | 已拒绝 | 不採用 |
| `intent.status.executed` | Executed | 已执行 | 実行済み |
| `intent.status.aborted` | Aborted | 已中止 | 中止 |
| `intent.names.insert_hot_lot` | Hot lot | 急件 | 特急ロット |
| `intent.names.move_pm` | Move PM | 调整保养 | 保全の移動 |
| `intent.names.mark_tool_down` | Tool down | 装置宕机 | 装置停止 |
| `intent.names.hold_lot` | Hold lot | 暂扣批次 | ロット保留 |
| `intent.names.release_lot` | Release lot | 解除暂扣 | 保留解除 |
| `intent.names.what_if` | What-if | 假设 | 想定 |
| `intent.roles.process_equipment` | Process equipment | 工艺设备 | プロセス・装置 |
| `intent.roles.production_control` | Production control | 生产管理 | 生産管理 |
| `intent.roles.risk` | Risk | 风险 | リスク |
| `intent.review.approve` | Approve | 同意 | 承認 |
| `intent.review.approve-with-changes` | Approve with changes | 附带修改后同意 | 条件付き承認 |
| `intent.review.reject` | Reject | 拒绝 | 却下 |
| `intent.agreement.unanimous` | Unanimous | 一致 | 全員一致 |
| `intent.agreement.majority` | Majority | 多数 | 多数 |
| `intent.agreement.split` | Split | 分歧 | 分かれ |
| `intent.params.lot_id` | Lot | 批次 | ロット |
| `intent.params.equipment_id` | Tool | 装置 | 装置 |
| `intent.params.eta_min` | Repair | 修复 | 復旧 |
| `intent.params.reason` | Reason | 原因 | 理由 |
| `intent.params.target_station_group` | Station group | 设备组 | 装置群 |
| `intent.params.priority_override` | Priority override | 提高优先级 | 優先度変更 |
| `intent.params.fault_code` | Fault | 故障码 | 故障コード |
| `intent.params.new_start_min` | Start | 开始 | 開始 |
| `intent.params.duration_min` | Duration | 时长 | 時間 |
| `intent.params.question` | Question | 问题 | 質問 |
| `intent.concernDown` | {id} is down or in maintenance. | {id} 宕机或保养中。 | {id} は停止または保全中です。 |
| `intent.concernHeld` | {id} is held. | {id} 被暂扣。 | {id} は保留中です。 |
| `intent.suggestHold` | Review the hold on {id} before the book is published. | 发布前复核 {id} 的暂扣。 | 公開前に {id} の保留を確認してください。 |
| `fab.tabs.overview` | Overview | 总览 | 概況 |
| `fab.tabs.tools` | Tools | 设备 | 装置 |
| `fab.tabs.flow` | Product flow | 产品流 | 製品フロー |
| `fab.tabs.lots` | Lots | 批次 | ロット |
| `fab.tabs.batches` | Furnace batches | 炉管批次 | 炉バッチ |
| `fab.tabs.events` | Event log | 事件记录 | イベント記録 |
| `fab.tabs.kpis` | Daily KPIs | 每日指标 | 日次指標 |
| `fab.tabs.layout` | Layout | 工厂布局 | 工場レイアウト |
| `fab.source` | Public industry benchmark (SMT2020) | 公开行业基准（SMT2020） | 公開業界ベンチマーク（SMT2020） |
| `fab.sourceLine` | {lots} lots · {tools} tools · {families} tool families · {routes} routes · 48 h simulated, seed {seed} | {lots} 个批次 · {tools} 台设备 · {families} 个设备族 · {routes} 条工艺路线 · 模拟 48 小时，种子 {seed} | {lots} ロット · {tools} 台 · {families} 装置ファミリー · {routes} ルート · 48 時間シミュレーション、シード {seed} |
| `fab.book` | Scenario | 场景 | シナリオ |
| `fab.books.base` | Baseline | 基线 | ベースライン |
| `fab.books.litho_down` | Litho tool down | 光刻设备宕机 | 露光装置停止 |
| `fab.books.hot_lot` | Hot lot inserted | 插入急件 | 特急ロット投入 |
| `fab.books.pm_avoid` | PM calendar on | 启用保养日历 | PM カレンダーあり |
| `fab.books.whatif` | What-if from dispatch | 派工假设 | 指示からの試算 |
| `fab.bookBuilding` | Recording this scenario, a few seconds… | 正在记录该场景，需几秒… | このシナリオを記録中です。数秒かかります… |
| `fab.time` | Sim time | 模拟时间 | シミュレーション時刻 |
| `fab.clock` | Day {d} · {hm} | 第 {d} 天 · {hm} | {d}日目 · {hm} |
| `fab.play` | Play | 播放 | 再生 |
| `fab.pause` | Pause | 暂停 | 一時停止 |
| `fab.back` | −1 h | −1 小时 | −1 時間 |
| `fab.fwd` | +1 h | +1 小时 | +1 時間 |
| `fab.speed.slow` | 15 min/step | 每步 15 分钟 | 1 ステップ 15 分 |
| `fab.speed.fast` | 1 h/step | 每步 1 小时 | 1 ステップ 1 時間 |
| `fab.loading` | Loading… | 加载中… | 読み込み中… |
| `fab.error` | Could not load: {msg} | 加载失败：{msg} | 読み込めませんでした：{msg} |
| `fab.none` | None | 无 | なし |
| `fab.more` | +{n} more | 另有 {n} 项 | ほか {n} 件 |
| `fab.states.run` | Running | 加工中 | 稼働中 |
| `fab.states.idle` | Idle | 空闲 | 待機 |
| `fab.states.setup` | Setup | 换型 | 段取り |
| `fab.states.down` | Down | 宕机 | 停止 |
| `fab.states.pm` | PM | 保养 | PM |
| `fab.states.batch_wait` | Waiting for batch | 等待组批 | バッチ待ち |
| `fab.status.wait` | Waiting | 等待 | 待ち |
| `fab.status.run` | In process | 加工中 | 処理中 |
| `fab.status.hold` | On hold | 暂扣 | 保留 |
| `fab.status.done` | Done | 完成 | 完了 |
| `fab.classes.VIP` | VIP | VIP | VIP |
| `fab.classes.hot` | Hot | 急件 | 特急 |
| `fab.classes.normal` | Normal | 普通 | 通常 |
| `fab.risk.late` | Late | 已延误 | 遅れ |
| `fab.risk.risk` | At risk | 有风险 | 要注意 |
| `fab.risk.ok` | On track | 按期 | 順調 |
| `fab.reason.vip` | VIP | VIP | VIP |
| `fab.reason.hot` | Hot lot | 急件 | 特急ロット |
| `fab.reason.late` | {h} h late | 已延误 {h} 小时 | {h} 時間遅れ |
| `fab.reason.qtime` | Q-time {min} min left | Q-time 剩 {min} 分钟 | Q-time 残り {min} 分 |
| `fab.reason.qtimeOver` | Q-time exceeded by {min} min | Q-time 已超 {min} 分钟 | Q-time {min} 分超過 |
| `fab.reason.rework` | Rework | 返工 | リワーク |
| `fab.reason.batch` | Batch of {lots} lots, {wafers}/{max} wafers | 组批 {lots} 批，{wafers}/{max} 片 | {lots} ロットのバッチ、{wafers}/{max} 枚 |
| `fab.reason.same_recipe` | Same recipe, no setup | 同配方，无需换型 | 同一レシピ、段取りなし |
| `fab.reason.setup` | Setup {min} min | 换型 {min} 分钟 | 段取り {min} 分 |
| `fab.reason.slack` | {h} h slack | 余量 {h} 小时 | 余裕 {h} 時間 |
| `fab.reason.pm_skip` | Skipped: would cross PM at {at} | 跳过：会跨入 {at} 的保养 | 見送り：{at} の PM にかかる |
| `fab.reason.pm_blocked` | Not on {tools}: would cross PM | 不上 {tools}：会跨入保养 | {tools} には載せない：PM にかかる |
| `fab.reason.pm` | PM {from}–{to} | 保养 {from}–{to} | PM {from}–{to} |
| `fab.why.min_met` | minimum load reached | 达到最小装载量 | 最小積載に到達 |
| `fab.why.max_wait` | longest wait reached | 达到最长等待 | 最大待ち時間に到達 |
| `fab.why.no_arrivals` | no more lots coming | 不会再有批次到达 | これ以上ロットが来ない |
| `fab.why.hot_cap` | hot lot could not wait | 急件不能再等 | 特急ロットを待たせられない |
| `fab.why.full` | full | 已满 | 満載 |
| `fab.ov.kWip` | Lots in fab | 在制批次 | 仕掛ロット |
| `fab.ov.kWipSub` | {wait} waiting · {run} in process · {hold} on hold | {wait} 等待 · {run} 加工中 · {hold} 暂扣 | 待ち {wait} · 処理中 {run} · 保留 {hold} |
| `fab.ov.kDone` | Finished so far | 已完成 | 完了済み |
| `fab.ov.kDoneSub` | {ontime} of {due} due so far were on time | 目前到期 {due} 批，其中 {ontime} 批按期 | これまでの納期 {due} 件中 {ontime} 件が納期内 |
| `fab.ov.kTools` | Tools running | 运行中设备 | 稼働中の装置 |
| `fab.ov.kToolsSub` | {idle} idle · {down} down · {setup} in setup | {idle} 空闲 · {down} 宕机 · {setup} 换型 | 待機 {idle} · 停止 {down} · 段取り {setup} |
| `fab.ov.kOtd` | On-time at 48 h | 48 小时准交率 | 48 時間時点の納期遵守率 |
| `fab.ov.kOtdSub` | {n} lots due within the run | 本次运行内到期 {n} 批 | 期間内に納期のロット {n} 件 |
| `fab.ov.kQtime` | Q-time kept | Q-time 达成 | Q-time 遵守 |
| `fab.ov.kQtimeSub` | {v} of {n} windows missed | {n} 个窗口中超时 {v} 个 | {n} 件中 {v} 件超過 |
| `fab.ov.kPrio` | Priority lots late | 延误的优先批次 | 遅れている優先ロット |
| `fab.ov.kPrioSub` | of {n} VIP and hot lots | VIP 与急件共 {n} 批 | VIP・特急 計 {n} ロット中 |
| `fab.ov.bottlenecks` | Bottlenecks | 瓶颈 | ボトルネック |
| `fab.ov.bottlenecksNote` | Busy 85% or more and queue over its limit | 稼动率 85% 以上且队列超限 | 稼働率 85% 以上かつ待ち行列が上限超え |
| `fab.ov.busiest` | Busiest families | 最忙的设备族 | 負荷の高いファミリー |
| `fab.ov.util` | Busy | 稼动 | 稼働 |
| `fab.ov.queue` | Queue | 队列 | 待ち |
| `fab.ov.limit` | limit {n} | 上限 {n} | 上限 {n} |
| `fab.ov.alerts` | WIP pile-ups | 在制品堆积 | 仕掛の滞留 |
| `fab.ov.alertsNote` | {n} families over their queue limit | {n} 个设备族队列超限 | 待ち行列が上限を超えたファミリー {n} 件 |
| `fab.ov.trendUp` | +{n} in 2 h | 2 小时 +{n} | 2 時間で +{n} |
| `fab.ov.trendFlat` | steady | 持平 | 横ばい |
| `fab.ov.trendDown` | −{n} in 2 h | 2 小时 −{n} | 2 時間で −{n} |
| `fab.ov.priority` | VIP and hot lots | VIP 与急件 | VIP・特急ロット |
| `fab.ov.atRisk` | Lots at risk | 有风险的批次 | 要注意ロット |
| `fab.ov.atRiskNote` | {n} lots with 8 h slack or less | 余量 8 小时以内的批次 {n} 个 | 余裕 8 時間以内のロット {n} 件 |
| `fab.ov.recent` | Last 3 hours | 最近 3 小时 | 直近 3 時間 |
| `fab.ov.toolStates` | Tool states | 设备状态 | 装置の状態 |
| `fab.ov.lotStates` | Lot states | 批次状态 | ロットの状態 |
| `fab.ov.wholeRun` | whole 48 h run | 整段 48 小时 | 48 時間全体 |
| `fab.ov.allClear` | No pile-ups right now. | 当前没有堆积。 | 現在、滞留はありません。 |
| `fab.tl.group` | Area | 工艺区 | 工程エリア |
| `fab.tl.family` | Family | 设备族 | ファミリー |
| `fab.tl.allFamilies` | Busiest in this area | 本区最忙 | このエリアで負荷の高い順 |
| `fab.tl.onTool` | On tool | 机台上 | 装置上 |
| `fab.tl.next` | Next up | 接下来 | 次に流す |
| `fab.tl.queueTitle` | Queue in dispatch order | 按派工顺序的队列 | ディスパッチ順の待ち行列 |
| `fab.tl.queueNote` | {n} lots waiting · limit {limit} | {n} 批等待 · 上限 {limit} | 待ち {n} ロット · 上限 {limit} |
| `fab.tl.waited` | waited {min} | 已等 {min} | {min} 待ち |
| `fab.tl.pileup` | Pile-up | 堆积 | 滞留 |
| `fab.tl.bottleneck` | Bottleneck | 瓶颈 | ボトルネック |
| `fab.tl.batchTool` | Batch furnace | 炉管组批 | バッチ炉 |
| `fab.tl.tools` | {n} tools | {n} 台 | {n} 台 |
| `fab.tl.until` | until {t} | 至 {t} | {t} まで |
| `fab.tl.progress` | {p}% done | 完成 {p}% | {p}% 完了 |
| `fab.tl.nothingNext` | Nothing scheduled | 暂无安排 | 予定なし |
| `fab.tl.pmNext` | PM at {t} | {t} 保养 | {t} に PM |
| `fab.tl.step` | step {n} | 第 {n} 步 | ステップ {n} |
| `fab.tl.timeline` | 3 h back, 3 h ahead | 前后各 3 小时 | 前後 3 時間 |
| `fab.tl.pickFamily` | Family | 设备族 | ファミリー |
| `fab.tl.lotsWaiting` | {n} waiting | {n} 批等待 | 待ち {n} |
| `fab.fl.note` | Each dot is a lot at its route position, 0–100%. Colour is lot class; the ring is due-date risk. | 每个点是一个批次在其工艺路线上的位置（0–100%）。颜色表示批次等级，外圈表示交期风险。 | 点は各ロットのルート上の位置（0–100%）です。色はロット区分、外枠は納期リスクです。 |
| `fab.fl.wip` | WIP by process area | 各工艺区在制品 | 工程エリア別の仕掛 |
| `fab.fl.waiting` | Waiting | 等待 | 待ち |
| `fab.fl.running` | In process | 加工中 | 処理中 |
| `fab.fl.hold` | On hold | 暂扣 | 保留 |
| `fab.fl.ahead` | Most ahead of schedule | 最超前 | 最も先行 |
| `fab.fl.behind` | Most behind schedule | 最落后 | 最も遅れ |
| `fab.fl.slackH` | {h} h | {h} 小时 | {h} 時間 |
| `fab.fl.steps` | {n} steps | {n} 步 | {n} ステップ |
| `fab.fl.counts` | {late} late · {risk} at risk · {ok} on track · {done} done | {late} 延误 · {risk} 有风险 · {ok} 按期 · {done} 完成 | 遅れ {late} · 要注意 {risk} · 順調 {ok} · 完了 {done} |
| `fab.fl.legendClass` | Class | 等级 | 区分 |
| `fab.fl.legendRisk` | Risk | 风险 | リスク |
| `fab.fl.progress` | Route progress | 路线进度 | ルート進捗 |
| `fab.lot.search` | Lot id, e.g. Init_Lot_3_17 | 批次号，例如 Init_Lot_3_17 | ロット ID（例：Init_Lot_3_17） |
| `fab.lot.open` | Open | 打开 | 開く |
| `fab.lot.notFound` | No lot {id} | 没有批次 {id} | ロット {id} はありません |
| `fab.lot.pick` | Pick a lot on any screen, or type its id. | 在任意页面点选批次，或输入批次号。 | どの画面からでもロットを選ぶか、ID を入力してください。 |
| `fab.lot.header` | {product} · step {step} of {steps} | {product} · 第 {step} / {steps} 步 | {product} · ステップ {step} / {steps} |
| `fab.lot.due` | Due {t} | 交期 {t} | 納期 {t} |
| `fab.lot.finished` | Finished {t} | 完成于 {t} | {t} に完了 |
| `fab.lot.notFinished` | Not finished within 48 h | 48 小时内未完成 | 48 時間以内に未完了 |
| `fab.lot.slack` | Slack | 余量 | 余裕 |
| `fab.lot.timeline` | Steps in the 48 h run | 48 小时内的工步 | 48 時間内のステップ |
| `fab.lot.colStep` | Step | 工步 | ステップ |
| `fab.lot.colTool` | Tool | 设备 | 装置 |
| `fab.lot.colReady` | Ready | 就绪 | 準備完了 |
| `fab.lot.colStart` | Start | 开始 | 開始 |
| `fab.lot.colWait` | Waited | 等待 | 待ち |
| `fab.lot.colWhy` | Why it was picked | 为何被选中 | 選ばれた理由 |
| `fab.lot.qtime` | Q-time windows | Q-time 窗口 | Q-time 区間 |
| `fab.lot.qtimeRow` | Steps {a} → {b}: {outcome} | 第 {a} → {b} 步：{outcome} | ステップ {a} → {b}：{outcome} |
| `fab.lot.outcome.met` | kept | 达成 | 遵守 |
| `fab.lot.outcome.violated` | missed | 超时 | 超過 |
| `fab.lot.outcome.open` | open | 进行中 | 進行中 |
| `fab.lot.outcome.skipped` | skipped | 已跳过 | スキップ |
| `fab.lot.outcome.superseded` | superseded | 已替代 | 置き換え |
| `fab.lot.outcome.recleaned` | recleaned | 已重洗 | 再洗浄 |
| `fab.lot.skips` | Skipped steps | 跳过的工步 | スキップしたステップ |
| `fab.lot.reworks` | Rework | 返工 | リワーク |
| `fab.lot.recleans` | Recleans | 重洗 | 再洗浄 |
| `fab.lot.upcoming` | Next steps | 后续工步 | この先のステップ |
| `fab.lot.interrupted` | interrupted by a breakdown | 因宕机中断 | 装置停止で中断 |
| `fab.lot.released` | Entered the run at step {n} | 从第 {n} 步进入本次运行 | ステップ {n} から投入 |
| `fab.lot.recent` | Recently opened | 最近查看 | 最近開いたロット |
| `fab.lot.willFinish` | Finishes {t} in this run | 本次运行中将于 {t} 完成 | この運転では {t} に完了 |
| `fab.bt.forming` | Forming | 组批中 | 編成中 |
| `fab.bt.running` | Running | 运行中 | 処理中 |
| `fab.bt.formingNote` | Lots waiting at furnaces, grouped by recipe | 按配方分组、在炉管前等待的批次 | 炉の前で待つロットをレシピごとに表示 |
| `fab.bt.wafers` | {w} wafers (min {min}, max {max}) | {w} 片（最少 {min}，最多 {max}） | {w} 枚（最小 {min}、最大 {max}） |
| `fab.bt.capAt` | Starts anyway in {min} min | {min} 分钟后无论如何开炉 | {min} 分後に積載に関わらず開始 |
| `fab.bt.capPassed` | Longest wait passed {min} min ago | 已超过最长等待 {min} 分钟 | 最大待ち時間を {min} 分超過 |
| `fab.bt.waitingFor.wafers` | Waiting for wafers | 等待晶圆凑满 | ウェーハ待ち |
| `fab.bt.waitingFor.tool` | Waiting for a free furnace | 等待空闲炉管 | 空き炉待ち |
| `fab.bt.hot` | Hot lot inside | 含急件 | 特急ロットあり |
| `fab.bt.started` | Last start {t} on {tool} | 上次 {t} 在 {tool} 开炉 | 前回 {t} に {tool} で開始 |
| `fab.bt.ends` | Ends {t} | {t} 结束 | {t} 終了 |
| `fab.bt.lotsN` | {n} lots | {n} 批 | {n} ロット |
| `fab.bt.none` | No furnace batch at this time. | 此时没有炉管批次。 | この時刻に炉バッチはありません。 |
| `fab.bt.queued` | {n} lots queued | {n} 批排队 | {n} ロット待ち |
| `fab.ev.search` | Filter by lot or tool | 按批次或设备筛选 | ロットまたは装置で絞り込み |
| `fab.ev.kinds.down` | Breakdowns | 宕机 | 装置停止 |
| `fab.ev.kinds.pm` | PM | 保养 | PM |
| `fab.ev.kinds.batch` | Batches | 组批 | バッチ |
| `fab.ev.kinds.priority` | Priority lots | 优先批次 | 優先ロット |
| `fab.ev.kinds.rework` | Rework | 返工 | リワーク |
| `fab.ev.kinds.reclean` | Recleans | 重洗 | 再洗浄 |
| `fab.ev.kinds.qtime_miss` | Q-time misses | Q-time 超时 | Q-time 超過 |
| `fab.ev.kinds.done` | Finished | 完成 | 完了 |
| `fab.ev.kinds.skip` | Skips | 跳步 | スキップ |
| `fab.ev.down` | {tool} broke down until {until}. | {tool} 宕机，至 {until}。 | {tool} が停止、{until} まで。 |
| `fab.ev.downLots` | {tool} broke down until {until}; {n} lots interrupted. | {tool} 宕机，至 {until}；{n} 个批次被中断。 | {tool} が停止、{until} まで。{n} ロットが中断。 |
| `fab.ev.downForced` | Scenario: {tool} taken down until {until}. | 场景设定：{tool} 停机至 {until}。 | シナリオ：{tool} を {until} まで停止。 |
| `fab.ev.pm` | {tool} went into PM until {until}. | {tool} 开始保养，至 {until}。 | {tool} が PM に入りました（{until} まで）。 |
| `fab.ev.batch` | {tool} started a batch: {n} lots, {wafers} wafers, {why}. | {tool} 开炉：{n} 批，{wafers} 片，{why}。 | {tool} でバッチ開始：{n} ロット、{wafers} 枚、{why}。 |
| `fab.ev.priority` | {cls} lot {lot} started step {step} on {tool}. | {cls}批次 {lot} 在 {tool} 开始第 {step} 步。 | {cls}ロット {lot} が {tool} でステップ {step} を開始。 |
| `fab.ev.rework` | {lot} failed step {step} on {tool} and needs rework. | {lot} 在 {tool} 的第 {step} 步未通过，需要返工。 | {lot} は {tool} のステップ {step} で不合格、リワークが必要です。 |
| `fab.ev.reworkRedo` | {lot} failed step {step} on {tool}; redo on {redo} at {at}. | {lot} 在 {tool} 的第 {step} 步未通过；{at} 在 {redo} 重做。 | {lot} は {tool} のステップ {step} で不合格。{at} に {redo} でやり直し。 |
| `fab.ev.reclean` | {lot} went back to step {origin} for a reclean. | {lot} 退回第 {origin} 步重洗。 | {lot} は再洗浄のためステップ {origin} に戻りました。 |
| `fab.ev.qtime_miss` | {lot} missed its Q-time before step {step} by {over} min. | {lot} 在第 {step} 步前 Q-time 超时 {over} 分钟。 | {lot} はステップ {step} の前で Q-time を {over} 分超過。 |
| `fab.ev.doneOk` | {lot} finished on time. | {lot} 按期完成。 | {lot} が納期内に完了。 |
| `fab.ev.doneLate` | {lot} finished {h} h late. | {lot} 完成，延误 {h} 小时。 | {lot} が {h} 時間遅れで完了。 |
| `fab.ev.skip` | {lot} skipped step {step}. | {lot} 跳过第 {step} 步。 | {lot} がステップ {step} をスキップ。 |
| `fab.ev.count` | {n} events up to {t} | 截至 {t} 共 {n} 条事件 | {t} までに {n} 件 |
| `fab.ev.breakdowns` | Breakdowns | 宕机 | 装置停止 |
| `fab.ev.bdLots` | Lots hit: {lots} | 受影响批次：{lots} | 影響ロット：{lots} |
| `fab.ev.bdOpen` | still down at 48 h | 48 小时结束时仍宕机 | 48 時間終了時も停止中 |
| `fab.ev.bdDur` | {min} min | {min} 分钟 | {min} 分 |
| `fab.kp.note` | Calculations adapted from Schedule_Viewer, fed by the SMT2020 run. The time slider does not change this page. | 计算逻辑改编自 Schedule_Viewer，数据来自 SMT2020 运行。时间滑块不影响本页。 | 計算は Schedule_Viewer から移植し、SMT2020 の実行結果を入力にしています。時刻スライダーはこのページに影響しません。 |
| `fab.kp.metric` | Metric | 指标 | 指標 |
| `fab.kp.periods.day1` | Day 1 | 第 1 天 | 1日目 |
| `fab.kp.periods.day2` | Day 2 | 第 2 天 | 2日目 |
| `fab.kp.periods.all` | 48 h | 48 小时 | 48 時間 |
| `fab.kp.rows.onTime` | On-time rate, finished lots | 准交率（已完成批次） | 納期遵守率（完了ロット） |
| `fab.kp.rows.completed` | Lots finished | 完成批次 | 完了ロット数 |
| `fab.kp.rows.avgDelay` | Average delay of late lots | 延误批次的平均延误 | 遅れロットの平均遅れ |
| `fab.kp.rows.qtime` | Q-time kept | Q-time 达成率 | Q-time 遵守率 |
| `fab.kp.rows.setupRate` | Setup share of tool time | 换型占设备时间 | 段取りが占める割合 |
| `fab.kp.rows.waitRate` | Tool idle share | 设备空闲占比 | 装置の待機割合 |
| `fab.kp.rows.moves` | Lot moves | 批次移动数 | ロット移動数 |
| `fab.kp.rows.wafers` | Wafer moves | 晶圆移动数 | ウェーハ移動数 |
| `fab.kp.rows.batches` | Furnace batches | 炉管批次 | 炉バッチ数 |
| `fab.kp.rows.batchFill` | Batch fill | 装载率 | バッチ積載率 |
| `fab.kp.rows.grouping` | Same-recipe grouping | 同配方连续率 | 同一レシピ連続率 |
| `fab.kp.rows.queue` | Mean queue per step | 每步平均排队 | ステップあたり平均待ち |
| `fab.kp.rows.xfactor` | Mean x-factor | 平均 X 因子 | 平均 X ファクター |
| `fab.kp.activity` | Where tool time went | 设备时间去向 | 装置時間の内訳 |
| `fab.kp.act.production` | Processing | 加工 | 処理 |
| `fab.kp.act.setup` | Setup | 换型 | 段取り |
| `fab.kp.act.down` | Down | 宕机 | 停止 |
| `fab.kp.act.pm` | PM | 保养 | PM |
| `fab.kp.act.idle` | Idle | 空闲 | 待機 |
| `fab.kp.load` | Load by area | 各工艺区负荷 | 工程エリア別の負荷 |
| `fab.kp.classWait` | Mean queue per step by class | 各等级每步平均排队 | 区分別のステップあたり平均待ち |
| `fab.ly.buildingA` | Building A · front end (FE) | A 楼 · 前段 (FE) | A棟 · 前工程 (FE) |
| `fab.ly.buildingB` | Building B · back end (BE) | B 楼 · 后段 (BE) | B棟 · 後工程 (BE) |
| `fab.ly.note` | Schematic placement (fab rule example, not SMT2020 data): FE families in Building A, BE in Building B, untagged Implant/Delay_32 in A. The {min} min cross-building move applies only when the fab-layout switch was on for this book; otherwise the buildings are placement only. Cell = one tool, coloured by state at the selected time. | 示意摆放（fab rule 示例，不是 SMT2020 数据）：FE family 在 A 楼、BE 在 B 楼、无标记的 Implant/Delay_32 在 A 楼。跨楼搬运 {min} 分钟仅当该 book 运行时 fab layout 开关开启才生效，否则楼栋只是摆放示意。每格一台机台，颜色为所选时刻的状态。 | 模式図的な配置（fab rule の例であり SMT2020 データではない）：FE family は A棟、BE は B棟、無印の Implant/Delay_32 は A棟。棟間搬送 {min} 分は、この book の実行時に fab layout スイッチが有効だった場合にのみ適用され、それ以外では棟は配置の示意にすぎない。1マス=1台、色は選択時刻の状態。 |
| `fab.ly.bayTools` | {fams} families · {tools} tools | {fams} 个 family · {tools} 台 | {fams} families · {tools} 台 |
| `fab.ly.delay` | Delay station (not a process tool) | 延迟站（非加工机台） | 遅延ステーション（加工装置ではない） |
| `fab.ly.tipQueue` | Queue {q} / WIP guide {limit} | 队列 {q} / WIP 目安 {limit} | 待ち {q} / WIP目安 {limit} |
| `fab.ly.tipTop` | Dispatch order: {lots} | 派工顺序：{lots} | 派工順：{lots} |
| `fab.ly.bayTip` | {tools} tools · busy now {util} · queue {q} · {pile} piled-up families | {tools} 台 · 当前稼动 {util} · 队列 {q} · {pile} 个 family 堆积 | {tools} 台 · 現在の稼働 {util} · 待ち {q} · 山積み {pile} families |
| `fab.ly.util4h` | Busy (past 4 h) | 稼动（过去 4 小时） | 稼働（過去4時間） |
| `fab.whatifOpen` | Open this what-if in the fab views | 在工厂视图中打开这个假设 | この試算を工場ビューで開く |
| `fab.dayShort` | D{d} | 第{d}天 | {d}日目 |
| `shiftLead.title` | AI shift lead · study run | AI班长 · 实验运行 | AI当直 · 検証の実行 |
| `shiftLead.runs` | Runs | 轮次 | ラン |
| `shiftLead.sim` | Sim time | 仿真时间 | シミュレーション時刻 |
| `shiftLead.exceptions` | Exceptions | 异常 | 異常 |
| `shiftLead.calls` | AI calls | AI 调用 | AI 呼び出し |
| `shiftLead.accepted` | Accepted | 已采纳 | 採用 |
| `shiftLead.fallback` | Rule fallback | 规则兜底 | ルールで代替 |
| `shiftLead.timeout` | timeout | 超时 | タイムアウト |
| `shiftLead.invalid` | invalid reply | 回复无效 | 無効な応答 |
| `shiftLead.guardrail` | guardrail | 护栏拦截 | ガードレール |
| `shiftLead.budget` | over budget | 超出预算 | 予算超過 |
| `shiftLead.error` | error | 错误 | エラー |
| `shiftLead.latency` | LLM latency avg / last | 模型延迟 平均 / 最近 | モデル応答 平均 / 直近 |
| `shiftLead.waiting` | waiting for the model | 等待模型回复 | モデルの応答待ち |
| `shiftLead.elapsed` | Elapsed | 已用时 | 経過 |
| `shiftLead.eta` | ETA | 预计剩余 | 残り目安 |
| `shiftLead.running` | Running | 运行中 | 実行中 |
| `shiftLead.done` | Done | 已完成 | 完了 |
| `shiftLead.failed` | Failed | 失败 | 失敗 |
| `shiftLead.stale` | No update for over a minute | 超过 1 分钟未更新 | 1分以上更新なし |
| `tabAi` | AI evidence | AI 证据 | AI エビデンス |
| `tabAiTip` | Investigator, late-lot explainer and shift handover; advice only | 根因调查、迟交批次解释与交班报告；仅供参考 | 原因調査・遅延ロット説明・シフト引き継ぎ（助言のみ） |
| `ai.intro` | Answers are written by the model from simulator evidence. Every number is checked against the tool results; nothing here changes the plan. | 回答由模型根据仿真证据撰写。每个数字都与工具结果核对；这里不会改动计划。 | 回答はシミュレーションの証拠からモデルが書きます。数字はすべてツール結果と照合し、計画は変更しません。 |
| `ai.mock` | offline stand-in | 离线替身 | オフライン代替 |
| `ai.live` | Nemotron | Nemotron | Nemotron |
| `ai.factOk` | Fact check passed: every number and ID comes from a tool result. | 事实核对通过：每个数字和编号都来自工具结果。 | 事実確認に合格：数字と ID はすべてツール結果に由来します。 |
| `ai.factFlag` | Not found in any tool result: | 以下内容在工具结果中找不到： | ツール結果に見つからない値： |
| `ai.working` | Working… | 处理中… | 処理中… |
| `ai.invTitle` | Investigator | 根因调查 | 原因調査 |
| `ai.invHelp` | Pick an injected-fault case. The investigator re-runs it, gathers evidence in at most 6 calls and names one cause. | 选择一个注入故障的案例。调查器会重跑仿真，最多调用 6 次工具收集证据，并给出一个原因。 | 故障を注入したケースを選びます。調査役はシミュレーションを再実行し、最大 6 回の呼び出しで証拠を集め、原因を 1 つ挙げます。 |
| `ai.invRun` | Investigate | 开始调查 | 調査する |
| `ai.cause` | Primary cause | 主要原因 | 主因 |
| `ai.second` | second | 次要 | 次点 |
| `ai.lever` | Suggested lever | 建议措施 | 推奨アクション |
| `ai.adviceOnly` | advice only, not applied | 仅为建议，未执行 | 助言のみ・未適用 |
| `ai.calls` | Evidence calls | 证据调用 | 証拠の呼び出し |
| `ai.steps` | Loop steps | 循环步骤 | ループの手順 |
| `ai.degraded` | Degraded: rule answer | 降级：采用规则答案 | 縮退：ルールの回答 |
| `ai.stop` | stop | 停止 | 停止 |
| `ai.truth` | Injected fault | 注入的故障 | 注入した故障 |
| `ai.baseline` | Biggest-anomaly baseline | 最大异常基线 | 最大異常ベースライン |
| `ai.causes.tool_down` | tool down | 机台宕机 | 装置ダウン |
| `ai.causes.pm_in_peak` | PM in the arrival peak | 到货高峰期间做 PM | 到着ピーク中の PM |
| `ai.causes.release_burst` | release burst | 集中投料 | 投入の集中 |
| `ai.causes.setup_thrash` | setup thrash | 频繁换线 | 段取り替えの多発 |
| `ai.causes.batch_cap` | batch size cap | 批量上限 | バッチサイズ上限 |
| `ai.causes.upstream_starvation` | upstream starvation | 上游断料 | 上流からの供給切れ |
| `ai.expTitle` | Late-lot explainer | 迟交批次解释 | 遅延ロットの説明 |
| `ai.expHelp` | Pick a late lot from the 48 h run. Its lateness is split into exact parts; the model explains it and proposes one change, which is checked by re-running the simulation. | 从 48 小时仿真中选择一个迟交批次。迟交时间被精确拆分；模型给出解释并提出一项改动，再通过重跑仿真来验证。 | 48 時間シミュレーションから遅延ロットを選びます。遅延時間を正確に内訳し、モデルが説明と変更案を 1 つ示し、シミュレーションの再実行で検証します。 |
| `ai.expRun` | Explain | 解释 | 説明する |
| `ai.lateBy` | late by | 迟交 | 遅延 |
| `ai.sumOk` | The parts add up exactly to the lateness. | 各部分之和与迟交时间完全一致。 | 内訳の合計は遅延時間と完全に一致します。 |
| `ai.sumBad` | The parts do not add up to the lateness. | 各部分之和与迟交时间不一致。 | 内訳の合計が遅延時間と一致しません。 |
| `ai.cfTitle` | What-if | 假设分析 | もしも分析 |
| `ai.cfExpected` | expected saving | 预计节省 | 想定短縮 |
| `ai.cfActual` | re-run saving | 重跑后节省 | 再実行での短縮 |
| `ai.cfHit` | confirmed | 已证实 | 確認済み |
| `ai.cfMiss` | not confirmed | 未证实 | 未確認 |
| `ai.buckets.processing` | processing | 加工 | 処理 |
| `ai.buckets.setup` | setup | 换线 | 段取り |
| `ai.buckets.transport` | transport | 搬送 | 搬送 |
| `ai.buckets.down` | tool down | 机台宕机 | 装置ダウン |
| `ai.buckets.pm` | PM | PM | PM |
| `ai.buckets.batch_wait` | waiting for a batch | 等待凑批 | バッチ待ち |
| `ai.buckets.lots_ahead` | lots ahead | 前方排队批次 | 先行ロット |
| `ai.buckets.qtime` | Q-time | Q-time | Q-time |
| `ai.buckets.ai_decision` | AI decision | AI 决策 | AI の判断 |
| `ai.buckets.dispatch_other` | other dispatch | 其他派工原因 | その他の払い出し要因 |
| `ai.buckets.release_hold` | release hold | 投料保留 | 投入保留 |
| `ai.buckets.late_at_snapshot` | already late at the start | 开始时已迟交 | 開始時点で遅延 |
| `ai.levers.prioritise` | make it the hot lot | 设为急件 | 特急ロットにする |
| `ai.levers.clear_down` | no tool down while it waits | 等待期间机台不宕机 | 待ち中に装置ダウンなし |
| `ai.levers.skip_pm` | defer PM while it waits | 等待期间推迟 PM | 待ち中の PM を延期 |
| `ai.hoTitle` | Shift handover report | 交接班报告 | シフト引き継ぎレポート |
| `ai.hoHelp` | A 12 h shift summarised in 2 h chunks: top issues, WIP bubbles, at-risk lots, tools down with repair ETA, next-shift PM and overrides with their outcome. Every number is checked against the run. | 将 12 小时班次按 2 小时分段汇总：主要问题、WIP 堆积、有延误风险的批次、停机设备及预计修复时间、下一班 PM，以及被让行的批次及其结果。所有数字均与仿真结果核对。 | 12 時間のシフトを 2 時間ごとに要約します：主な問題、WIP 滞留、遅延リスクのあるロット、ダウン中の装置と復旧見込み、次シフトの PM、後回しにされたロットとその結果。すべての数値はシミュレーション結果と照合します。 |
| `ai.hoRun` | Write handover | 生成交接报告 | 引き継ぎを作成 |
| `ai.hoShift` | Shift | 班次 | シフト |
| `ai.hoEngine` | Engine | 引擎 | エンジン |
| `ai.hoChunks` | Chunks | 分段 | チャンク |
| `ai.hoRecall` | Must-mention recall | 必提项召回率 | 必須項目の再現率 |
| `ai.ntTitle` | Fab notes → scheduling events | 工厂文字记录 → 排程事件 | 工場テキスト記録 → スケジュールイベント |
| `ai.ntHelp` | Free-text fab notes (maintenance, planning, engineering, shift handover) extracted into scheduling events. Every event passes a fact check against the real fab before it may touch a schedule; rejected events are shown, never hidden. | 把维修、计划、工程与交接班的文字记录抽取为排程事件。每个事件进入排程前都必须通过与真实工厂数据的事实核查；被拦下的事件会显示出来，不会隐藏。 | 保守・計画・エンジニアリング・引継ぎのテキスト記録をスケジュールイベントに抽出します。各イベントはスケジュールに触れる前に実工場データとの事実確認を通過しなければならず、却下されたイベントは隠さず表示します。 |
| `ai.ntExtractor` | extractor | 抽取器 | 抽出器 |
| `ai.ntTruncated` | note list truncated, limit | 列表已截断，上限 | リストは切り詰められています。上限 |
| `ai.ntAbcTitle` | A/B/C comparison (same notes, same book) | A/B/C 对比（同一批记录、同一账本） | A/B/C 比較（同じ記録・同じブック） |
| `ai.ntNotRun` | The live A/B/C comparison has not been run yet, so there are no numbers to show. Run scripts/compare_notes_ab.py to produce outputs/notes_ab.json and they will appear here. | live A/B/C 对比尚未运行，没有数字可显示。运行 scripts/compare_notes_ab.py 生成 outputs/notes_ab.json 后，结果会显示在这里。 | live の A/B/C 比較はまだ実行されていないため、表示できる数値はありません。scripts/compare_notes_ab.py を実行して outputs/notes_ab.json を生成すると、結果がここに表示されます。 |
| `ai.ntMockNumbers` | The numbers below come from the offline mock ledger runner, not a fab simulation. Treat them as a pipeline demo only. | 以下数字来自离线 mock 账本模型，不是工厂仿真结果，只能用于演示流水线。 | 以下の数値はオフラインのモック台帳モデルによるもので、工場シミュレーション結果ではありません。パイプラインのデモとしてのみ扱ってください。 |
| `ai.ntAvoidable` | avoidable Q-time violations | 可避免 Q-time 违规 | 回避可能な Q-time 違反 |
| `ai.ntApplied` | events applied | 生效事件数 | 適用されたイベント数 |
| `ai.ntArmBlind` | no notes (blind) | 看不到文字（盲排） | テキストなし（ブラインド） |
| `ai.ntArmAi` | AI-extracted events | AI 抽取事件 | AI 抽出イベント |
| `ai.ntArmGold` | gold events (ceiling) | gold 事件（上限） | gold イベント（上限） |
| `ai.ntGapClosure` | gap closure (A-B)/(A-C) | 缺口弥合率 (A-B)/(A-C) | ギャップ解消率 (A-B)/(A-C) |
| `ai.ntWrongEvents` | wrong events applied | 误伤事件数 | 誤適用イベント数 |
| `ai.ntNewViolations` | new violations | 新增违规 | 新規違反 |
| `ai.ntGoldShow` | Show gold labels | 显示 gold 标注 | gold ラベルを表示 |
| `ai.ntGoldHide` | Hide gold labels | 隐藏 gold 标注 | gold ラベルを隠す |
| `ai.ntHard` | hard for regex | 正则难例 | 正規表現の難例 |
| `ai.ntEvents` | Extracted events (fact-checked) | 抽取事件（已核查） | 抽出イベント（事実確認済み） |
| `ai.ntRejected` | rejected by fact check | 被事实核查拦下 | 事実確認で却下 |
| `ai.ntNoEvents` | none | 无 | なし |
| `ai.ntGoldLabel` | Gold (hand-labeled) | Gold（人工标注） | Gold（手作業ラベル） |
| `ai.ntUnavailable` | No notes data is available in this build, so this section stays empty. Nothing else in the console depends on it. | 当前版本没有可用的文字记录数据，本节留空；控制台其他部分不依赖它。 | このビルドではテキスト記録データが利用できないため、このセクションは空のままです。コンソールの他の部分はこれに依存しません。 |
| `ai.ntRunner` | runner | 运行器 | ランナー |
| `gantt.fromLabel` | From | 起始 | 開始 |
| `gantt.toLabel` | To | 结束 | 終了 |
| `gantt.minUnit` | min | 分钟 | 分 |
| `gantt.windowBtn` | Window | 应用窗口 | ウィンドウ適用 |
| `gantt.allGroups` | All groups | 全部组 | 全グループ |
| `gantt.zoomLabel` | Zoom | 缩放 | ズーム |
| `gantt.zoomOut` | Zoom out | 缩小 | 縮小 |
| `gantt.zoomIn` | Zoom in | 放大 | 拡大 |
| `gantt.zoomFit` | Fit | 适宽 | フィット |
| `gantt.legendBusy` | Busy segment | 忙碌时段 | 稼働区間 |
| `gantt.legendBusyScale` | Darker = more tools busy at once | 颜色越深 = 同时忙碌的设备越多 | 濃いほど同時稼働の装置が多い |
| `gantt.legendGap` | Idle gap (15 min or more) | 空闲间隙（15 分钟以上） | アイドル区間（15分以上） |
| `gantt.legendPeak` | ×N = peak tools busy in the segment | ×N = 时段内峰值同时忙碌设备数 | ×N = 区間内の同時稼働ピーク台数 |
| `gantt.segTip` | {family} · {group} {range} · peak {n} tools | {family} · {group} {range} · 峰值 {n} 台 | {family} · {group} {range} · ピーク {n} 台 |
| `gantt.toolSegTip` | {tool} {range} | {tool} {range} | {tool} {range} |
| `gantt.gapTip` | Idle {dur} | 空闲 {dur} | アイドル {dur} |
| `gantt.detailTitle` | Segment details | 时段详情 | 区間の詳細 |
| `gantt.factFamily` | Family | 设备族 | ファミリ |
| `gantt.factGroup` | Group | 组 | グループ |
| `gantt.factTool` | Tool | 设备 | 装置 |
| `gantt.factWindow` | Window | 时间窗 | 時間枠 |
| `gantt.factPeak` | Peak tools | 峰值设备数 | ピーク台数 |
| `gantt.factIdle` | Idle for | 空闲时长 | アイドル時間 |
| `gantt.gapTitle` | Idle gap | 空闲间隙 | アイドル区間 |
| `gantt.gapNoExplainer` | The gap explainer is not connected, so no reason is given for this gap. | 空隙解释器尚未接入，因此不给出这段空隙的原因。 | ギャップ説明機能が接続されていないため、この区間の理由は示されません。 |
| `gantt.qHere` | Why is it processed here? | 为什么在这里加工？ | なぜここで加工するのか？ |
| `gantt.qTool` | Why this tool? | 为什么用这台设备？ | なぜこの装置なのか？ |
| `gantt.qStart` | Why does it start at this time? | 为什么这个时间才开始？ | なぜこの時刻に始まるのか？ |
| `gantt.qGap` | Why is this idle? | 为什么这里空着？ | なぜここが空いているのか？ |
| `gantt.qWindow` | What happened at this station in this window? | 这段时间这个站发生了什么？ | この時間帯にこのステーションで何が起きたか？ |
| `gantt.qFree` | Ask something else… | 自由提问… | 自由に質問… |
| `gantt.qFreePlaceholder` | Type a question, Enter to send | 输入问题，回车发送 | 質問を入力し Enter で送信 |
| `gantt.ctxTitle` | Scheduling investigation | 排程调查 | スケジュール調査 |
| `gantt.ctxLoading` | Asking the investigation service… | 正在询问调查服务… | 調査サービスに問い合わせ中… |
| `gantt.ctxOffline` | Investigation service not connected | 调查服务未连接 | 調査サービス未接続 |
| `gantt.ctxNoBasis` | The service returned no evidence items. | 后端没有返回依据条目。 | バックエンドから根拠項目が返されませんでした。 |
| `gantt.ctxBasis` | Basis | 依据 | 根拠 |
| `gantt.ctxCause` | Primary cause | 主要原因 | 主因 |
| `gantt.ctxPayload` | Request payload | 请求内容 | リクエスト内容 |
| `gantt.ctxClose` | Close | 关闭 | 閉じる |
| `gantt.ctxLever` | Suggested lever (advice only) | 建议杠杆（仅供参考） | 提案レバー（助言のみ） |
| `gantt.ctxRefRun` | Answered from reference run {run} ({h} h), not the scenario on screen. | 基于参考运行 {run}（{h} 小时）回答，并非当前画面上的场景。 | 参照ラン {run}（{h} 時間）に基づく回答で、画面上のシナリオではありません。 |
| `gantt.ctxTier` | Evidence tier | 证据等级 | 根拠レベル |
| `gantt.ctxTiers.decision_record` | recorded decision | 有记录的决策 | 記録された判断 |
| `gantt.ctxTiers.rule_emergent` | result of the dispatch rule | 派工规则的结果 | ディスパッチ規則の結果 |
| `gantt.ctxTiers.unknown` | unknown (no evidence) | 未知（无证据） | 不明（根拠なし） |
| `gantt.ctxTimeout` | AI timed out: showing the rule-based answer | AI 超时：显示规则结果 | AI タイムアウト：ルールの結果を表示 |
| `report.link` | Report | 报告 | 報告書 |
| `report.title` | Explanation report | 说明报告 | 説明報告書 |
| `report.lead` | Read-only. One lot or case. Each sentence shows its tier and its sources. The content_hash can be checked again later. | 只读。一次看一个批次或案例。每句话标出依据层级和来源。content_hash 可以事后再核对。 | 読み取り専用です。ロットまたはケースを1件ずつ示します。各文に根拠の層と出典を付けます。content_hash で後から照合できます。 |
| `report.lot` | Lot | 批次 | ロット |
| `report.seed` | Seed | 种子 | シード |
| `report.seedRange` | Seed must be a whole number between {min} and {max}. | 种子必须是 {min} 到 {max} 之间的整数。 | シードは{min}以上{max}以下の整数で入力してください。 |
| `report.horizon` | Run length | 运行时长 | 対象時間 |
| `report.horizonUnit` | h | 小时 | 時間 |
| `report.horizonRange` | Run length must be greater than 0 and at most {max}. | 运行时长必须大于 0 且不超过 {max}。 | 対象時間は0より大きく{max}以下で入力してください。 |
| `report.show` | Show | 显示 | 表示 |
| `report.print` | Print | 打印 | 印刷 |
| `report.loading` | Loading… | 读取中… | 読み込み中… |
| `report.empty` | No late lot in this run. | 这次运行没有延误的批次。 | このランに遅れロットはありません。 |
| `report.error` | Could not load: {msg} | 无法读取：{msg} | 読み込めませんでした：{msg} |
| `report.back` | Back to the console | 返回控制台 | コンソールに戻る |
| `report.schema` | Schema | 格式 | 形式 |
| `report.hashLabel` | content_hash | content_hash | content_hash |
| `report.verified` | Recomputed hash matches. | 重新计算的哈希一致。 | 再計算したハッシュと一致しました。 |
| `report.mismatch` | Recomputed hash does not match. | 重新计算的哈希不一致。 | 再計算したハッシュと一致しません。 |
| `report.checking` | Checking the hash… | 正在核对哈希… | ハッシュを照合しています… |
| `report.coverage` | Share of the timed statements | 计时语句的占比 | 時間のある文の割合 |
| `report.recorded` | Recorded | 记录 | 記録 |
| `report.attributed` | Observed attribution | 观测归因 | 観測帰因 |
| `report.unknown` | Unknown | 不明 | 不明 |
| `report.what` | What happened | 发生了什么 | 何が起きたか |
| `report.why` | Why | 为什么 | なぜか |
| `report.whyNote` | Observed attribution splits recorded time by a fixed rule. It is not what the scheduler intended. | 观测归因是按固定规则把记录里的时间拆开。它不是排程当时的意图。 | 観測帰因は、記録された時間を決まった規則で分けたものです。当時の判断の意図ではありません。 |
| `report.unconfirmed` | Not confirmed | 无法确认 | 確認できないこと |
| `report.unconfirmedNote` | Where the record has no cause, the line stays unknown and names what is missing. | 记录里没有原因的，标为不明，并写明缺什么。 | 記録に理由がないものは不明とし、何が足りないかを書きます。 |
| `report.sources` | Sources | 来源 | 出典 |
| `report.missing` | Missing | 缺少 | 不足 |
| `report.none` | None | 无 | なし |
| `report.notUpdated` | Not updated — fix the highlighted field first. | 未更新——请先修正标出的字段。 | 更新していません。ハイライトされた項目を直してください。 |
| `report.run` | Run | 运行 | ラン |
| `report.subject` | Subject | 对象 | 対象 |
| `report.kinds.lot` | Lot | 批次 | ロット |
| `report.kinds.tool` | Tool | 设备 | 装置 |
| `report.kinds.window` | Case | 案例 | ケース |
| `report.seconds` | s | 秒 | 秒 |
| `report.canonical` | JSON covered by the hash | 参与哈希的 JSON | ハッシュの対象 JSON |
| `report.pick` | Choose a lot to show its report. | 选择一个批次后显示报告。 | ロットを選ぶと報告書を表示します。 |
| `report.slow` | The first view records the run, so it can take a while. | 第一次显示要先记录这次运行，可能需要一些时间。 | 最初の表示は、ランを記録するため時間がかかります。 |
| `report.lateness` | Lateness | 延误 | 遅れ |
| `report.reasons.idleNoCause` | A tool was idle and the record has no cause (pin, gate, or wake latency). | 有空闲设备，但记录里没有原因（专用限制、门控或唤醒延迟）。 | 空いている装置はあったが、記録に理由がない（ピン、ゲート、または起動待ち）。 |
| `report.buckets.processing` | processing | 加工 | 処理 |
| `report.buckets.setup` | setup | 换线 | 段取り |
| `report.buckets.transport` | transport | 搬送 | 搬送 |
| `report.buckets.down` | tool down | 机台宕机 | 装置ダウン |
| `report.buckets.pm` | PM | PM | PM |
| `report.buckets.batch_wait` | waiting for a batch | 等待凑批 | バッチ待ち |
| `report.buckets.lots_ahead` | lots ahead | 前方排队批次 | 先行ロット |
| `report.buckets.qtime` | Q-time | Q-time | Q-time |
| `report.buckets.ai_decision` | AI decision | AI 决策 | AI の判断 |
| `report.buckets.dispatch_other` | other dispatch | 其他派工原因 | その他の払い出し要因 |
| `report.buckets.release_hold` | release hold | 投料保留 | 投入保留 |
| `report.buckets.late_at_snapshot` | already late at the start | 开始时已迟交 | 開始時点で遅延 |
| `quality.viewKpi` | Scheduler KPIs | 排程 KPI | 排程KPI |
| `quality.viewTrust` | Trust metrics | 信任度量 | 信頼度量 |
| `quality.trustTitle` | Trust metrics (quality/v0) | 信任度量（quality/v0） | 信頼度量（quality/v0） |
| `quality.trustLead` | How often the explainer is wrong, how often it says unknown, and whether its confidence means what it says. Every rate carries its own denominator. | 解释器说错的频率、说不知道的频率、置信是否名副其实。每个比率都带着自己的分母。 | 説明器の誤り頻度、不明と答えた頻度、確信度がどれだけ当てになるか。すべての比率は分母付きです。 |
| `quality.loadFile` | Load a QualityReport JSON file | 加载 QualityReport JSON 文件 | QualityReport JSON を読み込む |
| `quality.loadHint` | The file must be a quality/v0 report: metrics_version, totals, the three rates, calibration bins. Invalid files are rejected with reasons, nothing is loaded. | 文件须为 quality/v0 报告：含 metrics_version、合计、三项比率、校准分箱。无效文件会列出原因并拒绝加载。 | quality/v0 のレポートであること（metrics_version、合計、3つの比率、較正ビン）。無効なファイルは理由を示して読み込みを拒否します。 |
| `quality.unload` | Unload | 取消加载 | 読み込みを解除 |
| `quality.loaded` | Loaded {name}: {total} samples, {truth} with known truth. | 已加载 {name}：{total} 个样本，{truth} 个真值已知。 | {name} を読込：{total} サンプル、真値あり {truth} 件。 |
| `quality.loadServer` | Load from server | 从服务器加载 | サーバーから読み込む |
| `quality.serverVariant` | Benchmark variant | 基准版本 | ベンチマーク版 |
| `quality.serverHint` | The server computes the quality/v0 report live from the stored fault-injection benchmark (results_pc/). No file selection needed. | 服务器从已保存的故障注入基准（results_pc/）实时计算 quality/v0 报告，无需选择文件。 | サーバーが保存済みの故障注入ベンチマーク（results_pc/）からその場で quality/v0 レポートを計算します。ファイル選択は不要です。 |
| `quality.serverFailed` | Could not load from the server ({status}). | 无法从服务器加载（{status}）。 | サーバーから読み込めませんでした（{status}）。 |
| `quality.serverNote` | Server report: computed live from the stored benchmark file, not a live run. The source is shown above. | 服务器报告：由已保存的基准文件实时计算，不是实时运行的结果。来源见上方。 | サーバーレポート：保存済みベンチマークファイルからその場で計算したもので、ライブ実行の結果ではありません。出典は上に表示しています。 |
| `quality.serverNoteShort` | Server report — computed from the stored benchmark. | 服务器报告——由已保存基准计算。 | サーバーレポート——保存済みベンチマークから計算。 |
| `quality.fileError` | This file is not a valid quality/v0 report. Nothing was loaded. | 该文件不是有效的 quality/v0 报告，未加载任何内容。 | このファイルは有効な quality/v0 レポートではありません。何も読み込みませんでした。 |
| `quality.fileErrorNext` | Next step: re-export with resilimes.explain.quality.evaluate() and check metrics_version is quality/v0. | 下一步：用 resilimes.explain.quality.evaluate() 重新导出，并确认 metrics_version 为 quality/v0。 | 次の手順：resilimes.explain.quality.evaluate() で再出力し、metrics_version が quality/v0 であることを確認してください。 |
| `quality.invalidJson` | Not valid JSON: {reason} | 不是有效的 JSON：{reason} | JSON として読めません：{reason} |
| `quality.fileTooLarge` | File is too large ({mb} MB). The limit is 5 MB. | 文件过大（{mb} MB），上限为 5 MB。 | ファイルが大きすぎます（{mb} MB）。上限は 5 MB です。 |
| `quality.moreErrors` | {n} more errors. | 另有 {n} 条错误。 | 他に {n} 件のエラーがあります。 |
| `quality.empty` | No quality report loaded. | 尚未加载品质报告。 | 品質レポートは未読込です。 |
| `quality.emptyWhy` | No quality report is loaded yet: use “Load from server” above for the project's first measurement, or export a QualityReport with resilimes.explain.quality.evaluate() and load the JSON here. The report stays in memory only; reloading the page unloads it. See docs/QUALITY_METRICS.md for what each rate means. | 尚未加载品质报告：点击上方的“从服务器加载”可查看项目的首次实测；或用 resilimes.explain.quality.evaluate() 导出 QualityReport 后在此加载 JSON。报告只保留在内存中，刷新页面即卸载。各比率含义见 docs/QUALITY_METRICS.md。 | 品質レポートは未読込です。上の「サーバーから読み込む」でプロジェクトの初回実測を表示できます。または resilimes.explain.quality.evaluate() で QualityReport を出し、JSON をここで読み込んでください。レポートはメモリのみで、再読込すると消えます。各比率の意味は docs/QUALITY_METRICS.md を参照してください。 |
| `quality.unverified` | Unverified file: the numbers are shown exactly as the file reports them. This page does not recompute them, and a hand-written file is indistinguishable from a real export. | 未验证文件：数字按文件所报原样展示，本页不重算；手写文件与真实导出无法区分。 | 未検証ファイル：数字はファイルの報告どおりに表示します。この画面では再計算しません。手書きのファイルと本物のエクスポートは区別できません。 |
| `quality.unverifiedShort` | Unverified file — shown as reported. | 未验证文件——按所报展示。 | 未検証ファイル——報告どおり表示。 |
| `quality.misattribution` | Misattribution rate | 误归因率 | 誤帰因率 |
| `quality.misattributionNote` | Of the answers that named a cause and whose truth is known, how many named the wrong cause. | 在给出归因且真值已知的回答中，说错原因的比例。 | 原因を挙げ、真値が判明している回答のうち、原因を間違えた割合。 |
| `quality.overUnknown` | Over-unknown rate | 过度不明率 | 過度不明率 |
| `quality.overUnknownNote` | Of the samples whose truth is known, how many the system still answered unknown. | 在真值已知的样本中，系统仍答不知道的比例。 | 真値が判明しているサンプルのうち、システムが不明と答えた割合。 |
| `quality.unknownShare` | Unknown share | 不明占比 | 不明の割合 |
| `quality.unknownShareNote` | Of all samples, how many were answered unknown. A description, not a quality verdict. | 在全部样本中，答不知道的占比。这是描述统计，不是质量结论。 | 全サンプルのうち、不明と答えた割合。説明統計であり、品質の判定ではありません。 |
| `quality.calibrationTitle` | Confidence calibration | 置信校准 | 確信度較正 |
| `quality.ece` | Expected calibration error | 期望校准误差 | 期待較正誤差 |
| `quality.eceDef` | Mean of \|accuracy − mean confidence\| across bins, weighted by bin size. Smaller means confidence means what it says; there is no pass/fail threshold yet. | 各箱 \|准确率 − 平均置信\| 按样本量加权平均。越小表示置信越名副其实；暂无通过/不通过阈值。 | 各ビンの \|正解率 − 平均確信度\| を件数で加重平均したもの。小さいほど確信度が当てになることを示します。合否のしきい値はまだありません。 |
| `quality.noSamples` | No samples | 无样本 | サンプルなし |
| `quality.binRange` | Confidence bin | 置信区间 | 確信度ビン |
| `quality.binCount` | Samples | 样本件数 | サンプル件数 |
| `quality.binMean` | Mean confidence | 平均置信 | 平均確信度 |
| `quality.binAccuracy` | Accuracy | 准确率 | 正解率 |
| `quality.countsTitle` | Sample counts | 样本计数 | サンプル数 |
| `quality.totalSamples` | Total samples | 样本总数 | 総サンプル |
| `quality.answered` | Answered | 已回答 | 回答あり |
| `quality.unknownAnswers` | Unknown answers | 不明回答 | 不明回答 |
| `quality.truthKnown` | Truth known | 真值已知 | 真値あり |
| `quality.noBins` | No calibration bins in this report. | 本报告无校准分箱。 | このレポートに較正ビンはありません。 |
| `quality.misattributionDen` | {num} of {den} answers that named a cause, with known truth | {den} 个给出归因且真值已知的回答中有 {num} 个 | 原因を挙げ、真値が判明している {den} 件のうち {num} 件 |
| `quality.overUnknownDen` | {num} of {den} with known truth | {den} 个真值已知样本中有 {num} 个 | 真値あり {den} 件のうち {num} 件 |
| `quality.unknownShareDen` | {num} of {den} samples | {den} 个样本中有 {num} 个 | {den} 件のうち {num} 件 |
| `quality.calibrationNote` | {n} calibration samples · {excluded} judged answers without confidence were excluded from the bins. | 共 {n} 个校准样本 · {excluded} 个有判定无置信的回答未进分箱。 | 較正サンプル {n} 件 · 確信度なしの判定済み回答 {excluded} 件はビン対象外。 |
| `import.link` | Import | 导入 | 取り込み |
| `import.title` | Import an event log | 导入事件日志 | イベントログの取り込み |
| `import.lead` | Read a MES-style event log (CSV or JSON lines). The page says whether the file can support a recorded decision, only observed attribution, or is missing required fields. It does not change the schedule. | 读取 MES 风格的事件日志（CSV 或 JSON 行）。页面会说明这份文件能支持记录层的判断、只能做到观测归因，还是缺了必填项。不会改动排程。 | MES 形式のイベントログ（CSV または JSON 行）を読みます。判断の記録があるか、出来事と時刻だけか、必須項目が足りないかを示します。スケジュールは変えません。 |
| `import.format` | Required columns: lot, step, tool, event_type, timestamp. Optional: recipe, reason, decision, due. | 必填列：lot、step、tool、event_type、timestamp。可选：recipe、reason、decision、due。 | 必須の列は lot、step、tool、event_type、timestamp。任意は recipe、reason、decision、due。 |
| `import.file` | File | 文件 | ファイル |
| `import.submit` | Read | 读取 | 読み込む |
| `import.ceiling` | Reachable tier | 能到达的层级 | 到達できる層 |
| `import.ceilingRecorded` | A decision record is present, so an explanation can use the recorded tier. | 文件里有判断记录，说明可以到记录这一层。 | 判断の記録があるので、記録の層まで説明できます。 |
| `import.ceilingAttributed` | The file has events and timestamps only, so the explanation stops at observed attribution. It does not say what the scheduler intended. | 文件里只有事件和时刻，说明最多到观测归因。不会把这说成排程当时的意图。 | 出来事と時刻だけなので、観測帰因までです。判断の意図は分かりません。 |
| `import.ceilingUnknown` | A required field is missing, so this stays unknown. | 必填项缺失，所以结果是不明。 | 必須項目が足りないので、不明です。 |
| `import.missing` | Missing | 缺少 | 不足 |
| `import.rows` | Rows | 行数 | 行数 |
| `import.decisions` | Decision rows | 判断行 | 判断の行 |
| `import.unrecognised` | Unused event types | 未使用的事件类型 | 使わないイベント種別 |
| `import.reportTitle` | Explanation from this log | 由这份日志得到的说明 | このログからの説明 |
| `import.noDue` | The log has no due time. | 日志里没有交期。 | ログに納期がありません。 |
| `import.loading` | Reading… | 读取中… | 読み込み中… |
| `import.error` | Could not read: {msg} | 无法读取：{msg} | 読み込めませんでした：{msg} |
| `import.back` | Back to the console | 返回控制台 | コンソールに戻る |
| `import.empty` | Choose a file. | 请选择文件。 | ファイルを選んでください。 |
| `import.fileTooLarge` | File is too large ({mb} MB). The limit is 2 MB. Split the file by lot and try again. | 文件过大（{mb} MB），上限为 2 MB。请按 lot 拆分文件后重新导入。 | ファイルが大きすぎます（{mb} MB）。上限は 2 MB です。lot ごとに分けて読み込んでください。 |
| `import.contentsTitle` | File contents | 文件内容 | ファイルの中身 |
| `import.contentsMeta` | {name}: showing {shown} of {total} rows | {name}：共 {total} 行，显示前 {shown} 行 | {name}：全 {total} 行中 {shown} 行を表示 |
| `import.contentsColumnsNote` | Showing the first {shown} of {total} columns. | 只显示前 {shown} 列，共 {total} 列。 | 全 {total} 列中、先頭 {shown} 列を表示。 |
| `import.contentsSkippedNote` | {skipped} lines skipped: not readable as table rows. | 已跳过 {skipped} 行：无法读作表格行。 | {skipped} 行をスキップ：表の行として読めません。 |
| `import.contentsUnparsed` | Could not read this file as a table, so its contents are not shown. | 没能把这个文件解析成表格，内容就不显示了。 | 表として読み取れなかったため、中身は表示できません。 |
| `import.contentsColumn` | Column {n} | 第 {n} 列 | {n} 列目 |
| `import.contentsHeaderNote` | First row used as column headers. | 首行用作列名。 | 先頭行を列名として使用しています。 |
| `import.contentsNoHeaderNote` | First row kept as data; columns are numbered. | 首行保留为数据，列按序号编号。 | 先頭行はデータとして残し、列には番号を付けています。 |
| `cases.title` | Cases | 案件 | 案件 |
| `cases.lead` | One row per lot that has cases. Worst open severity first; a lot with no open case sorts last. | 每个有案件的 lot 一行。未关闭的最重严重度在前；没有未关闭案件的 lot 排最后。 | 案件のあるロットごと1行。未完了で最も重い深刻度が先、未完了案件のないロットは最後。 |
| `cases.empty` | No case book loaded. | 尚未加载案件台账。 | 案件台帳は未読込です。 |
| `cases.emptyWhy` | This page has no server data yet: load a CaseBook JSON file exported by cases.py (to_json). The book stays in memory only; reloading the page unloads it. | 本页尚无服务端数据：请加载 cases.py 导出的 CaseBook JSON 文件（to_json）。台账只保留在内存中，刷新页面即卸载。 | この画面にサーバーのデータはまだありません。cases.py が出す CaseBook JSON（to_json）を読み込んでください。台帳はメモリのみで、再読込すると消えます。 |
| `cases.loadFile` | Load a CaseBook JSON file | 加载 CaseBook JSON 文件 | CaseBook JSON を読み込む |
| `cases.loadHint` | The file must be a cases/v0 book: book_version, cases, next_seq. Invalid files are rejected with reasons, nothing is loaded. | 文件须为 cases/v0 台账：含 book_version、cases、next_seq。无效文件会列出原因并拒绝加载。 | cases/v0 の台帳であること（book_version、cases、next_seq）。無効なファイルは理由を示して読み込みません。 |
| `cases.unload` | Unload | 取消加载 | 読込解除 |
| `cases.loaded` | Loaded {name}: {total} cases, {lots} lots. | 已加载 {name}：{total} 个案件，{lots} 个 lot。 | {name} を読込：{total} 件、{lots} ロット。 |
| `cases.fileError` | This file is not a valid cases/v0 book. Nothing was loaded. | 该文件不是有效的 cases/v0 台账，未加载任何内容。 | このファイルは有効な cases/v0 台帳ではありません。何も読み込みませんでした。 |
| `cases.invalidJson` | Not valid JSON: {reason} | 不是有效的 JSON：{reason} | JSON として読めません：{reason} |
| `cases.moreErrors` | {n} more errors | 另有 {n} 个错误 | 他に {n} 件の誤り |
| `cases.summary` | {total} cases · {lots} lots · {open} unclosed | {total} 个案件 · {lots} 个 lot · {open} 个未关闭 | {total} 件 · {lots} ロット · 未完了 {open} 件 |
| `cases.caseCount` | {n} cases | {n} 个案件 | {n} 件 |
| `cases.colLot` | Lot | Lot | ロット |
| `cases.colWorstOpen` | Worst open | 最重未关闭 | 未完了の最重 |
| `cases.colOpen` | Unclosed | 未关闭 | 未完了 |
| `cases.colTotal` | Cases | 案件数 | 件数 |
| `cases.colUpdated` | Updated | 更新 | 更新 |
| `cases.colCase` | Case | 案件 | 案件 |
| `cases.colTitle` | Title | 标题 | 件名 |
| `cases.colSeverity` | Severity | 严重度 | 深刻度 |
| `cases.colStatus` | Status | 状态 | 状態 |
| `cases.colLateness` | Late by | 迟到时长 | 遅れ |
| `cases.colEvidence` | Evidence hash | 证据哈希 | 証拠ハッシュ |
| `cases.colTier` | Evidence tier | 证据档位 | 証拠の格付け |
| `cases.colRun` | Run | Run | Run |
| `cases.colNotes` | Notes | 备注 | 備考 |
| `cases.colHistory` | History | 变迁 | 履歴 |
| `cases.noHash` | no evidence hash | 无证据哈希 | 証拠ハッシュなし |
| `cases.tierUnknown` | 不明 | 不明 | 不明 |
| `cases.tier.recorded` | Recorded | 记录 | 記録 |
| `cases.tier.attributed` | Observed attribution | 观测归因 | 観測帰因 |
| `cases.tier.unknown` | 不明 | 不明 | 不明 |
| `cases.sealNote` | Evidence hashes and case seals are shown, not verified on this page. Seal checks run in cases.py (verify_all); a server endpoint is still missing. | 证据哈希与案件封印只展示、不在本页校验。封存校验在 cases.py（verify_all）中进行；服务端接口尚未接入。 | 証拠ハッシュと案件の封印は表示のみで、この画面では検証しません。封印確認は cases.py（verify_all）で行います。サーバー側エンドポイントは未整備です。 |
| `cases.noNotes` | No notes. | 无备注。 | 備考なし。 |
| `cases.noHistory` | No history recorded. | 无变迁记录。 | 履歴なし。 |
| `cases.latenessUnknown` | unknown | 未知 | 不明 |
| `cases.sortNote` | Lots sort by worst open severity, then open count, then lot id. Resolved or dismissed cases never drive the order. | 按最重未关闭严重度排序，其次按未关闭数，再按 lot id。已解决或已驳回的案件不参与排序。 | 未完了で最も重い深刻度、次に未完了件数、次にロットIDの順。解決・却下済みの案件は順序に影響しません。 |
| `cases.severity.critical` | Critical | 紧急 | 緊急 |
| `cases.severity.major` | Major | 重大 | 重大 |
| `cases.severity.minor` | Minor | 轻微 | 軽微 |
| `cases.severity.info` | Info | 信息 | 情報 |
| `cases.status.open` | Open | 未处理 | 未対応 |
| `cases.status.investigating` | Investigating | 调查中 | 調査中 |
| `cases.status.waiting` | Waiting | 等待中 | 待機中 |
| `cases.status.resolved` | Resolved | 已解决 | 解決済み |
| `cases.status.dismissed` | Dismissed | 已驳回 | 却下 |
| `cases.ownerLabel` | Owner: | 负责人： | 担当： |
| `cases.ownerUnassigned` | Unassigned | 未指定 | 未指定 |
| `cases.colSeal` | Case seal | 案件封印 | 案件の封印 |
| `cases.colCreated` | Opened | 建案 | 作成 |
| `cases.unverified` | Unverified file: contents are shown as loaded; seals are not checked. | 未验证文件：内容按加载原样展示，未校验封印。 | 未検証のファイル：内容は読み込んだまま表示し、封印は確認していません。 |
| `cases.filterBy` | Status: | 状态： | 状態： |
| `cases.filterAll` | All | 全部 | すべて |
| `cases.filterNote` | Showing lots with {status} cases. | 仅显示有{status}案件的 lot。 | {status} の案件があるロットのみ表示。 |
| `cases.lessThanMinute` | < 1 min | < 1 分钟 | < 1分 |
| `cases.emptyLots` | This book has no cases. | 该台账没有案件。 | この台帳に案件はありません。 |
| `cases.capped` | Showing the first {shown} of {total} cases in this lot. | 本 lot 仅显示前 {shown} 个案件，共 {total} 个。 | このロットは {total} 件中先頭 {shown} 件のみ表示。 |
| `cases.fileTooLarge` | File is too large ({mb} MB). CaseBook files must be under 5 MB. | 文件过大（{mb} MB），CaseBook 文件须小于 5 MB。 | ファイルが大きすぎます（{mb} MB）。CaseBook は 5 MB 未満にしてください。 |
| `timeline.link` | Timeline | 时间线 | 工程表 |
| `timeline.title` | Operation timeline | 工序甘特图 | 工程ガント |
| `timeline.lead` | One time axis. Switch between tools and product lots. Right-click a bar and ask why. | 同一条时间轴。在装置视图和产品批次视图之间切换。在条上右键，问为什么。 | 時間軸は一つ。装置別と製品・ロット別を切り替える。バーを右クリックして、なぜかを開く。 |
| `timeline.back` | Back to the console | 返回控制台 | コンソールに戻る |
| `timeline.view` | View | 视图 | 表示 |
| `timeline.viewMachine` | By tool | 按装置 | 装置別 |
| `timeline.viewProduct` | By product / lot | 按产品 / 批次 | 製品・ロット別 |
| `timeline.links` | Route lines | 路径连线 | 連携線 |
| `timeline.idleTools` | Idle tools | 空闲装置 | 空き装置 |
| `timeline.lotUnit` | lots | 批 | ロット |
| `timeline.refresh` | Update | 更新 | 更新 |
| `timeline.reset` | Reset | 重置 | リセット |
| `timeline.fit` | All | 全部 | 全体 |
| `timeline.zoomIn` | Zoom in | 放大 | 拡大 |
| `timeline.zoomOut` | Zoom out | 缩小 | 縮小 |
| `timeline.exportPng` | PNG | PNG | PNG |
| `timeline.exportCsv` | CSV | CSV | CSV |
| `timeline.filter` | Filters | 筛选 | フィルタ |
| `timeline.help` | * matches part of a name. M* starts with M, *01 ends with 01. | * 表示部分匹配。M* 表示以 M 开头，*01 表示以 01 结尾。 | * は部分一致。M* は M で始まる、*01 は 01 で終わる。 |
| `timeline.machine` | Tool | 装置 | 装置 |
| `timeline.group` | Tool group | 装置组 | 装置グループ |
| `timeline.lot` | Lot | 批次 | ロット |
| `timeline.step` | Step | 工序 | 工程 |
| `timeline.product` | Product | 产品 | プロダクト |
| `timeline.priority` | Priority | 优先级 | 優先度 |
| `timeline.priorityAll` | All | 全部 | すべて |
| `timeline.all` | All | 全部 | すべて |
| `timeline.start` | Start | 开始 | 開始 |
| `timeline.end` | End | 结束 | 終了 |
| `timeline.jobs` | Segments | 工序段数 | 工程段数 |
| `timeline.machines` | Tools | 装置数 | 装置数 |
| `timeline.lots` | Lots | 批次数 | ロット数 |
| `timeline.operations` | Steps | 工序数 | 工程数 |
| `timeline.moves` | Wafer-steps | 晶圆步数 | ウェーハステップ数 |
| `timeline.skips` | Skips | 跳过数 | SKIP数 |
| `timeline.lateLots` | Late | 迟到 | 納期遅れ |
| `timeline.qtime` | Q-time | 排队时限 | Qタイム |
| `timeline.selected` | Selected | 已选 | 選択中 |
| `timeline.clear` | Clear | 清除 | 解除 |
| `timeline.loading` | Loading… | 正在加载… | 読み込み中… |
| `timeline.error` | Could not load: {msg} | 无法加载：{msg} | 読み込めませんでした: {msg} |
| `timeline.truncated` | The window was cut at the bar limit. Narrow the time range. | 条数达到上限，已截断。请缩小时间范围。 | バー数が上限に達したため、途中までです。期間を狭めてください。 |
| `timeline.scopeLots` | Showing {shown} of {total} lots in this window. Counts cover this window; Skips counts the whole book. | 本显示窗口共 {total} 个批次，仅显示 {shown} 个。数字为本窗口的值；Skips 为整本的值。 | この表示期間のロット {total} 件中 {shown} 件を表示しています。数値は表示期間のものです。Skips はブック全体の値です。 |
| `timeline.focusTruncated` | Showing the earliest {shown} of {total} bars for lot {lot}. The focus view is cut at {max} bars. | 该批次 {lot} 共 {total} 条，仅显示最早的 {shown} 条。聚焦视图截断于 {max} 条。 | ロット {lot} のバー {total} 件中最初の {shown} 件を表示しています。フォーカス表示は {max} 件で切られています。 |
| `timeline.sourceLine` | Data: {source} · seed {seed} · {horizon} h | 数据：{source} · 种子 {seed} · {horizon} 小时 | データ: {source} · シード {seed} · {horizon} 時間 |
| `timeline.sourceLineShort` | Data: {source} | 数据：{source} | データ: {source} |
| `timeline.sourceSample` | Sample fab | 示例工厂 | サンプル工場 |
| `timeline.sourceSmt2020` | SMT2020 benchmark | SMT2020 基准 | SMT2020 ベンチマーク |
| `timeline.empty` | No work matches these filters. | 当前条件没有作业。 | この条件に該当する作業はありません。 |
| `timeline.shiftA` | Shift A | A 班 | A直 |
| `timeline.shiftB` | Shift B | B 班 | B直 |
| `timeline.shiftC` | Shift C | C 班 | C直 |
| `timeline.now` | Now | 现在 | 現在 |
| `timeline.processing` | Processing | 加工中 | 処理中 |
| `timeline.running` | Running | 运行 | 稼働 |
| `timeline.scheduled` | Scheduled | 已排 | 計画 |
| `timeline.reserved` | Reserved | 已预约 | 予約 |
| `timeline.waiting` | Waiting | 等待 | 待機 |
| `timeline.transport` | In transport | 搬送中 | 搬送中 |
| `timeline.setup` | Setup | 准备 | セットアップ |
| `timeline.down` | Down | 宕机 | ダウン |
| `timeline.pm` | PM | 保养 | PM |
| `timeline.idle` | Idle | 空闲 | アイドル |
| `timeline.why` | Why? | 为什么？ | なぜ？ |
| `timeline.whyUnavailable` | No evidence report — reports cover the recorded baseline run only. | 没有证据报告——报告只覆盖已记录的基线运行。 | 証跡レポートはありません — レポートは記録済みのベースライン実行のみを対象とします。 |
| `timeline.onTime` | On time | 未迟到 | 納期内 |
| `timeline.qtimeBreach` | Q-time exceeded | 排队时限已超出 | Qタイム超過 |
| `timeline.qtimeRiskWord` | Q-time risk | 排队时限有风险 | Qタイム危険 |
| `timeline.qtimeOk` | Inside the limit | 在时限内 | 制限内 |
| `timeline.tipState` | State | 状态 | 状態 |
| `timeline.tipLot` | Lot | 批次 | ロット |
| `timeline.tipProduct` | Product | 产品 | 製品 |
| `timeline.tipMachine` | Tool | 装置 | 装置 |
| `timeline.tipStep` | Step | 工序 | 工程 |
| `timeline.tipRecipe` | Recipe | 配方 | レシピ |
| `timeline.tipStart` | Start | 开始 | 開始 |
| `timeline.tipEnd` | End | 结束 | 終了 |
| `timeline.tipDuration` | Duration | 历时 | 所要 |
| `timeline.tipSetup` | Setup | 准备 | セットアップ |
| `timeline.tipPriority` | Priority | 优先级 | 優先度 |
| `timeline.tipDue` | Due | 交期 | 納期 |
| `timeline.tipLate` | Due status | 交期状态 | 納期状態 |
| `timeline.tipQtime` | Q-time | 排队时限 | Qタイム |
| `shell.nav` | Products | 产品 | 製品 |
| `shell.home` | Home | 首页 | ホーム |
| `shell.homeLead` | The products on this fab, then master data. The demo is last. | 这条产线的产品，然后是主数据。演示在最后。 | このラインの製品、その次がマスタ。デモは最後です。 |
| `shell.p1` | Long-range plan | 长期计划 | 長期計画 |
| `shell.p2` | Schedule | 短期排程 | 短期スケジュール |
| `shell.p3` | Dispatch | 实时派工 | 差立 |
| `shell.p4` | Priority | 优先度 | 優先度 |
| `shell.p5` | Explain | 说明 | 説明 |
| `shell.report` | Report | 报告 | 報告書 |
| `shell.cases` | Cases | 案件 | 案件 |
| `shell.quality` | Quality | 质量 | 品質 |
| `shell.verify` | Checks | 校验 | 検証 |
| `shell.ai` | AI evidence | AI 证据 | AI エビデンス |
| `shell.mdm` | Master data | 主数据 | マスタ |
| `shell.import` | Import | 导入 | 取り込み |
| `shell.workshop` | Fab floor | 车间 | 工場 |
| `shell.legacy` | Demo | 演示 | デモ |
| `shell.detail` | Detail | 详情 | 詳細 |
| `shell.closeDetail` | Close detail | 关闭详情 | 詳細を閉じる |
| `shell.loadError` | This page could not read the run. | 这一页读不到本次运行。 | このページは実行を読めませんでした。 |
| `shell.noOverview` | This run has no shift overview. | 这次运行没有班次概览。 | この実行に直の概況はありません。 |
| `shell.kpiOtd` | On-time delivery | 交期遵守率 | 納期遵守率 |
| `shell.kpiRisk` | Lots at risk | 延误风险批次 | 遅延リスクロット |
| `shell.kpiWip` | WIP | 在制 | 仕掛 |
| `shell.kpiUtil` | Utilization | 稼动率 | 稼働率 |
| `shell.p1blurb` | The plan this run already holds. Nothing new is calculated here. | 这次运行里已经有的计划。这里不重新计算投片。 | この実行がすでに持っている計画です。ここで投片は計算しません。 |
| `shell.p2blurb` | The process Gantt for the recorded book. | 已记录运行的工序甘特图。 | 記録済みランの工程ガントです。 |
| `shell.p3blurb` | Why a dispatch left the head of the queue. Nine reason codes. | 派工离开队列头的原因。共九个原因码。 | 差立がキュー先頭から外れる理由です。理由コードは九つです。 |
| `shell.p4blurb` | Lots on the current queues. An empty score stays empty. | 当前队列上的批次。没有分数就保持空白。 | 現在のキューにあるロットです。点数が無いときは空のままです。 |
| `shell.reportBlurb` | One lot, with the hash of the recorded bundle. | 一个批次，附上记录包的哈希。 | ロット 1 件と、記録束のハッシュです。 |
| `shell.casesBlurb` | Follow-up cases loaded from a CaseBook file. | 从 CaseBook 文件读入的跟进案件。 | CaseBook ファイルから読むフォロー案件です。 |
| `shell.qualityBlurb` | Scheduler metrics and the trust view. | 排程指标和可信度视图。 | スケジュール指標と信頼度のビューです。 |
| `shell.mdmBlurb` | Tools and materials this run read. Not a version history. | 这次运行读到的设备和物料。不是版本史。 | この実行が読んだ装置と資材です。版の履歴ではありません。 |
| `shell.importBlurb` | Read an event log. The schedule does not change. | 读入事件日志。排程不会被改动。 | イベントログを読みます。スケジュールは変わりません。 |
| `shell.workshopBlurb` | The recorded SMT2020 fab. | 已记录的 SMT2020 产线。 | 記録済みの SMT2020 ラインです。 |
| `shell.legacyBlurb` | The earlier console. Scenarios and reschedule stay here. | 早先的控制台。场景和重排仍在这里。 | 以前のコンソールです。シナリオと再スケジュールはここです。 |
| `shell.sourceSample` | Sample fab | 样例车间 | サンプル工場 |
| `shell.sourceSmt` | SMT2020 | SMT2020 | SMT2020 |
| `shell.offline` | Offline | 离线 | オフライン |
| `shell.planningLead` | Read-only. This is the plan already on the run, not a new start calculation. | 只读。这是运行里已有的计划，不是新的投片计算。 | 読み取り専用です。実行にある計画であり、新しい投片計算ではありません。 |
| `shell.planningEmpty` | This run has no shift plan to list. | 这次运行没有可列出的班次计划。 | この実行に一覧できる直の計画はありません。 |
| `shell.dispatchLead` | A start can leave the scheduled head for one of these reasons. The line still runs. | 一次开工可以因下列原因离开计划队首。产线仍然运行。 | 着手は次の理由で計画の先頭から外れます。ラインは止まりません。 |
| `shell.priorityLead` | Queues on the current plan. Score fields stay blank until a weighted score exists. | 当前计划上的队列。加权分还没有时，分数保持空白。 | 現在の計画のキューです。加重点数が無いとき、点数は空のままです。 |
| `shell.priorityEmpty` | This run has no queues to list. | 这次运行没有可列出的队列。 | この実行に一覧できるキューはありません。 |
| `shell.mdmLead` | The snapshot this run read. There is no version history on this page. | 这次运行读到的快照。这一页没有版本史。 | この実行が読んだスナップショットです。このページに版の履歴はありません。 |
| `shell.mdmEmpty` | This run did not return tools or materials. | 这次运行没有返回设备或物料。 | この実行は装置も資材も返していません。 |
| `shell.tools` | Tools | 设备 | 装置 |
| `shell.wip` | WIP by step | 按工序的在制 | 工程別の仕掛 |
| `shell.materials` | Materials | 物料 | 資材 |
| `shell.colTool` | Tool | 设备 | 装置 |
| `shell.colState` | State | 状态 | 状態 |
| `shell.colLot` | Lot | 批次 | ロット |
| `shell.colStep` | Step | 工序 | 工程 |
| `shell.colArea` | Area | 区域 | エリア |
| `shell.colMaterial` | Material | 物料 | 資材 |
| `shell.colOnHand` | On hand | 在手 | 手持ち |
| `shell.colCode` | Code | 代码 | コード |
| `shell.colReason` | Reason | 原因 | 理由 |
| `shell.colScore` | Score | 分数 | 点数 |
| `shell.scoreEmpty` | not scored | 未计分 | 未採点 |
| `shell.p1code` | P1 | P1 | P1 |
| `shell.p2code` | P2 | P2 | P2 |
| `shell.p3code` | P3 | P3 | P3 |
| `shell.p4code` | P4 | P4 | P4 |
| `shell.p5code` | P5 | P5 | P5 |
| `shell.reasons.qtime_urgent` | Q-time is about to expire | Q-time 即将超时 | Q-time が迫っている |
| `shell.reasons.batch_ready` | The batch is ready | 批次已凑齐 | バッチが揃った |
| `shell.reasons.setup` | Setup is shorter | 换型更短 | 段取りが短い |
| `shell.reasons.not_arrived` | The lot has not arrived | 批次未到达 | ロットが未着 |
| `shell.reasons.ineligible` | The tool is not qualified | 设备无资格 | その装置では処理できない |
| `shell.reasons.tool_down` | The tool is down | 设备宕机 | 装置が停止している |
| `shell.reasons.pm` | It clashes with PM | 与 PM 冲突 | PM と重なる |
| `shell.reasons.hold` | The lot is on hold | 批次被保留 | 保留中 |
| `shell.reasons.schedule_stale` | The schedule has expired | 计划已过期 | 計画の期限が切れている |
| `shell.states.run` | Running | 加工 | 加工 |
| `shell.states.down` | Down | 宕机 | 停止 |
| `shell.states.idle` | Idle | 空闲 | 空き |
| `shell.states.ok` | In stock | 充足 | 充足 |
| `shell.states.short` | Short | 短缺 | 不足 |
| `shell.states.maintenance` | Maintenance | 维护 | 保全 |
| `shell.verifyBlurb` | Constraint results after a reschedule. Run one on this page. | 重排之后的约束结果。在这一页运行。 | 再スケジュール後の制約結果です。このページで実行します。 |
| `shell.aiBlurb` | Shift handover, notes, and checked answers. | 交接班、记录，以及核对过的回答。 | 引き継ぎ、記録、照合済みの回答です。 |
| `shell.loading` | Loading. | 读取中。 | 読み込み中。 |
| `shell.releaseHorizon` | Horizon (h) | 范围（小时） | 対象時間（時間） |
| `shell.releasePull` | Pull earlier (h) | 提前（小时） | 前倒し（時間） |
| `shell.releaseRun` | Recompute releases | 重算投片 | 投入を再計算 |
| `shell.releaseEmpty` | No release time changed. | 投片时间没有变化。 | 投入時刻は変わりません。 |
| `shell.releaseNeed` | Release recompute runs on the SMT2020 fab only. | 投片重算只在 SMT2020 上运行。 | 投入の再計算は SMT2020 の実行だけで行えます。 |
| `shell.releaseChanged` | Showing {shown} of {n} lots whose release moved. | 投片时间有变化的 {n} 个批次中，显示 {shown} 个。 | 投入時刻が変わった {n} 件中 {shown} 件を表示。 |
| `shell.colBefore` | Previous | 以前 | 以前 |
| `shell.colAfter` | New | 这次 | 今回 |
| `shell.mdmNote` | Edits here are a versioned overlay. The schedule still reads the published snapshot. | 这里的修改是带版本的覆盖层。排程仍读已发布的快照。 | ここでの変更は版を残す上書きです。スケジュールは公開スナップショットを読みます。 |
| `shell.mdmEntity` | Object | 对象 | 対象 |
| `shell.mdmField` | Field | 字段 | 項目 |
| `shell.mdmBefore` | Before | 改前 | 変更前 |
| `shell.mdmAfter` | After | 改后 | 変更後 |
| `shell.mdmSave` | Save version | 保存版本 | 版を保存 |
| `shell.mdmVersions` | Versions | 版本 | 版 |
| `shell.mdmRevert` | Revert | 恢复 | 戻す |
| `shell.mdmWhen` | When | 时间 | いつ |
| `shell.mdmWho` | Who | 谁 | 誰 |
| `runScenario` | Scenario | 场景 | シナリオ |
| `runGo` | Reschedule | 重排 | 再スケジュール |
| `runSaved` | Saved run | 已保存 | 保存済み |
| `runWorking` | Rescheduling. | 正在重排。 | 再スケジュール中。 |
| `runFailed` | The reschedule failed. | 重排失败。 | 再スケジュールに失敗しました。 |
| `runEmpty` | No saved run yet. Start one on this page. | 还没有保存的运行。可以在这一页开始。 | 保存された実行はまだありません。このページで実行できます。 |
| `runReady` | Showing a saved reschedule. | 正在显示已保存的重排。 | 保存された再スケジュールを表示しています。 |
| `runEmptyOption` | None | 无 | なし |
| `runLoading` | Loading. | 读取中。 | 読み込み中。 |

## AI shift lead study progress (new, needs zh/ja review)

The `shiftLead.*` keys label the study progress card in the console rail
(`GET /api/shift-lead/status`, fed by `<out>.progress.json`). zh follows
"AI班长" from docs/AI_SHIFT_LEAD.md; ja uses "当直" for the shift. The fallback
causes (`timeout`, `invalid`, `guardrail`, `budget`, `error`) are the reasons the
shift lead fell back to the rules.

## zh / ja strings for owner review

After the merge of main into this branch, these SMT2020 strings live in `resilimes/demo/static/i18n.json`. They replace the six-lot bay rows above for `scenarios.litho_down`, `scenarios.qtime`, `chartBefore.litho_down`, `chartBefore.qtime`, `chartAfter.litho_down` and `chartAfter.qtime`.


PR #14 (`cursor/first-impression-8a58`) also edits `resilimes/demo/static/app.js`. The strings below are the only zh/ja copy changed on this branch for the SMT2020 scenario list. English is included so the meaning is fixed. Please correct the wording. Do not treat these lines as approved.

Scenario buttons prefer `copy.scenarios` over the API text. These two ids were still the six-lot bay (LITHO-02, LOT-1001, 15-minute film). They now name the SMT2020 incidents. Other scenario ids in that object were not edited.

### zh

| Key | New string |
| --- | --- |
| `scenarios.litho_down[0]` | 光刻故障 |
| `scenarios.litho_down[1]` | Litho_FE_92-1 按已发表的光刻维修时间 705.59 分钟停机。快照时刻 2018-01-01。 |
| `scenarios.qtime[0]` | 队列时间 |
| `scenarios.qtime[1]` | SMT2020 已发表的 CQT。前瞻是相邻的 1 小时干法刻蚀到湿法刻蚀，不是 15 分钟成膜。 |
| `chartBefore.litho_down` | 本种子的 EDD |
| `chartAfter.litho_down` | 本种子的 ResiliMES |
| `chartBefore.qtime` | FIFO |
| `chartAfter.qtime` | ResiliMES，已发表 CQT |

Previous zh: 设备故障 / 光刻机 02 宕机 10 小时。LOT-1001 被挡住，交期 18:00 UTC。 / 清洗已经结束。下一道成膜必须在 15 分钟内开工。 / 修理等待 / 已重排 / 8 小时队列 / 15 分钟队列.

### ja

| Key | New string |
| --- | --- |
| `scenarios.litho_down[0]` | リソグラフィ故障 |
| `scenarios.litho_down[1]` | Litho_FE_92-1 が公開されたリソグラフィ修理 705.59 分のあいだ停止。スナップショット 2018-01-01。 |
| `scenarios.qtime[0]` | 待ち時間 |
| `scenarios.qtime[1]` | SMT2020 の公開 CQT。見通しは隣接する 1 時間のドライエッチからウェットエッチで、15 分の成膜ではない。 |
| `chartBefore.litho_down` | このシードの EDD |
| `chartAfter.litho_down` | このシードの ResiliMES |
| `chartBefore.qtime` | FIFO |
| `chartAfter.qtime` | ResiliMES、公開 CQT |

Previous ja: 装置故障 / リソ 02 が 10 時間停止。LOT-1001 が詰まり、納期 18:00 UTC。 / 洗浄は終了済み。次の成膜は 15 分以内に始める。 / 修理を待つ / 再計画 / 待ち 8 時間 / 待ち 15 分.

### en (not for translation review)

| Key | New string |
| --- | --- |
| `scenarios.litho_down` | Lithography breakdown / Litho_FE_92-1 is down for the published 705.59 min lithography repair. Snapshot 2018-01-01. |
| `scenarios.qtime` | Queue time / Published SMT2020 CQT. The look-ahead is the adjacent 1-hour dry etch to wet etch pairs, not a 15-minute film step. |
| `chartBefore.litho_down` | EDD on this seed |
| `chartAfter.litho_down` | ResiliMES on this seed |
| `chartBefore.qtime` | FIFO |
| `chartAfter.qtime` | ResiliMES, published CQT |

The scenario clock shows `2018-01-01 00:00` when `health.fab` is `smt2020`. That is a clock value, not a translated sentence. The API now returns that snapshot as `horizon`. The page no longer overwrites it in JavaScript.

### Round 2 — queue-time button

The previous qtime sentence described a dry-etch look-ahead that the code no longer runs. On the SMT console the button uses the API summary. The copy below is the fallback and must match that summary. Please correct the wording. Do not treat these lines as approved.

#### zh

| Key | New string |
| --- | --- |
| `scenarios.qtime[0]` | 队列时间 |
| `scenarios.qtime[1]` | 已发表的 CQT。ResiliMES 增加 PED 风险和湿法刻蚀闸门。该闸门在已存储的种子上触发 0 次。FIFO 不使用该闸门。 |

Previous round-2 zh body: SMT2020 已发表的 CQT。前瞻是相邻的 1 小时干法刻蚀到湿法刻蚀，不是 15 分钟成膜。

#### ja

| Key | New string |
| --- | --- |
| `scenarios.qtime[0]` | 待ち時間 |
| `scenarios.qtime[1]` | 公開された CQT。ResiliMES は PED リスクとウェットエッチのゲートを加える。そのゲートは保存済みシードで 0 回だった。FIFO はそのゲートを使わない。 |

Previous round-2 ja body: SMT2020 の公開 CQT。見通しは隣接する 1 時間のドライエッチからウェットエッチで、15 分の成膜ではない。

#### en (not for translation review)

| Key | New string |
| --- | --- |
| `scenarios.qtime` | Queue time / Published CQT limits. ResiliMES adds PED risk and a Wet_Etch gate. That gate fired 0 times on the stored seeds. FIFO does not use the gate. |

### fab-logic-r1 — operation logic (note only, no string edited)

This branch changes SMT2020 batching, breakdown rework, metrology sampling, and ResiliMES dispatch order. No zh or ja string was edited. The strings below were checked against the new numbers and logic:

| Key | Status |
| --- | --- |
| `scenarios.qtime[1]` | Still correct. The Wet_Etch gate fired 0 times on every stored seed in the regenerated `benchmark.json`. |
| `scenarios.litho_down[1]` | Still correct. The 705.59 min repair is the published MTTR, unchanged. |
| `scenarios.rush_order[1]` | Still correct for the six-lot sample bay it describes ("Running lots stay on their tools"). On the SMT2020 console a lot in process on a tool that breaks now goes to rework and redoes the step on another tool; the rush-order button does not break a tool, so the sentence is not contradicted. Review if this copy is ever reused for a breakdown. |
| `impactScale`, `scenarios.scale[*]`, `taglineScale` | Scale preset only (1,000 lots, 36 tools). Not touched by this branch. |

The SMT2020 scenario summaries and incident text whose numbers changed (tight VIP, X-factor, published dues) are English-only strings in `resilimes/smt/scenarios.py`, served by the API. They are not in `i18n.json` and need no zh/ja change. If the console later shows batch-wait reasons, rework holds, or skipped metrology steps, those will need new keys and a translation round.

### qtime-urgent — Q-time-urgent override and lot transport (note only, no string edited)

This branch adds a Q-time-urgent override to ResiliMES dispatch and a fixed 1/3-minute lot transport to every SMT2020 policy. No zh or ja string was edited. `app.js` and `i18n.json` were searched for the numbers that changed (433/435, 99.54%, 159/280, 163/280, 28/105, 19/105, 388.8, 436.8) and for transport wording; none appear in zh or ja copy.

| Key | Status |
| --- | --- |
| `scenarios.qtime[1]` | Still correct. The Wet_Etch gate fired 0 times on every stored seed in the regenerated `benchmark.json`. The string does not mention the new override; if the console should describe it, that needs a new sentence and a translation round. |
| `scenarios.litho_down[1]` | Still correct. The 705.59 min repair is unchanged, and the 12 h click is still a 2/19 tie. |

The numbers that changed (tight VIP, X-factor, published dues) are English-only strings in `resilimes/smt/scenarios.py`, served by the API, and are updated there. If the console later shows the override count, the override reason, or transport time, those will need new keys and a translation round.

## ui-r1: new fab screen strings (review before merge)

228 new keys under `fab.*` (Overview, Tools, Product flow, Lots, Furnace batches, Event log, Daily KPIs). No existing zh/ja string was changed on this branch. `{n}`-style placeholders are filled at runtime.

| Key | English | 中文 | 日本語 |
| --- | --- | --- | --- |
| `fab.tabs.overview` | Overview | 总览 | 概況 |
| `fab.tabs.tools` | Tools | 设备 | 装置 |
| `fab.tabs.flow` | Product flow | 产品流 | 製品フロー |
| `fab.tabs.lots` | Lots | 批次 | ロット |
| `fab.tabs.batches` | Furnace batches | 炉管批次 | 炉バッチ |
| `fab.tabs.events` | Event log | 事件记录 | イベント記録 |
| `fab.tabs.kpis` | Daily KPIs | 每日指标 | 日次指標 |
| `fab.source` | Public industry benchmark (SMT2020) | 公开行业基准（SMT2020） | 公開業界ベンチマーク（SMT2020） |
| `fab.sourceLine` | {lots} lots · {tools} tools · {families} tool families · {routes} routes · 48 h simulated, seed {seed} | {lots} 个批次 · {tools} 台设备 · {families} 个设备族 · {routes} 条工艺路线 · 模拟 48 小时，种子 {seed} | {lots} ロット · {tools} 台 · {families} 装置ファミリー · {routes} ルート · 48 時間シミュレーション、シード {seed} |
| `fab.book` | Scenario | 场景 | シナリオ |
| `fab.books.base` | Baseline | 基线 | ベースライン |
| `fab.books.litho_down` | Litho tool down | 光刻设备宕机 | 露光装置停止 |
| `fab.books.hot_lot` | Hot lot inserted | 插入急件 | 特急ロット投入 |
| `fab.books.pm_avoid` | PM calendar on | 启用保养日历 | PM カレンダーあり |
| `fab.books.whatif` | What-if from dispatch | 派工假设 | 指示からの試算 |
| `fab.bookBuilding` | Recording this scenario, a few seconds… | 正在记录该场景，需几秒… | このシナリオを記録中です。数秒かかります… |
| `fab.time` | Sim time | 模拟时间 | シミュレーション時刻 |
| `fab.clock` | Day {d} · {hm} | 第 {d} 天 · {hm} | {d}日目 · {hm} |
| `fab.play` | Play | 播放 | 再生 |
| `fab.pause` | Pause | 暂停 | 一時停止 |
| `fab.back` | −1 h | −1 小时 | −1 時間 |
| `fab.fwd` | +1 h | +1 小时 | +1 時間 |
| `fab.speed.slow` | 15 min/step | 每步 15 分钟 | 1 ステップ 15 分 |
| `fab.speed.fast` | 1 h/step | 每步 1 小时 | 1 ステップ 1 時間 |
| `fab.loading` | Loading… | 加载中… | 読み込み中… |
| `fab.error` | Could not load: {msg} | 加载失败：{msg} | 読み込めませんでした：{msg} |
| `fab.none` | None | 无 | なし |
| `fab.more` | +{n} more | 另有 {n} 项 | ほか {n} 件 |
| `fab.states.run` | Running | 加工中 | 稼働中 |
| `fab.states.idle` | Idle | 空闲 | 待機 |
| `fab.states.setup` | Setup | 换型 | 段取り |
| `fab.states.down` | Down | 宕机 | 停止 |
| `fab.states.pm` | PM | 保养 | PM |
| `fab.states.batch_wait` | Waiting for batch | 等待组批 | バッチ待ち |
| `fab.status.wait` | Waiting | 等待 | 待ち |
| `fab.status.run` | In process | 加工中 | 処理中 |
| `fab.status.hold` | On hold | 暂扣 | 保留 |
| `fab.status.done` | Done | 完成 | 完了 |
| `fab.classes.VIP` | VIP | VIP | VIP |
| `fab.classes.hot` | Hot | 急件 | 特急 |
| `fab.classes.normal` | Normal | 普通 | 通常 |
| `fab.risk.late` | Late | 已延误 | 遅れ |
| `fab.risk.risk` | At risk | 有风险 | 要注意 |
| `fab.risk.ok` | On track | 按期 | 順調 |
| `fab.reason.vip` | VIP | VIP | VIP |
| `fab.reason.hot` | Hot lot | 急件 | 特急ロット |
| `fab.reason.late` | {h} h late | 已延误 {h} 小时 | {h} 時間遅れ |
| `fab.reason.qtime` | Q-time {min} min left | Q-time 剩 {min} 分钟 | Q-time 残り {min} 分 |
| `fab.reason.qtimeOver` | Q-time exceeded by {min} min | Q-time 已超 {min} 分钟 | Q-time {min} 分超過 |
| `fab.reason.rework` | Rework | 返工 | リワーク |
| `fab.reason.batch` | Batch of {lots} lots, {wafers}/{max} wafers | 组批 {lots} 批，{wafers}/{max} 片 | {lots} ロットのバッチ、{wafers}/{max} 枚 |
| `fab.reason.same_recipe` | Same recipe, no setup | 同配方，无需换型 | 同一レシピ、段取りなし |
| `fab.reason.setup` | Setup {min} min | 换型 {min} 分钟 | 段取り {min} 分 |
| `fab.reason.slack` | {h} h slack | 余量 {h} 小时 | 余裕 {h} 時間 |
| `fab.reason.pm_skip` | Skipped: would cross PM at {at} | 跳过：会跨入 {at} 的保养 | 見送り：{at} の PM にかかる |
| `fab.reason.pm_blocked` | Not on {tools}: would cross PM | 不上 {tools}：会跨入保养 | {tools} には載せない：PM にかかる |
| `fab.reason.pm` | PM {from}–{to} | 保养 {from}–{to} | PM {from}–{to} |
| `fab.why.min_met` | minimum load reached | 达到最小装载量 | 最小積載に到達 |
| `fab.why.max_wait` | longest wait reached | 达到最长等待 | 最大待ち時間に到達 |
| `fab.why.no_arrivals` | no more lots coming | 不会再有批次到达 | これ以上ロットが来ない |
| `fab.why.hot_cap` | hot lot could not wait | 急件不能再等 | 特急ロットを待たせられない |
| `fab.why.full` | full | 已满 | 満載 |
| `fab.ov.kWip` | Lots in fab | 在制批次 | 仕掛ロット |
| `fab.ov.kWipSub` | {wait} waiting · {run} in process · {hold} on hold | {wait} 等待 · {run} 加工中 · {hold} 暂扣 | 待ち {wait} · 処理中 {run} · 保留 {hold} |
| `fab.ov.kDone` | Finished so far | 已完成 | 完了済み |
| `fab.ov.kDoneSub` | {ontime} of {due} due so far were on time | 目前到期 {due} 批，其中 {ontime} 批按期 | これまでの納期 {due} 件中 {ontime} 件が納期内 |
| `fab.ov.kTools` | Tools running | 运行中设备 | 稼働中の装置 |
| `fab.ov.kToolsSub` | {idle} idle · {down} down · {setup} in setup | {idle} 空闲 · {down} 宕机 · {setup} 换型 | 待機 {idle} · 停止 {down} · 段取り {setup} |
| `fab.ov.kOtd` | On-time at 48 h | 48 小时准交率 | 48 時間時点の納期遵守率 |
| `fab.ov.kOtdSub` | {n} lots due within the run | 本次运行内到期 {n} 批 | 期間内に納期のロット {n} 件 |
| `fab.ov.kQtime` | Q-time kept | Q-time 达成 | Q-time 遵守 |
| `fab.ov.kQtimeSub` | {v} of {n} windows missed | {n} 个窗口中超时 {v} 个 | {n} 件中 {v} 件超過 |
| `fab.ov.kPrio` | Priority lots late | 延误的优先批次 | 遅れている優先ロット |
| `fab.ov.kPrioSub` | of {n} VIP and hot lots | VIP 与急件共 {n} 批 | VIP・特急 計 {n} ロット中 |
| `fab.ov.bottlenecks` | Bottlenecks | 瓶颈 | ボトルネック |
| `fab.ov.bottlenecksNote` | Busy 85% or more and queue over its limit | 稼动率 85% 以上且队列超限 | 稼働率 85% 以上かつ待ち行列が上限超え |
| `fab.ov.busiest` | Busiest families | 最忙的设备族 | 負荷の高いファミリー |
| `fab.ov.util` | Busy | 稼动 | 稼働 |
| `fab.ov.queue` | Queue | 队列 | 待ち |
| `fab.ov.limit` | limit {n} | 上限 {n} | 上限 {n} |
| `fab.ov.alerts` | WIP pile-ups | 在制品堆积 | 仕掛の滞留 |
| `fab.ov.alertsNote` | {n} families over their queue limit | {n} 个设备族队列超限 | 待ち行列が上限を超えたファミリー {n} 件 |
| `fab.ov.trendUp` | +{n} in 2 h | 2 小时 +{n} | 2 時間で +{n} |
| `fab.ov.trendFlat` | steady | 持平 | 横ばい |
| `fab.ov.trendDown` | −{n} in 2 h | 2 小时 −{n} | 2 時間で −{n} |
| `fab.ov.priority` | VIP and hot lots | VIP 与急件 | VIP・特急ロット |
| `fab.ov.atRisk` | Lots at risk | 有风险的批次 | 要注意ロット |
| `fab.ov.atRiskNote` | {n} lots with 8 h slack or less | 余量 8 小时以内的批次 {n} 个 | 余裕 8 時間以内のロット {n} 件 |
| `fab.ov.recent` | Last 3 hours | 最近 3 小时 | 直近 3 時間 |
| `fab.ov.toolStates` | Tool states | 设备状态 | 装置の状態 |
| `fab.ov.lotStates` | Lot states | 批次状态 | ロットの状態 |
| `fab.ov.wholeRun` | whole 48 h run | 整段 48 小时 | 48 時間全体 |
| `fab.ov.allClear` | No pile-ups right now. | 当前没有堆积。 | 現在、滞留はありません。 |
| `fab.tl.group` | Area | 工艺区 | 工程エリア |
| `fab.tl.family` | Family | 设备族 | ファミリー |
| `fab.tl.allFamilies` | Busiest in this area | 本区最忙 | このエリアで負荷の高い順 |
| `fab.tl.onTool` | On tool | 机台上 | 装置上 |
| `fab.tl.next` | Next up | 接下来 | 次に流す |
| `fab.tl.queueTitle` | Queue in dispatch order | 按派工顺序的队列 | ディスパッチ順の待ち行列 |
| `fab.tl.queueNote` | {n} lots waiting · limit {limit} | {n} 批等待 · 上限 {limit} | 待ち {n} ロット · 上限 {limit} |
| `fab.tl.waited` | waited {min} | 已等 {min} | {min} 待ち |
| `fab.tl.pileup` | Pile-up | 堆积 | 滞留 |
| `fab.tl.bottleneck` | Bottleneck | 瓶颈 | ボトルネック |
| `fab.tl.batchTool` | Batch furnace | 炉管组批 | バッチ炉 |
| `fab.tl.tools` | {n} tools | {n} 台 | {n} 台 |
| `fab.tl.until` | until {t} | 至 {t} | {t} まで |
| `fab.tl.progress` | {p}% done | 完成 {p}% | {p}% 完了 |
| `fab.tl.nothingNext` | Nothing scheduled | 暂无安排 | 予定なし |
| `fab.tl.pmNext` | PM at {t} | {t} 保养 | {t} に PM |
| `fab.tl.step` | step {n} | 第 {n} 步 | ステップ {n} |
| `fab.tl.timeline` | 3 h back, 3 h ahead | 前后各 3 小时 | 前後 3 時間 |
| `fab.tl.pickFamily` | Family | 设备族 | ファミリー |
| `fab.tl.lotsWaiting` | {n} waiting | {n} 批等待 | 待ち {n} |
| `fab.fl.note` | Each dot is a lot at its route position, 0–100%. Colour is lot class; the ring is due-date risk. | 每个点是一个批次在其工艺路线上的位置（0–100%）。颜色表示批次等级，外圈表示交期风险。 | 点は各ロットのルート上の位置（0–100%）です。色はロット区分、外枠は納期リスクです。 |
| `fab.fl.wip` | WIP by process area | 各工艺区在制品 | 工程エリア別の仕掛 |
| `fab.fl.waiting` | Waiting | 等待 | 待ち |
| `fab.fl.running` | In process | 加工中 | 処理中 |
| `fab.fl.hold` | On hold | 暂扣 | 保留 |
| `fab.fl.ahead` | Most ahead of schedule | 最超前 | 最も先行 |
| `fab.fl.behind` | Most behind schedule | 最落后 | 最も遅れ |
| `fab.fl.slackH` | {h} h | {h} 小时 | {h} 時間 |
| `fab.fl.steps` | {n} steps | {n} 步 | {n} ステップ |
| `fab.fl.counts` | {late} late · {risk} at risk · {ok} on track · {done} done | {late} 延误 · {risk} 有风险 · {ok} 按期 · {done} 完成 | 遅れ {late} · 要注意 {risk} · 順調 {ok} · 完了 {done} |
| `fab.fl.legendClass` | Class | 等级 | 区分 |
| `fab.fl.legendRisk` | Risk | 风险 | リスク |
| `fab.fl.progress` | Route progress | 路线进度 | ルート進捗 |
| `fab.lot.search` | Lot id, e.g. Init_Lot_3_17 | 批次号，例如 Init_Lot_3_17 | ロット ID（例：Init_Lot_3_17） |
| `fab.lot.open` | Open | 打开 | 開く |
| `fab.lot.notFound` | No lot {id} | 没有批次 {id} | ロット {id} はありません |
| `fab.lot.pick` | Pick a lot on any screen, or type its id. | 在任意页面点选批次，或输入批次号。 | どの画面からでもロットを選ぶか、ID を入力してください。 |
| `fab.lot.header` | {product} · step {step} of {steps} | {product} · 第 {step} / {steps} 步 | {product} · ステップ {step} / {steps} |
| `fab.lot.due` | Due {t} | 交期 {t} | 納期 {t} |
| `fab.lot.finished` | Finished {t} | 完成于 {t} | {t} に完了 |
| `fab.lot.notFinished` | Not finished within 48 h | 48 小时内未完成 | 48 時間以内に未完了 |
| `fab.lot.slack` | Slack | 余量 | 余裕 |
| `fab.lot.timeline` | Steps in the 48 h run | 48 小时内的工步 | 48 時間内のステップ |
| `fab.lot.colStep` | Step | 工步 | ステップ |
| `fab.lot.colTool` | Tool | 设备 | 装置 |
| `fab.lot.colReady` | Ready | 就绪 | 準備完了 |
| `fab.lot.colStart` | Start | 开始 | 開始 |
| `fab.lot.colWait` | Waited | 等待 | 待ち |
| `fab.lot.colWhy` | Why it was picked | 为何被选中 | 選ばれた理由 |
| `fab.lot.qtime` | Q-time windows | Q-time 窗口 | Q-time 区間 |
| `fab.lot.qtimeRow` | Steps {a} → {b}: {outcome} | 第 {a} → {b} 步：{outcome} | ステップ {a} → {b}：{outcome} |
| `fab.lot.outcome.met` | kept | 达成 | 遵守 |
| `fab.lot.outcome.violated` | missed | 超时 | 超過 |
| `fab.lot.outcome.open` | open | 进行中 | 進行中 |
| `fab.lot.outcome.skipped` | skipped | 已跳过 | スキップ |
| `fab.lot.outcome.superseded` | superseded | 已替代 | 置き換え |
| `fab.lot.outcome.recleaned` | recleaned | 已重洗 | 再洗浄 |
| `fab.lot.skips` | Skipped steps | 跳过的工步 | スキップしたステップ |
| `fab.lot.reworks` | Rework | 返工 | リワーク |
| `fab.lot.recleans` | Recleans | 重洗 | 再洗浄 |
| `fab.lot.upcoming` | Next steps | 后续工步 | この先のステップ |
| `fab.lot.interrupted` | interrupted by a breakdown | 因宕机中断 | 装置停止で中断 |
| `fab.lot.released` | Entered the run at step {n} | 从第 {n} 步进入本次运行 | ステップ {n} から投入 |
| `fab.lot.recent` | Recently opened | 最近查看 | 最近開いたロット |
| `fab.lot.willFinish` | Finishes {t} in this run | 本次运行中将于 {t} 完成 | この運転では {t} に完了 |
| `fab.bt.forming` | Forming | 组批中 | 編成中 |
| `fab.bt.running` | Running | 运行中 | 処理中 |
| `fab.bt.formingNote` | Lots waiting at furnaces, grouped by recipe | 按配方分组、在炉管前等待的批次 | 炉の前で待つロットをレシピごとに表示 |
| `fab.bt.wafers` | {w} wafers (min {min}, max {max}) | {w} 片（最少 {min}，最多 {max}） | {w} 枚（最小 {min}、最大 {max}） |
| `fab.bt.capAt` | Starts anyway in {min} min | {min} 分钟后无论如何开炉 | {min} 分後に積載に関わらず開始 |
| `fab.bt.capPassed` | Longest wait passed {min} min ago | 已超过最长等待 {min} 分钟 | 最大待ち時間を {min} 分超過 |
| `fab.bt.waitingFor.wafers` | Waiting for wafers | 等待晶圆凑满 | ウェーハ待ち |
| `fab.bt.waitingFor.tool` | Waiting for a free furnace | 等待空闲炉管 | 空き炉待ち |
| `fab.bt.hot` | Hot lot inside | 含急件 | 特急ロットあり |
| `fab.bt.started` | Last start {t} on {tool} | 上次 {t} 在 {tool} 开炉 | 前回 {t} に {tool} で開始 |
| `fab.bt.ends` | Ends {t} | {t} 结束 | {t} 終了 |
| `fab.bt.lotsN` | {n} lots | {n} 批 | {n} ロット |
| `fab.bt.none` | No furnace batch at this time. | 此时没有炉管批次。 | この時刻に炉バッチはありません。 |
| `fab.bt.queued` | {n} lots queued | {n} 批排队 | {n} ロット待ち |
| `fab.ev.search` | Filter by lot or tool | 按批次或设备筛选 | ロットまたは装置で絞り込み |
| `fab.ev.kinds.down` | Breakdowns | 宕机 | 装置停止 |
| `fab.ev.kinds.pm` | PM | 保养 | PM |
| `fab.ev.kinds.batch` | Batches | 组批 | バッチ |
| `fab.ev.kinds.priority` | Priority lots | 优先批次 | 優先ロット |
| `fab.ev.kinds.rework` | Rework | 返工 | リワーク |
| `fab.ev.kinds.reclean` | Recleans | 重洗 | 再洗浄 |
| `fab.ev.kinds.qtime_miss` | Q-time misses | Q-time 超时 | Q-time 超過 |
| `fab.ev.kinds.done` | Finished | 完成 | 完了 |
| `fab.ev.kinds.skip` | Skips | 跳步 | スキップ |
| `fab.ev.down` | {tool} broke down until {until}. | {tool} 宕机，至 {until}。 | {tool} が停止、{until} まで。 |
| `fab.ev.downLots` | {tool} broke down until {until}; {n} lots interrupted. | {tool} 宕机，至 {until}；{n} 个批次被中断。 | {tool} が停止、{until} まで。{n} ロットが中断。 |
| `fab.ev.downForced` | Scenario: {tool} taken down until {until}. | 场景设定：{tool} 停机至 {until}。 | シナリオ：{tool} を {until} まで停止。 |
| `fab.ev.pm` | {tool} went into PM until {until}. | {tool} 开始保养，至 {until}。 | {tool} が PM に入りました（{until} まで）。 |
| `fab.ev.batch` | {tool} started a batch: {n} lots, {wafers} wafers, {why}. | {tool} 开炉：{n} 批，{wafers} 片，{why}。 | {tool} でバッチ開始：{n} ロット、{wafers} 枚、{why}。 |
| `fab.ev.priority` | {cls} lot {lot} started step {step} on {tool}. | {cls}批次 {lot} 在 {tool} 开始第 {step} 步。 | {cls}ロット {lot} が {tool} でステップ {step} を開始。 |
| `fab.ev.rework` | {lot} failed step {step} on {tool} and needs rework. | {lot} 在 {tool} 的第 {step} 步未通过，需要返工。 | {lot} は {tool} のステップ {step} で不合格、リワークが必要です。 |
| `fab.ev.reworkRedo` | {lot} failed step {step} on {tool}; redo on {redo} at {at}. | {lot} 在 {tool} 的第 {step} 步未通过；{at} 在 {redo} 重做。 | {lot} は {tool} のステップ {step} で不合格。{at} に {redo} でやり直し。 |
| `fab.ev.reclean` | {lot} went back to step {origin} for a reclean. | {lot} 退回第 {origin} 步重洗。 | {lot} は再洗浄のためステップ {origin} に戻りました。 |
| `fab.ev.qtime_miss` | {lot} missed its Q-time before step {step} by {over} min. | {lot} 在第 {step} 步前 Q-time 超时 {over} 分钟。 | {lot} はステップ {step} の前で Q-time を {over} 分超過。 |
| `fab.ev.doneOk` | {lot} finished on time. | {lot} 按期完成。 | {lot} が納期内に完了。 |
| `fab.ev.doneLate` | {lot} finished {h} h late. | {lot} 完成，延误 {h} 小时。 | {lot} が {h} 時間遅れで完了。 |
| `fab.ev.skip` | {lot} skipped step {step}. | {lot} 跳过第 {step} 步。 | {lot} がステップ {step} をスキップ。 |
| `fab.ev.count` | {n} events up to {t} | 截至 {t} 共 {n} 条事件 | {t} までに {n} 件 |
| `fab.ev.breakdowns` | Breakdowns | 宕机 | 装置停止 |
| `fab.ev.bdLots` | Lots hit: {lots} | 受影响批次：{lots} | 影響ロット：{lots} |
| `fab.ev.bdOpen` | still down at 48 h | 48 小时结束时仍宕机 | 48 時間終了時も停止中 |
| `fab.ev.bdDur` | {min} min | {min} 分钟 | {min} 分 |
| `fab.kp.note` | Calculations adapted from Schedule_Viewer, fed by the SMT2020 run. The time slider does not change this page. | 计算逻辑改编自 Schedule_Viewer，数据来自 SMT2020 运行。时间滑块不影响本页。 | 計算は Schedule_Viewer から移植し、SMT2020 の実行結果を入力にしています。時刻スライダーはこのページに影響しません。 |
| `fab.kp.metric` | Metric | 指标 | 指標 |
| `fab.kp.periods.day1` | Day 1 | 第 1 天 | 1日目 |
| `fab.kp.periods.day2` | Day 2 | 第 2 天 | 2日目 |
| `fab.kp.periods.all` | 48 h | 48 小时 | 48 時間 |
| `fab.kp.rows.onTime` | On-time rate, finished lots | 准交率（已完成批次） | 納期遵守率（完了ロット） |
| `fab.kp.rows.completed` | Lots finished | 完成批次 | 完了ロット数 |
| `fab.kp.rows.avgDelay` | Average delay of late lots | 延误批次的平均延误 | 遅れロットの平均遅れ |
| `fab.kp.rows.qtime` | Q-time kept | Q-time 达成率 | Q-time 遵守率 |
| `fab.kp.rows.setupRate` | Setup share of tool time | 换型占设备时间 | 段取りが占める割合 |
| `fab.kp.rows.waitRate` | Tool idle share | 设备空闲占比 | 装置の待機割合 |
| `fab.kp.rows.moves` | Lot moves | 批次移动数 | ロット移動数 |
| `fab.kp.rows.wafers` | Wafer moves | 晶圆移动数 | ウェーハ移動数 |
| `fab.kp.rows.batches` | Furnace batches | 炉管批次 | 炉バッチ数 |
| `fab.kp.rows.batchFill` | Batch fill | 装载率 | バッチ積載率 |
| `fab.kp.rows.grouping` | Same-recipe grouping | 同配方连续率 | 同一レシピ連続率 |
| `fab.kp.rows.queue` | Mean queue per step | 每步平均排队 | ステップあたり平均待ち |
| `fab.kp.rows.xfactor` | Mean x-factor | 平均 X 因子 | 平均 X ファクター |
| `fab.kp.activity` | Where tool time went | 设备时间去向 | 装置時間の内訳 |
| `fab.kp.act.production` | Processing | 加工 | 処理 |
| `fab.kp.act.setup` | Setup | 换型 | 段取り |
| `fab.kp.act.down` | Down | 宕机 | 停止 |
| `fab.kp.act.pm` | PM | 保养 | PM |
| `fab.kp.act.idle` | Idle | 空闲 | 待機 |
| `fab.kp.load` | Load by area | 各工艺区负荷 | 工程エリア別の負荷 |
| `fab.kp.classWait` | Mean queue per step by class | 各等级每步平均排队 | 区分別のステップあたり平均待ち |
| `fab.whatifOpen` | Open this what-if in the fab views | 在工厂视图中打开这个假设 | この試算を工場ビューで開く |
| `fab.dayShort` | D{d} | 第{d}天 | {d}日目 |
