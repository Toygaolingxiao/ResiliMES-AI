# 开发架构

现行模块边界、依赖和落地状态以 [`ARCHITECTURE.md`](ARCHITECTURE.md) 为准。

开发顺序：

1. 真断面进入 `dataplat`
2. `judge` 只查表判定
3. `schedule()` 写出规则 `ScheduleOutput`
4. `validate` 独立复算
5. `simhost` 对拍现行 KPI
6. 对拍通过后，console 改读计划，撤掉对照臂里的第二套排程器

`plan` / `priority` 拆分、页面改线、旧包删除，都放在对拍之后。
