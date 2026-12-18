# 分表 15 · 批次流向与搬送计划表（`lot_plans.parquet` & `transfer_events.parquet`）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束语义以 `docs/design/CONSTRAINT_MECHANISMS.md`（12 机制 + 约束表）为准，旧 33 类编号只作 legacy 追溯。本文件是契约层规格，不表示引擎已逐行实现约束表，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

- **表名**：`lot_plans`（`schema/v2` 新增输出表，批次视角 `where-next` 完整轨迹，含 `TRANSFER` 搬送段与 `SKIPPED` 跳步段；搬送段可单独投影导出为 `transfer_events.parquet`）
- **类别**：排程输出表（与分表 14 `schedule_events` 构成严格双向一致的双视角输出）
- **主键（PK）**：`(snapshot_id, plan_id, lot_id, timeline_seq)`
- **排序键（Sort By）**：`lot_id, starts_at, timeline_seq`

---

## 1. 项目定义（Column Specification）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 单位 / 值域 | 业务定义与用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|
| `snapshot_id` | 断面版本号 | `id` | `str` | PK | 否 | `YYYYMMDDHHMMSS_mmm` | 关联输入断面 | `"20261214004000_000"` |
| `plan_id` | 计划版本号 | `id` | `str` | PK | 否 | `YYYYMMDDHHMMSS_mmm` | 关联排程版本 | `"20261214004001_000"` |
| `lot_id` | 批次编号 | `id` | `str` | PK, FK → `lot_state_cut` | 否 | 非空字符串 | 批次唯一 ID | `"LOT-1001"` |
| `timeline_seq` | 批次轨迹序号 | `int32` | `int` | PK | 否 | `>= 0`，同批次严格递增 | 保证同一时刻（如零时长 `SKIPPED`）事件顺序唯一 | `1` |
| `event_kind` | 批次事件类型 | `id` | `str` | — | 否 | `"IN_PROCESS" \| "FROZEN" \| "PLANNED" \| "TRANSFER" \| "SKIPPED"` | 明确区分加工、搬送与抽检跳步，供批次甘特完整展示 | `"TRANSFER"` |
| `step_id` | 关联工序 ID | `id` | `str` | FK → `route_steps` | 否 | 非空字符串 | 加工/跳步为当前工序；`TRANSFER` 为目标工序 ID | `"L1-LITHO-010"` |
| `sequence` | 工序顺序号 | `int32` | `int` | — | 否 | `>= 0` | 对应 `route_steps.sequence` | `12` |
| `pass_count` | 工序重入次序号 | `int32` | `int` | — | 否 | `>= 1` | 与 `(lot_id, step_id)` 共同构成双视图唯一实例键，支持返工重入 | `1` |
| `load_id` | 关联机台 Load ID | `id` | `str \| None` | FK → `schedule_events` | 是 | 生产段必填；`TRANSFER / SKIPPED` 可空 | 与 `schedule_events` 双向核对的外键 | `"LD-0042"` |
| `from_location_id` | 搬送起点位置 | `id` | `str \| None` | FK → `transfer_routes` | 是 | `TRANSFER` 段必填 | 上一步机台位置或当前 Stocker 位置 | `"LOC-F1-B02"` |
| `to_location_id` | 搬送终点位置 | `id` | `str \| None` | FK → `transfer_routes` | 是 | `TRANSFER` 段必填 | 下一站目标机台位置，与 `from_location_id` 构成路径容量检查键 | `"LOC-F1-B03"` |
| `target_tool_group_id` | 目标机群 | `id` | `str \| None` | — | 是 | 生产段与目标明确的 `TRANSFER` 段必填 | 下一站机群 | `"Litho_BE_1"` |
| `target_tool_id` | 目标机台 | `id` | `str \| None` | FK → `tools` | 是 | 生产段必填；`FROZEN` 对应的 `TRANSFER` 段必填 | `where-next` 核心字段：告诉 AMHS/P3 送往哪台具体机台 | `"LITHO-02"` |
| `target_unit_id` | 目标腔体 / Tube | `id` | `str \| None` | — | 是 | 多腔独立排程机台生产段必填 | 与 `ToolScheduleEvent.unit_id` 一致 | `"CH-A"` |
| `commitment` | 承诺级别（分区锁定） | `id` | `str` | — | 否 | `"EXECUTING"`（`IN_PROCESS`）\| `"LOCKED"`（`FROZEN`）\| `"ADVISORY"`（`PLANNED` / 预测搬送） | 区分硬锁定与参考预测 | `"LOCKED"` |
| `transport_priority` | 搬送优先级 | `id` | `str \| None` | — | 是 | `"QTIME_DIRECT" \| "HOT_DIRECT" \| "NORMAL" \| "BUFFER_HOLD"` | 指示批次出站直达目标机台端口还是先送暂存区 | `"QTIME_DIRECT"` |
| `starts_at` | 开始时间 | `timestamp[us, UTC]` | `int` (`starts_at_ms`) | — | 否 | 半开区间左端点 | 加工开工时刻或搬送出发时刻 | `2026-12-14T00:42:00Z` |
| `ends_at` | 结束时间 | `timestamp[us, UTC]` | `int` (`ends_at_ms`) | — | 否 | 加工/搬送严格 `> starts_at`；`SKIPPED` 可 `== starts_at` | 加工完工时刻或预计到达时刻 | `2026-12-14T00:45:00Z` |
| `retargeted_from_tool_id` | 原目标机台（改派记录） | `id` | `str \| None` | — | 是 | 未改派为 `null` | 相对上一版计划为同一 `(lot_id, step_id, pass_count)` 更换了目标机台时填写原机台 ID | `null` |
| `is_physical_second_transport` | 是否物理二次搬送 | `bool` | `bool` | — | 否 | `true / false` | 只要上一版已 `LOCKED`（锁定/叫料到旧机台）且本轮同工序实例改派到另一台机台，**无论是否合法解冻均记为 `true`**（反映真实 OHT 返工搬运量） | `false` |
| `second_transport_cause` | 二次搬送原因码 | `id` | `str \| None` | — | 是 | `is_physical_second_transport == true` 时必填 | `"tool_down" \| "pm" \| "qtime_emergency" \| "hot_lot" \| "hold" \| "eligibility" \| "manual_override" \| "other" \| "replan"` | `null` |
| `is_unjustified_retarget` | 是否违规改派冻结项 | `bool` | `bool` | — | 否 | `true / false` | 上一版 `LOCKED`、本轮改派机台且**不在** `carry_over.unfrozen_events` 合法解冻名单中时为 `true`（通过 `validate_output` 的合法计划必为 `false`） | `false` |

---

## 2. 表级校验规则

1. **批次时间单调**：同一 `lot_id` 按 `timeline_seq` 升序，必须满足 `prev.ends_at_ms <= curr.starts_at_ms`（同一批次不可分身同时在两地）。
2. **生产段双射一致**：所有 `event_kind ∈ {"IN_PROCESS", "FROZEN", "PLANNED"}` 行按 `(lot_id, step_id, pass_count)` 与分表 14 `schedule_events` 同类行逐项一一对应（`load_id, tool_id, unit_id, event_kind, starts_at_ms, ends_at_ms` 全等）。
3. **路径搬送约束（`REQ-C-10`）**：每条 `TRANSFER` 段的 `(from_location_id, to_location_id)` 不得命中 `transfer_routes.is_prohibited == true`，且任意时刻同路径并发 `TRANSFER` 半开区间数 `<= capacity_limit`。
4. **合法性约束**：任何生效计划中 `is_unjustified_retarget` 必须全部为 `false`。
