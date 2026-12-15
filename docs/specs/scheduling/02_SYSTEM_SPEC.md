# 02 · 排程核心系统式样设计书（入口索引）

> **状态（2026-12-15）**：本规格已随 PR #215 合并进 `main`，契约版本为单一 `scheduling.io/v2`；23 份分表覆盖 `resilimes/schema/catalog.py` 的 41 个数据集（typed schema，#209），约束编号 C01–C33 与 `docs/design/CONSTRAINT_SEMANTICS.md`（33 类约束语义，#208）一致。本文件是契约层规格，不表示引擎已逐类实现 33 类约束，也不表示 typed schema 已配线到生产消费者；实现状态以 Issue #211 为准。

阶段 2 系统式样已按功能拆分为 5 份独立分册，统一归档在 [02_system_spec/](./02_system_spec/00_INDEX.md)：

- **总纲与全局约定**：[02_system_spec/00_INDEX.md](./02_system_spec/00_INDEX.md)
- **第 1 册 · 初始断面裁定与输入式样**：[02_system_spec/01_CUT_AND_INPUT.md](./02_system_spec/01_CUT_AND_INPUT.md)
- **第 2 册 · 输出契约与双视角式样**：[02_system_spec/02_OUTPUT_AND_DUAL_VIEW.md](./02_system_spec/02_OUTPUT_AND_DUAL_VIEW.md)
- **第 3 册 · 约束与三值可行性式样**：[02_system_spec/03_CONSTRAINTS_AND_FEASIBILITY.md](./02_system_spec/03_CONSTRAINTS_AND_FEASIBILITY.md)
- **第 4 册 · 计划生命周期、重排控制与 P2/P3 交互式样**：[02_system_spec/04_LIFECYCLE_AND_CONTROL.md](./02_system_spec/04_LIFECYCLE_AND_CONTROL.md)
- **第 5 册 · 多解法接口、降级与审计式样**：[02_system_spec/05_SOLVER_AND_EVAL_IF.md](./02_system_spec/05_SOLVER_AND_EVAL_IF.md)
- **附属分表（23 份，覆盖 41 个数据集）**：[02_system_spec/tables/00_TABLE_INDEX.md](./02_system_spec/tables/00_TABLE_INDEX.md)
