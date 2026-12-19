# 02 · 排程核心系统式样设计书（入口索引）

> **状态（2026-12-19）**：模块边界以 [`docs/ARCHITECTURE.md`](../../ARCHITECTURE.md) 为准。文档编号 `SCHED-SS-v2.4`。契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集。约束语义以 12 机制 + 约束表为准。本文件是入口索引，不表示规则 `schedule()` 已写出完整机台时间轴。G2 尚未按改订稿重新评审。

阶段 2 系统式样已按功能拆分为 5 份独立分册，统一归档在 [02_system_spec/](./02_system_spec/00_INDEX.md)：

- **总纲与全局约定**：[02_system_spec/00_INDEX.md](./02_system_spec/00_INDEX.md)
- **第 1 册 · 初始断面裁定与输入式样**：[02_system_spec/01_CUT_AND_INPUT.md](./02_system_spec/01_CUT_AND_INPUT.md)
- **第 2 册 · 输出契约与双视角式样**：[02_system_spec/02_OUTPUT_AND_DUAL_VIEW.md](./02_system_spec/02_OUTPUT_AND_DUAL_VIEW.md)
- **第 3 册 · 约束与三值可行性式样**：[02_system_spec/03_CONSTRAINTS_AND_FEASIBILITY.md](./02_system_spec/03_CONSTRAINTS_AND_FEASIBILITY.md)
- **第 4 册 · 计划生命周期、重排控制与计划视图式样**：[02_system_spec/04_LIFECYCLE_AND_CONTROL.md](./02_system_spec/04_LIFECYCLE_AND_CONTROL.md)
- **第 5 册 · 多解法接口、降级与审计式样**：[02_system_spec/05_SOLVER_AND_EVAL_IF.md](./02_system_spec/05_SOLVER_AND_EVAL_IF.md)
- **附属分表（23 份，覆盖 41 个数据集）**：[02_system_spec/tables/00_TABLE_INDEX.md](./02_system_spec/tables/00_TABLE_INDEX.md)
