# 02 · 排程核心系统式样书总纲（System Specification Index）

> **状态（2026-12-19）**：模块边界以 `docs/ARCHITECTURE.md` 为准。契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集。约束语义以 12 机制 + 约束表为准，旧 33 类编号只作 legacy 追溯。本文件是系统式样，不表示规则 `schedule()` 已写出完整机台时间轴。

- **文档编号**：`SCHED-SS-v2.4`（契约版本 `scheduling.io/v2`）
- **日期**：2026-12-19
- **状态**：设计稿（阶段 2：系统式样）。G2 尚未按本稿重新评审
- **上位文档**：[01_REQUIREMENTS.md](../01_REQUIREMENTS.md)（`SCHED-RD-v1.2`）、[01_REQUIREMENTS_ADDENDUM.md](../01_REQUIREMENTS_ADDENDUM.md)
- **协同基线**：
  - [`docs/ARCHITECTURE.md`](../../../ARCHITECTURE.md)（模块边界）
  - [DATA_SCHEMA.md](../../../design/DATA_SCHEMA.md) & `resilimes/schema/catalog.py`（41 张强类型列式 Parquet/Arrow 交换表 `schema/v1`，本规格以 `v2` 为主并完整吸收 `v1` 必需列）
  - [CONSTRAINT_MECHANISMS.md](../../../design/CONSTRAINT_MECHANISMS.md)（12 机制 + 约束表，旧 33 类只作 legacy 追溯）
  - [03_BASIC_DESIGN_ADDENDUM.md](../03_BASIC_DESIGN_ADDENDUM.md)（BD-05..14）
  - `resilimes/optimize/explain_bridge.py` & `resilimes/explain/schema.py`（explain 三档证据契约）

---

## 1. 分册结构与职责划分

| 分册 | 文件 | 核心职责 | 对应外部契约 |
|---|---|---|---|
| **第 1 册** | [01_CUT_AND_INPUT.md](./01_CUT_AND_INPUT.md) | 动静分离原则、7 步初始断面裁定表、SEMI E10 六态与批次物理四态（含正交返工属性）、`ScheduleInput` 完整 Schema、全量主数据引用、三级诊断码字典与 SMT2020 合成适配规范 | `IF-IN-01~04` |
| **第 2 册** | [02_OUTPUT_AND_DUAL_VIEW.md](./02_OUTPUT_AND_DUAL_VIEW.md) | `ScheduleOutput` 完整 Schema、ResiliMES 中性事件枚举、`what-next`/`where-next` 双射一致性公式（含 `pass_count` 返工重入）、物理二次搬送拆分、导出 `schedule_events` / `tool_nonprod_events` / `aux_resource_events` | `IF-OUT-01`、`IF-OUT-02` |
| **第 3 册** | [03_CONSTRAINTS_AND_FEASIBILITY.md](./03_CONSTRAINTS_AND_FEASIBILITY.md) | 统一三值可行性接口（`allowed/denied/unknown`）、v1 10 类物理约束精确边界、等号与时态语义、Tube/Port 与炉管内缓存分层、Q-time 四锚点与 `OPEN_BREACHED` 告警及次序、机制覆盖范围 | `CONSTRAINT_MECHANISMS.md` |
| **第 4 册** | [04_LIFECYCLE_AND_CONTROL.md](./04_LIFECYCLE_AND_CONTROL.md) | 计划生命周期状态机、8 场景生效与不滚雪球续期决策表、单飞锁与 `schedule` 职责边界（仅看 `ScheduleInput`）、边沿触发防风暴规则、计划视图读取与 9 类偏离记录、上行 `ScheduleFeedback` | `IF-OUT-01`、`IF-OUT-03` |
| **第 5 册** | [05_SOLVER_AND_EVAL_IF.md](./05_SOLVER_AND_EVAL_IF.md) | `Scheduler` 纯函数协议、规则/混合 CP-SAT（`int64` 毫秒直建）/硬约束掩码 DRL 三类解法接入规格、外置统一评分器与 `Top-K` / `min_improve` 默认口径、耗时上限与降级码、explain 三档证据 `PlanProvenance` 与离线重放包 | `IF-OUT-02` |
| **附属分表** | [tables/00_TABLE_INDEX.md](./tables/00_TABLE_INDEX.md) | **23 份逐表逐项定义书（8 大业务域）**：完整覆盖 41 张 `catalog.py` 表（以 `v2` 为主并吸收 `v1` 必需列）、6 张 `v2` 扩展持久化表及运行态动态断面/输出/审计/反馈表，附 `v1 → v2` 迁移对照清单 | 全部 I/O 分表 |

---

## 2. 双层数据契约与 `v2` 吸收 `v1` 演进原则

1. **持久化与交换层（`v2` 为主、完整吸收 `catalog.py` v1 必需列）**：
   - `resilimes/schema/catalog.py` 现行 `schema/v1` 定义 41 张列式 Parquet/Arrow 表，且 `validate_table()` / `write_parquet()` 严格拒收缺列、多列与类型不匹配。
   - 本规格附属的 23 份分表以 **`schema/v2` 为目标真值**，同时**零删减吸收 `v1` 的全部关键语义列**（含所有表的 `snapshot_id` 主键前缀与 `source_row_hash`、`schedule_events` 全部 25 列、`inhibit_rules` 支撑 M01 `eligibility.inhibit` 规则键的 4 列、`route_steps.process_definition_id`、`process_time_matrix.logical_recipe_id`、`aux_resources.is_active`、`tool_ports` 的 `port_mode_id / mode_priority / is_enabled`）。
   - `schema/v2` 的新增列、6 张新持久化表（`locations`、`tool_nonprod_events`、`lot_plans`、`transfer_events`、`qtime_audit`、`unscheduled`）及 `arrow.py` 的 `list/struct/map` 类型支持，在 [tables/00_TABLE_INDEX.md](./tables/00_TABLE_INDEX.md) 迁移清单中逐项列出，由后续独立 `feat(schema)` PR 落地；在 `schema/v2` 代码合并前，针对现有 `catalog.py` v1 表的导出路径严格按 v1 精确列集投影，确保 `validate_table()` 100% 通过。
   - 输出侧坚持**底层分表存储、甘特视图合并渲染**：`schedule_events.parquet` 仅存生产事件（`IN_PROCESS / FROZEN / PLANNED`），非生产机台占用（`SETUP / PM / DOWN / BLOCKED`）独立存至 `tool_nonprod_events.parquet`，甘特前端按 `(tool_id, starts_at)` 合并展示。
2. **`schedule` 运行态内存契约（`ScheduleInput` → `ScheduleOutput`，`scheduling.io/v2`）**：
   - 每次排程只切动态状态（设备实时态与 `SBY` 历史、批次物理态与正交返工属性、已打开 Q-time 计时器、辅助资源占用、冻结区继承），通过 `master_ref` 引用共享只读主数据缓存，通过 `planning_baseline_hash` 引用按天刷新的只读 plan 基线缓存（不在每 5 分钟断面中拷贝全路线 300–580 步 `step_dues`）。
   - **契约兼容演进规则**：在 `scheduling.io/v2` 下新增可选（带默认值或可空）字段保持 `v2` 兼容；删减、重命名字段或改变现有枚举与边界语义时必须升级为 `scheduling.io/v3` 并新增契约测试。

---

## 3. 全局时间、版本号、哈希与边界约定

1. **统一 `int64` 毫秒（`*_ms`）**：
   - 运行态与 `schema/v2` 持久化时长统一采用相对 `epoch_utc`（UTC 微秒基准点）的 **`int64` 毫秒（小数点后 3 位秒）**，同单位运算消除单位换算误差与浮点误差。
   - 导入上游 MES / Arrow `timestamp_us`（6 位微秒，UTC）时，在接入层先按微秒排序裁定事件先后，再换算为 `int64` 毫秒；导入 `catalog.py` v1 整秒列 `*_s` 时乘以 `1000` 转为 `*_ms`。
   - **CP-SAT 精确子窗直接使用 `int64` 毫秒建模**：4h–8h 子窗跨度仅 `14_400_000 ~ 28_800_000`，远小于 OR-Tools CP-SAT `int64` 上限，不缩放到秒，彻底杜绝 `END_TO_START` / `END_TO_END` 等未来窗口的取整符号反转与假可行违规解。
   - 导出 Parquet 时间戳按 `epoch_utc + offset_ms * 1000` 转回 `timestamp[us, UTC]`；兼容 `v1` 导出 `processing_duration_s` 时取 `max(1, round((ends_at_ms - starts_at_ms) / 1000))`（`v2` 同步提供精确 `processing_duration_ms`）。
2. **人类可读版本号 + 双内容哈希**：
   - `snapshot_id` 与 `plan_id` 采用 `YYYYMMDDHHMMSS_mmm`（基于单调时钟/仿真时钟；同毫秒追加序号 `_01`、`_02` 保证严格字典序递增），便于工程师检索与目录排序。
   - 哈希拆为两级：`input_hash`（SHA-256 覆盖完整 `ScheduleInput` 规范 JSON，用于离线重放与审计）+ `group_state_hash`（按 `tool_group_id` 计算局部哈希，单机群变动不作废全厂计划）。
3. **分级视界**：
   - 全厂滚动排程视界 `horizon_ms`：默认 **`24h`（`86_400_000 ms`）**，可配 `24h–72h`。
   - 瓶颈 CP-SAT 精确求解子窗 `exact_window_ms`：默认 `4h`（`14_400_000 ms`，可配 `4h–8h`），其余时段由启发式顺接。
   - 计划变动率拦截近窗 `nervousness_window_ms`：默认 `4h`（`14_400_000 ms`），远期视界变动另记为观测指标不拦截替换。
   - 冻结区 `freeze_policy`：默认 `max_loads = 2`（序列化兼容别名 `max_lots`，合批算 1 个 Load）或 `max_ms = 1_800_000`（30 分钟），先到为准。
4. **半开区间与等号边界**：
   - 所有时间块采用半开区间 `[starts_at_ms, ends_at_ms)`，`A.ends_at_ms == B.starts_at_ms` 不重叠。
   - 有效期 `now_ms < valid_until_ms` 有效，`>=` 过期；变动率 `nervousness <= 0.4` 允许替换，`>` 须有净改善；续期 `renew_count < 3` 允许续期；合批 `batch_min_lots <= len(lot_ids) <= max_batch_lots` 且 `sum(wafer_count) <= max_batch_wafers` 合法；Q-time `target_anchor_ms <= deadline_at_ms` 满足。
5. **缺失值与零值分离**：`null`（`None`）表示未知或无此约束，绝不编码为 `0`。缺失主数据导致的可行性判定返回 `unknown`，生产排程按 `denied` 处理并单独计数。

---

## 4. 需求追溯总表（阶段 1 `REQ-*` → 阶段 2 分册）

| 要件分组 | 要件编号 | 负责分册 |
|---|---|---|
| 初始断面裁定 | `REQ-F-01~07` | 第 1 册 [01_CUT_AND_INPUT.md](./01_CUT_AND_INPUT.md) |
| 双视角输出与审计 | `REQ-F-08~12` | 第 2 册 [02_OUTPUT_AND_DUAL_VIEW.md](./02_OUTPUT_AND_DUAL_VIEW.md) |
| 多解法与硬约束底线 | `REQ-F-13~15` | 第 5 册 [05_SOLVER_AND_EVAL_IF.md](./05_SOLVER_AND_EVAL_IF.md) |
| 重排触发与计划视图 | `REQ-F-16~18` | 第 4 册 [04_LIFECYCLE_AND_CONTROL.md](./04_LIFECYCLE_AND_CONTROL.md) |
| 10 类物理约束与公共规则 | `REQ-C-01~10` | 第 3 册 [03_CONSTRAINTS_AND_FEASIBILITY.md](./03_CONSTRAINTS_AND_FEASIBILITY.md) |
| 异常与降级 | `REQ-E-01~05` | 第 1 册 §4、第 4 册 §2、第 5 册 §4 |
| 非功能要件 | `REQ-NF-01~07` | 总纲 §2–3、第 1 册 §2 与 §5、第 5 册 §4 与 §6 |
| 全链 / 对拍 / 复算 / 同台 | `REQ-F-19~26` | 补遗 SPEC-IN / STA / VAL / SOL |
| 候选清单归属 | `REQ-F-27` | 第 1 册 §3.2、补遗 SPEC-IN-05 / SPEC-JDG-08 |
| 三值 / 一致性 / 边界 / 客制 / 硬软 | `REQ-C-11~15` | 第 3 册、补遗 SPEC-JDG |
| 表加载 / 不变量 / 语义可发现 | `REQ-E-06~08` | 补遗 SPEC-IN-02、STA-05、VAL-05 |

现行实现对照（2026-12-19，不改变本式样的目标契约）：

- `dataplat.cut.CutBuilder` 只出 `ScheduleInput`。水合在 `state.hydrate`。
- 现行 `ScheduleInput` 是 Wave-1 子集：`meta`、`tools`、`lots`（含 `candidate_tool_ids`）、`setup_edges`、`diagnostics`。第 1 册 §3 的 `master_ref` / `fab_cut` / `targets` / `carry_over` 是目标字段。
- 现行 `ScheduleOutput` 已含双视图八块。规则 `schedule()` 目前只水合和装表，全部 lot 记入 `unscheduled`，计划保持 `DRAFT`。
- `validate` 目前核对 `input_hash`、`snapshot_id`、双视图双射、区间与未排互斥。硬约束全量复算按第 3 册与补遗 SPEC-VAL 落地。
- 默认约束表目前启用 M02 / M03 / M09 / M12。M01 资格行尚未进默认表。
