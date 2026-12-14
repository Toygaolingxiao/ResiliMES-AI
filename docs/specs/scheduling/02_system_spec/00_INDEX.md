# 02 · 排程核心系统式样书总纲（System Specification Index）

- **文档编号**：`SCHED-SS-v2.2`（契约版本 `scheduling.io/v2`）
- **日期**：2026-12-14
- **状态**：已清理 Issue #211 P0/P1-9 审计项（唯一规范，取代早期草案）
- **上位文档**：[01_REQUIREMENTS.md](../01_REQUIREMENTS.md)（`SCHED-RD-v1.0`）
- **协同基线**：
  - [DATA_SCHEMA.md](../../../design/DATA_SCHEMA.md) & `resilimes/schema/catalog.py`（41 张强类型列式 Parquet/Arrow 交换表）
  - [CONSTRAINT_SEMANTICS.md](../../../design/CONSTRAINT_SEMANTICS.md)（33 类 Fab 约束语义与 7 条公共规则）

---

## 1. 分册结构与职责划分

| 分册 | 文件 | 核心职责 | 对应外部契约 |
|---|---|---|---|
| **第 1 册** | [01_CUT_AND_INPUT.md](./01_CUT_AND_INPUT.md) | 动静分离原则、7 步初始断面裁定表、SEMI E10 六态与批次五态说明、`ScheduleInput` 完整 Schema、分级刷新主数据引用、三级诊断码 | `IF-IN-01~04` |
| **第 2 册** | [02_OUTPUT_AND_DUAL_VIEW.md](./02_OUTPUT_AND_DUAL_VIEW.md) | `ScheduleOutput` 完整 Schema、ResiliMES 中性事件枚举（含 PM/故障/换型/搬送）、`what-next`/`where-next` 一致性公式、导出 `schedule_events` 与 `aux_resource_events` | `IF-OUT-01`、`IF-OUT-02` |
| **第 3 册** | [03_CONSTRAINTS_AND_FEASIBILITY.md](./03_CONSTRAINTS_AND_FEASIBILITY.md) | 统一三值可行性接口（`allowed/denied/unknown`）、v1 10 类物理约束精确边界与等号规则、Q-time 4 种锚点及链式/嵌套并存、与 33 类约束演进映射 | `CONSTRAINT_SEMANTICS.md` |
| **第 4 册** | [04_LIFECYCLE_AND_CONTROL.md](./04_LIFECYCLE_AND_CONTROL.md) | 计划生命周期状态机、8 行生效与续期决策表、分级冷却防风暴规则、P3 跟随与 9 类偏离退回协议、上行 `Feedback` | `IF-OUT-01`、`IF-OUT-03` |
| **第 5 册** | [05_SOLVER_AND_EVAL_IF.md](./05_SOLVER_AND_EVAL_IF.md) | `Scheduler` 纯函数协议、规则/混合 CP-SAT/硬约束掩码 DRL 三类解法接入规格、耗时上限与降级退回码、P5 三档证据 `Provenance` 与离线重放包 | `IF-OUT-02` |
| **附属分表** | [tables/00_TABLE_INDEX.md](./tables/00_TABLE_INDEX.md) | **15 份逐表逐项定义书（一表一文件）**：主数据 10 份 + 动态断面 3 份 + 输出 2 份，含物理列、类型、PK/FK、可空、单位、值域、业务说明与校验规则 | 全部 I/O 分表 |

---

## 2. 双层数据契约与动静分离原则

1. **持久化与交换层（`resilimes/schema/catalog.py`，41 张 Parquet/Arrow 表）**：`catalog.py` 为持久化列式交换的唯一真值。本规格附属的 15 份分表定义是这 41 张表的 **v1 活跃子集**，全部遵守 `catalog.py` 的 `snapshot_id` 主键前缀与整秒时长精度。输出侧坚持**底层分表存储、甘特视图合并渲染**：`schedule_events.parquet` 严格保持 `catalog.py` 现有 non-nullable 定义（仅装生产事件），非生产机台占用（`SETUP / PM / DOWN / BLOCKED`）拆至独立子表 `tool_nonprod_events.parquet`。
2. **P2 运行态内存契约（`ScheduleInput` → `ScheduleOutput`，`scheduling.io/v2`）**：每次排程只切动态状态（设备实时态与 `SBY` 历史、批次当前态与前道记录、已打开 Q-time 计时器、辅助资源占用、冻结区继承），通过 `master_ref` 引用共享主数据缓存。

---

## 3. 全局时间、版本号、哈希与边界约定

1. **统一 `int64` 毫秒（`*_ms`）**：
   - 运行态所有时间戳与时长统一使用相对 `epoch_utc`（UTC 微秒基准点）的 **`int64` 毫秒（小数点后 3 位秒）**，同单位运算消除单位换算错误与浮点误差。
   - 导入上游 MES / Arrow `timestamp_us`（6 位微秒，UTC）时，在接入层先按微秒排序裁定事件先后，再换算为 `int64` 毫秒；CP-SAT 求解器内部按保守安全方向缩放到秒（加工/换型时长 `ceil(ms / 1000)`、Q-time 截止与交期 `floor(ms / 1000)`，确保缩放后不产生假可行解）；导出 Parquet 时按 `epoch_utc + offset_ms * 1000` 转回 `timestamp[us, UTC]`。
2. **人类可读版本号 + 双内容哈希**：
   - `snapshot_id` 与 `plan_id` 采用 `YYYYMMDDHHMMSS_mmm`（同毫秒追加序号 `_01`），便于工程师检索与目录排序。
   - 哈希拆为两级：`input_hash`（SHA-256 覆盖完整 `ScheduleInput`，用于离线重放与审计）+ `group_state_hash`（按 `tool_group_id` 计算局部哈希，单机群变动不作废全厂计划）。
3. **分级视界**：
   - 全厂滚动排程视界 `horizon_ms`：默认 **`24h`（`86_400_000 ms`）**，可配 `24h–72h`。
   - 瓶颈 CP-SAT 精确求解子窗 `exact_window_ms`：默认 `4h–8h`，其余时段由启发式顺接。
   - 冻结区 `freeze_policy`：默认 `max_lots = 2` 或 `max_ms = 1_800_000`（30 分钟），先到为准。
4. **半开区间与等号边界**：
   - 所有时间块采用半开区间 `[starts_at_ms, ends_at_ms)`，`A.ends_at_ms == B.starts_at_ms` 不重叠。
   - 有效期 `now_ms < valid_until_ms` 有效，`>=` 过期；变动率 `nervousness <= 0.4` 允许替换，`>` 须有净改善；续期 `renew_count < 3` 允许续期；合批 `batch_min <= count <= max_batch_lots` 且 `sum(wafers) <= max_batch_wafers` 合法；Q-time `target_anchor_ms <= deadline_at_ms` 满足。
5. **缺失值与零值分离**：`null`（`None`）表示未知或无此约束，绝不编码为 `0`。缺失主数据导致的可行性判定返回 `unknown`，生产排程/派工按 `denied` 处理并单独计数。

---

## 4. 需求追溯总表（阶段 1 `REQ-*` → 阶段 2 分册）

| 要件分组 | 要件编号 | 承接分册 |
|---|---|---|
| 初始断面裁定 | `REQ-F-01~07` | 第 1 册 [01_CUT_AND_INPUT.md](./01_CUT_AND_INPUT.md) |
| 双视角输出与审计 | `REQ-F-08~12` | 第 2 册 [02_OUTPUT_AND_DUAL_VIEW.md](./02_OUTPUT_AND_DUAL_VIEW.md) |
| 多解法与硬护栏 | `REQ-F-13~15` | 第 5 册 [05_SOLVER_AND_EVAL_IF.md](./05_SOLVER_AND_EVAL_IF.md) |
| 重排触发与 P2/P3 分工 | `REQ-F-16~18` | 第 4 册 [04_LIFECYCLE_AND_CONTROL.md](./04_LIFECYCLE_AND_CONTROL.md) |
| 10 类物理约束与公共规则 | `REQ-C-01~10` | 第 3 册 [03_CONSTRAINTS_AND_FEASIBILITY.md](./03_CONSTRAINTS_AND_FEASIBILITY.md) |
| 异常与降级 | `REQ-E-01~05` | 第 1 册 §4、第 4 册 §2、第 5 册 §4 |
| 非功能要件 | `REQ-NF-01~07` | 总纲 §2–3、第 1 册 §2.1、第 5 册 §3 |
