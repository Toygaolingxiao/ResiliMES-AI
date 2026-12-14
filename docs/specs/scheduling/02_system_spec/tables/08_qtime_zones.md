# 分表 08 · Q-time 规则定义表（`qtime_zones.parquet`）

- **表名**：`qtime_zones`
- **类别**：静态主数据（独立 Parquet 文件 + 内存只读缓存；排程器查询尚未打开的未来 Q-time 约束，已打开的计时器单独存放在分表 13 `active_qtimes`）
- **刷新频率**：按天或工艺规范变更时刷新
- **主键（PK）**：`(mdm_version, rule_id)`
- **排序键（Sort By）**：`product_id, route_id, origin_sequence, target_sequence`
- **架构亮点**：原生支持 **4 种计时锚点**（`END_TO_START / END_TO_END / START_TO_START / START_TO_END`）以及 **链式 + 嵌套并存**（如 `ope1→2`、`ope2→3` 各自有 Q-time，同时 `ope1→3` 也有父级 Q-time）。

---

## 1. 项目定义（Column Specification）

| 物理列名 | 中文名 | Parquet/Arrow 类型 | 运行态类型 | PK/FK | 可空 | 单位 / 值域 | 业务定义与排程用途 | 示例值 |
|---|---|---|---|---|---|---|---|---|
| `rule_id` | Q-time 规则 ID | `id` | `str` | PK | 否 | 全厂唯一字符串 | 规则标识，运行态开窗时拼入 `instance_id` | `"QT-A28-CLEAN-DEP"` |
| `product_id` | 产品编号 | `id` | `str` | FK → `route_steps` | 否 | 非空字符串 | 适用产品 | `"PROD-A28"` |
| `route_id` | 工艺路线编号 | `id` | `str` | FK → `route_steps` | 否 | 非空字符串 | 适用路线 | `"ROUTE-A28-MAIN"` |
| `origin_step_id` | 起点工序 ID | `id` | `str` | FK → `route_steps` | 否 | 非空字符串 | 触发计时的起始工序（如清洗 Clean） | `"L1-CLEAN-050"` |
| `origin_sequence` | 起点顺序号 | `int32` | `int` | — | 否 | `>= 0` | 起点步在路线中的 `sequence` | `50` |
| `target_step_id` | 目标工序 ID | `id` | `str` | FK → `route_steps` | 否 | 非空字符串 | 必须在限时内到达/完成的终点工序（如沉积 Dep） | `"L2-DEP-070"` |
| `target_sequence` | 目标顺序号 | `int32` | `int` | — | 否 | 严格 `> origin_sequence` | 目标步在路线中的 `sequence` | `70` |
| `limit_ms` | 最大允许间隔 | `int64` | `int` | — | 否 | `> 0`（毫秒） | Q-time 上限（如 4 小时 = `14_400_000`） | `14400000` |
| `anchor_mode` | 计时起止锚点 | `id` | `str` | — | 否 | `"END_TO_START" \| "END_TO_END" \| "START_TO_START" \| "START_TO_END"` | 决定计时公式：<br>• `END_TO_START`：`target.starts_at - origin.ends_at <= limit`（SMT2020 默认）<br>• `END_TO_END`：`target.ends_at - origin.ends_at <= limit`<br>• `START_TO_START`：`target.starts_at - origin.starts_at <= limit`<br>• `START_TO_END`：`target.ends_at - origin.starts_at <= limit` | `"END_TO_START"` |
| `kind` | 窗口拓扑类型 | `id` | `str` | — | 否 | `"single" \| "nested" \| "chained" \| "overlapping"` | 供约束图传播与 P5 解释使用 | `"chained"` |
| `parent_rule_id` | 嵌套父窗规则 ID | `id` | `str \| None` | FK → `qtime_zones.rule_id` | 是 | 可空 | 嵌套场景下指向外层父窗（如 `ope1→2` 指向 `ope1→3`） | `"QT-A28-1TO3"` |
| `chain_id` | 所属 Q-time 链 ID | `id` | `str \| None` | — | 是 | 可空 | 首尾相接的多段共享同一 `chain_id`，用于入口在制上限 `release_caps` 管控 | `"CHAIN-A28-L1"` |
| `chain_index` | 链内段序号 | `int32` | `int` | — | 否 | `>= 0`（单窗为 `0`） | 链内从 0 递增的顺序号 | `0` |
| `hard` | 是否硬约束 | `bool` | `bool` | — | 否 | `true / false` | `true` 进精确求解硬约束与 DRL 动作掩码；`false` 仅计软罚 | `true` |
| `mdm_version` | 主数据版本号 | `id` | `str` | PK | 否 | 非空字符串 | 主数据版本溯源 | `"mdm-20261214-01"` |

---

## 2. 表级校验规则

1. **拓扑合法**：必须满足 `origin_sequence < target_sequence` 且 `limit_ms > 0`；若 `parent_rule_id` 非空，父窗跨度必须包含子窗跨度（`parent.origin_sequence <= child.origin_sequence` 且 `child.target_sequence <= parent.target_sequence`）。
2. **多窗并行计时**：同一 `origin_step_id` 可同时触发多条规则（如 `1→2` 与 `1→3`），排程与仿真必须为每条规则生成独立 `instance_id` 计时器，取最小松弛作为绑定约束。
3. **等号通过**：`actual_lag_ms <= limit_ms` 判定为满足，`>` 为违规。
