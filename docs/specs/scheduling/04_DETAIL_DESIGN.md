# 04 · 详细设计

状态：设计稿（2026-12-17）。字段级、伪代码级，照此可写代码。每条 DD 追溯到
式样。状态字段以 `resilimes/smt/simulate.py` 的 `_Sim.__init__`
（743 行起）实测盘点为准，不凭空发明；新框架字段与之对应，改名处
标注原名。

规模基线（实测）：family 106、机台 1,313、area 12、lot 2,156、
路线 10 条 242–583 步、recipe 741、PM 行 79、setup 边 177。

## 1. 状态字段全清单（DD-STA-01）

`_Sim` 属性分四类：**核心状态**（推进必需，进快照）、**派生/缓存**
（可重算，不进快照或进但可校验）、**统计**（只读累计，不影响
推进）、**配置/钩子**（输入，不进快照）。新框架 `State` 只含核心
状态；统计移出为 `RunStats`；钩子移出为运行配置。

### 1.1 lot 组（每 lot 一份，n=2,156）

| 新字段 | 类型 | 原 `_Sim` 字段 | 类别 |
|---|---|---|---|
| step | int | step | 核心 |
| ready_ms | int64 | ready（秒 float） | 核心 |
| entry_ms | int64 | entry | 核心 |
| waiting | bool | waiting | 核心 |
| lot_tool | int（-1 无） | lot_tool | 核心 |
| dedicate_tool | int（-1 无） | dedicate_tool | 核心 |
| rework_count | int | rework | 核心 |
| finished_ms | int64（-1 未完） | finished_at | 核心 |
| in_hold | bool | in_hold | 核心 |
| start_gen | int | start_gen | 核心（计划模式） |
| due_ms / value | int64 / float | due / value（可被 hot 提升改写） | 核心（运行期副本） |
| raw_remain | float | raw_remain | 派生（路线 remain 查表） |
| lot_no | int | lot_no | 派生（id 解析） |

### 1.2 Q-time 组（每 lot 一份）

| 新字段 | 类型 | 原字段 | 类别 |
|---|---|---|---|
| cqt_target | int（-1 无窗） | cqt_at | 核心 |
| cqt_origin | int | cqt_from | 核心 |
| cqt_deadline_ms | int64 | deadline | 核心 |
| cqt_limit_ms | int64 | cqt_limit | 核心 |
| cqt_inherited | bool | inherited | 核心 |
| cqt_gen | int | qgen | 核心（过期截止事件判别） |
| cqt_pending | bool | q_pending | 核心 |
| qcause | dict[lot,str] | qcause | 统计 |
| qout/qinh | dict[bucket,int] | qout/qinh，bucket=met/late/held/recleaned/expired/live/skipped | 统计 |
| causes/miss_classes/hq_causes | dict | 同名 | 统计 |

### 1.3 tool 组（每机台一份，1,313）

| 新字段 | 类型 | 原字段 | 类别 |
|---|---|---|---|
| running_head | int（-1 空闲） | running | 核心 |
| on_tool | list[lot] | on_tool | 核心 |
| tool_gen | int | tool_gen | 核心（过期完成事件判别） |
| tool_recipe | int | tool_recipe | 核心 |
| busy_until_ms | int64 | busy_until | 核心 |
| piece_started_ms / piece_proc_ms | int64 | piece_started / piece_proc | 核心（停机中断判定） |
| wakes | int | wakes | 核心（唤醒去重计数） |
| busy_litho/busy_scanner | bool | 同名 | 统计辅助 |

### 1.4 queue / family 组（每 family 一份，106）

| 新字段 | 类型 | 原字段 | 类别 |
|---|---|---|---|
| queues | list[list[lot]] | queues | 核心 |
| depth | list[int] | depth | 核心（与 queues 长度一致性不变量） |
| idle | list[list[tool]] | idle | 核心 |
| threshold | list[int] | threshold = max(wip_floor, wip_per_tool×tools) | 配置派生 |
| seen_over | list[bool] | seen_over | 统计 |
| batch_family | list[bool] | batch_family | 派生（路线 batch_max>0） |
| inproc | dict[(route,step),set[lot]] | inproc（键为编码 int） | 派生索引（合批到达预测） |
| last_recipe_ready | dict[recipe,int] | 同名 | 派生（每决策重算） |

### 1.5 预留组（fix3 有界机台预留，开关控制）

res_lot/res_since/res_until/res_cool（每机台）、res_fam（每 family）、
res_by_lot、inbound（每 family 的 lot→(eta,latest,step)）、hold_plan。
类别：核心（开关开启时）；统计：res_count/res_time/res_out。
新框架归 M04 预留的一种实例，默认关（与现行默认一致）。

### 1.6 全局组

| 新字段 | 原字段 | 类别 |
|---|---|---|
| clock_ms | clock | 核心 |
| heap | heap：(moment, seq, kind, slot, gen) 五元组 | 核心 |
| seq | seq（事件序 tie-break） | 核心 |
| downs / pm | downs / pm：每机台窗口表（输入抽样/日历展开） | 输入 |
| params | params（ParameterPack，带 hash） | 配置 |
| policy/seed/horizon/transport 等 | 同名构造参数 | 配置 |
| plan 相关：plan_lot/plan_rank/plan_band/sched/sched_gone/deviations | 同名 | 计划模式核心/统计 |
| 估计缓存：fam_wait/flow_wait/risk_memo/place_* | 同名 | 派生缓存（tick 刷新） |
| KPI 累计：violations/steps_done/setup_time/reworks/repins/skipped/gated/recleans/held/hold_time/batch_*/class_*/overrides/moves 等约 30 项 | 同名 | 统计，移出 State |
| 钩子：lead/gap_recorder/decision_recorder/shadow_run/fz/hq/faults/layout/progress | 同名 | 配置/钩子，移出 State |

字段计数：核心状态约 45 项（含组内逐 lot/tool/family 数组），
派生/缓存约 15 项，统计约 40 项，配置/钩子约 20 项。快照只含
核心状态 + clock + heap + seq。

## 2. 事件与转移（DD-STA-02..08）

事件集与现行一致（保证对拍可比）：`DONE / DOWN_START / DOWN_END /
WAKE / ARRIVE / QDEADLINE / TICK`，堆元素 `(moment_ms, seq, kind,
slot, gen)`，seq 单调递增作 tie-break，禁止同刻顺序依赖 dict 序。

| 编号 | 转移 | 伪代码要点 | 追溯 |
|---|---|---|---|
| DD-STA-02 | 落定 apply | 校验成员 waiting 且 family 匹配（失效成员整批重选，SPEC-STA-02）；关 Q-time 窗（met/late）；出队 depth-1；piece = max(成员 cycle+setup)；tool_gen+1；running/on_tool/tool_recipe 更新；dedicate 记录/改绑计数；push DONE(finish, gen)；busy_until=finish | SPEC-STA-02 |
| DD-STA-03 | 完成 DONE | gen 不符丢弃（过期事件）；on_tool 清空；逐成员 finish_lot；try_start 该机台 | SPEC-STA-01/03 |
| DD-STA-04 | finish_lot | 开新 Q-time 窗（route cqt_limit>0）；跳过未抽检步（measured 规则，关窗记 skipped）；末步记 finished；否则 step+1、send（搬运 1/3 分钟档位，跨楼档位开关控制）→ ARRIVE | SPEC-STA-03/04 |
| DD-STA-05 | 到达 ARRIVE | q_pending 且窗开 → expire；否则 ready=now、waiting=true、入队 depth+1、wake_family（全部空闲机台各看一次，防绑定 lot 饿死） | SPEC-STA-01 |
| DD-STA-06 | Q-time 截止 | gen 不符丢弃；waiting 中立即 expire，否则 q_pending=true 待入队处理。expire：可再清洗（湿法源头、首次、窗内）→ step 回源头步重排；否则 hold 30 分钟后 ARRIVE 重入。结局计数七桶，继承/新开分开 | SPEC-STA-04 |
| DD-STA-07 | 停机 DOWN_START | 取消预留；加工中 lot：已到完成时刻按完成处理，否则 rework（等 30 分钟、重做同工序、任意合格机台）；tool_gen+1 使原 DONE 过期；busy 统计回滚；wake_family（绑定 lot 可改绑兄弟机台） | SPEC-STA-05 |
| DD-STA-08 | tick / wake | tick 只刷新估计、预留计划、快照，不直接开工（派工事件触发）；wake 触发 try_start：PM 内则 push PM 结束 wake；预留机台按预留规则；否则 dispatch 选批→判定→apply，无可选则按 wake_at 挂 wake 并入 idle 表 | SPEC-STA-01 |

不变量（每转移后可断言，REQ-E-07）：
1. lot 恰处一态：waiting / on_tool / 搬运中（heap 有 ARRIVE）/
   hold 中 / finished，不重不漏。
2. depth[fam] == len([lot in queues[fam] if waiting 且 family 匹配])。
3. running[tool]>=0 ⇔ on_tool[tool] 非空；lot_tool 与 on_tool 互逆。
4. cqt_target>=0 ⇔ 窗开；deadline>0；gen 与 heap 中 QDEADLINE 对应。
5. heap 事件 moment 非递减弹出；clock 单调。

确定性：随机只来自停机抽样（种子注入，窗口表在运行前生成为
输入）；推进内无随机、无墙钟依赖（耗时统计除外，不进状态）。
快照 = 核心状态规范序列化 + hash；恢复后 heap/seq 原样续跑。

## 3. 约束判定算法（DD-JDG-01..06）

```python
def check(action, state, table, master) -> Verdict:
    evidence, penalties = [], []
    for row in table.enabled_rows_sorted_by_k():   # K 段序
        if not row.scope.matches(action): continue
        result = MECHANISMS[row.mechanism].check(row, action, state, master)
        # result: allowed | denied(ev) | unknown(ev) | soft(penalty)
        collect(result)
        if short_circuit and result is denied: break   # 热路径模式
    value = denied if any denied else unknown if any unknown else allowed
    return Verdict(value, evidence, penalties)
```

| 编号 | 机制判定要点 | 追溯 |
|---|---|---|
| DD-JDG-01 | M01：各来源集合交集；override 来源取最高 priority 者再交 intersect 来源；空集=denied，来源数据缺=unknown；inhibit 通用规则表键列可空通配，例外表独立；证据列每来源贡献/压制 | SPEC-JDG-02/07 |
| DD-JDG-02 | M02：start≥各最早界；禁始窗/禁重叠窗按行声明语义；等号通过；日历区间树按作用域查 | SPEC-JDG-07 |
| DD-JDG-03 | M03+M09：顺序 start≥prev_end+搬运；栈帧进出只许声明返回步；Q-time end-start≤limit 等号过，嵌套逐窗查，shield 估剩余最短路径不可达则 denied（硬窗）/flag（软模式） | SPEC-JDG-02 |
| DD-JDG-04 | M04+M10+M11：占用剖面区间树查任一时刻需求和≤容量，等号过；辅助资源个体 no-overlap + 库存 cumulative；搬运路线掩码 + 容量 + arrival≤next_start；段封锁角色互斥变体 | SPEC-JDG-07 |
| DD-JDG-05 | M05+M07+M08：setup/interval 不等式、耗材切换预留、dummy 分割、计数器跨阈值强制保养；绑定机台单元素掩码 + re-pin 条件；配对原子预留同 start、伙伴按 id 消费 | SPEC-JDG-02 |
| DD-JDG-06 | M06+M12：指示编译为 M01 来源或 M12 罚项，过期不生效，目标不存在=unknown；软罚 = 权重×(rank 位移+机台不匹配+纳期 tardiness) | SPEC-JDG-04 |

增量 vs 全量：派工热路径用增量判定（状态视图带占用剖面/队列
索引，单次判定只查相关行与区间）；validator 全量复算（§5）。
两者共用机制函数，区别只在状态构建方式——一致性由 IT-04 采样
对拍保证，不靠口头。

性能预算（REQ-NF-08）：48h 运行事件数以现行仿真器实测为锚
（dispatch_decisions 计数）；每次 dispatch 候选池受 candidate_cap
截断（现行参数包），判定次数 ≈ decisions × 池均值。预算：判定
总耗时 ≤ 运行总耗时 30%，单次 p95 记录进运行报告。超预算先优化
M01 规则表索引与 M04 区间树，不许砍判定行数蒙混。

unknown 传播：任一行 unknown 且无 denied → 结果 unknown；证据
保留全部 unknown 行。unknown 不进占用剖面、不落定、不计数为
违规，单独计 unknown 率 = unknown 判定数 / 总判定数（按行拆分
报告）。

## 4. 派工/求解内部（DD-SOL-01..05）

强规则搬运清单（以现行 `dispatch/select.py` + `simulate.py` 为准，
规则不改、只换数据来源）：

1. 候选池：family 队列中 eligible（绑定机台规则）且 ready 的 lot；
   冻结区过滤（开关）。
2. 候选截断：candidate_cap / over_cap_limit（深度超阈值时收紧），
   cheap 键预排 + slack 救援 + Q-time 窗内 shortlist（fix1）。
3. 可行过滤：PM 不跨越、硬 Q-time 准入（hq.admit，开关）、下游
   就绪门（downstream_ready）。
4. 合批：同 recipe 合批 pick_batch（batch_min/max、最大等待、
   hot 批等待），合批成员可来自截断外同 recipe 队列；硬 Q-time
   合批联合准入。
5. 单件排序：rank 键（tiered_key：等级、slack、setup、ped 风险）
   取最小；与合批首成员比 rank 决定。
6. 预留（fix3，开关）：tick 的 hold_plan + 有界机台预留。
7. 策略变体：fifo / edd / cr / smt_rule（数据集规则）/ resilimes
   （默认强规则），rank 键切换，判定层不变。

| 编号 | 设计 | 追溯 |
|---|---|---|
| DD-SOL-01 | 规则派工器 = 上述 7 步搬到 ScheduleInput + StateKernel 上；每步的过滤改走判定接口，排序键不变 | SPEC-SOL-01/02 |
| DD-SOL-02 | CP-SAT 接入：启发式暖启动→Top-K 瓶颈机群（默认 5）+ Q-time 链、exact 窗（默认 4h）int64 毫秒建模、合批 Load 固定成员优化指派与顺序、接缝回填重推、超时退暖启动 | SPEC-SOL-04/05 |
| DD-SOL-03 | RL mask：候选动作集逐个 check，denied/unknown 分维；特征抽取带缺失掩码；掩码全空降级规则 | SPEC-SOL-03 |
| DD-SOL-04 | 降级链：CP-SAT/RL 失败→规则；规则异常→FIFO/Q-time 安全规则；全部写 provenance | SPEC-SOL-04 |
| DD-SOL-05 | 时间预算与中断：求解器带 deadline 参数，超时返回当前最佳可行解或降级；单飞锁在 control 层，求解不被强杀 | SPEC-SOL-05 |

## 5. 输出+复算（DD-VAL-01..04）

| 编号 | 设计 | 追溯 |
|---|---|---|
| DD-VAL-01 | 输出结构沿用双视图；事件 kind 枚举、lot_members、reason_code 按既有第 2 册；provenance 带表版本 hash、停用行、fallback | SPEC-VAL-01/03 |
| DD-VAL-02 | validator 流程：①结构检查（双射、字段相等、搬送衔接、unscheduled 互斥）；②从断面重建初始状态，按事件时间序逐个 apply 前先 check，denied/unknown 记违规/unknown 清单；③完整性（冻结缺失、必填步缺失、Q-time 视界末判定）；④KPI 独立重算与输出 metrics 比对 | SPEC-VAL-02/04 |
| DD-VAL-03 | 独立性边界：validator 不 import solvers/ 与 state/transition 的增量索引；状态重建用自己的慢速路径；共用仅机制语义函数与约束表。理由：派工增量索引的 bug 不许在复算里同源复现 | BD-07、REQ-F-24 |
| DD-VAL-04 | 报告：结论、违规清单、unknown 清单与率（按行拆分）、停用行、表 hash、KPI 重算值。格式为结构化对象 + 人读摘要 | SPEC-VAL-03 |

对拍基线方法（REQ-F-20）：同 seeds 1–3、48h、resilimes 策略、
plan+hard 口径，与 `benchmark_ci_lock.json` 的 8 个 LOCK_KEYS 逐位
比对；数据文件 hash 与参数包 hash 先核对一致再比 KPI，口径不一致
的比对作废。7 天 kpi-baseline 与 plan 模式 71/486.7/82.12 历史
引用分开，不混口径。

## 6. 输入断面内存结构（DD-IN-01）

引用既有第 1 册，不重写。补内存层：`ScheduleInput` 为 frozen
dataclass 树，映射字段用排序 KV 元组（BD-04 纪律）；`input_hash`
= 规范 JSON（键排序、int64 毫秒、None 显式）的 SHA-256；
`group_state_hash` 按 tool_group 分片同法。版本：schema_version
字符串 + master_ref 表版本 + 约束表 hash 三者随运行记录钉住。
