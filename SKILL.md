---
name: "test-case-writing"
description: "Design, query, execute-record, and report software test cases as JSON assets in an AI conversation. Use when writing, updating, reviewing, querying, recording results, resuming a test run, or exporting Excel/CSV. Do not use for ordinary coding, or for operating real production systems. 在 AI 会话中设计、查询、记录和汇总测试用例时使用；普通编码或操作真实生产系统时不要使用。"
---

# 测试用例编写

本技能把测试用例当作 **JSON 测试资产** 来设计、查询、执行记录和汇总。日常协作发生在 AI 会话中；Excel/CSV 只在对外交付、离线归档或第三方导入时按需导出。

资产保存在用户项目目录，不写入本 Skill 目录。不预设默认平台，不虚构规则，不把设计阶段的计划执行当成已经执行或已经授权。

## 按任务读取

| 任务 | 读取 |
| --- | --- |
| 正式设计 / 增量 / 评审 / 补漏 | `references/architecture-guide.md`、`references/delivery-standard.md`、`references/asset-management.md`、`references/design-methods.md`、`references/risk-and-priority.md`、`references/task-modes.md` |
| 覆盖率与追踪 | `references/coverage-rules.md`、`references/delivery-standard.md` |
| 冲突与回归 | `references/conflict-resolution.md`、`references/regression-management.md` |
| 会话查询、分批、反馈、续测 | `references/conversation-execution.md`、`references/execution-results.md` |
| 进度、缺陷、报告 | `references/reporting.md` |
| 完整操作示范 | `references/end-to-end-example.md` |
| 专项是否适用 | `references/coverage-rules.md` 与对应 `references/specializations/` |
| 多租户 / 判定表 / 权限矩阵 / 优惠组合 / 状态迁移 | `references/design-methods.md`，辅助结构写入 JSON 独立对象，不增加 Excel 主表列 |
| 检查点抽取 | `python3 scripts/query_framework.py --role R3 --category 金额与数值计算` |
| 轻量查询或记录结果 | 不必重跑完整 S0–S4 |

知识库当前为 **34 个一级分类、184 个二级主题、659 个三级检查点**。

## 默认工作方式

1. 根据需求生成或更新 JSON 资产，并在会话中给出概览，不默认甩出 11 列宽表。
2. 用 `scripts/query_cases.py` 按条件查询，按批下发待执行用例。查询不会把用例标成已执行。
3. 自然语言由 AI 理解；`scripts/record_results.py` 只接收结构化参数做确定性写入。
4. 用 `scripts/test_progress.py` 重算进度、缺陷和报告。统计字段不是权威事实。
5. 仅当用户要 Excel/对外交付/离线归档时，再 `validate_cases.py` 后用 `export_xlsx.py` 或 `json_to_xlsx.py` 导出。CSV 用 `import_execution_results.py --mode export-csv`。

## 任务模式

全量设计、增量设计、冒烟测试、回归测试、专项测试、缺陷回归、用例评审、覆盖补充。用户指定的范围、数量和格式优先。评审只审不改；覆盖补充不改旧例。

各模式最小交付不同：冒烟/缺陷回归可以只交相关用例与剩余风险；正式全量设计才需要完整矩阵与清单。详见 `references/task-modes.md`。

## 设计流程

正式设计仍走 S0–S4：定界 → 拆解 → 适用性/风险/深度/可执行性 → 实例化 → 覆盖审查。查询、记录、续测、出报告不重跑全套设计。

## 红线

- 完整表和默认 Excel 主表固定 11 列：`用例编号`、`所属模块`、`用例标题`、`优先级`、`前置条件`、`测试步骤`、`执行方式`、`期待结果`、`测试结果`、`归属专项`、`执行备注`。
- JSON 内步骤优先用成对 `steps: [{index, action, expected}]`。
- 新一轮执行不继承上一轮通过结果。历史快照保留。
- 查询与统计只读。写入必须校验 `asset_revision`、原子落盘、保留未知字段。
- 不自动安装依赖，不提交外部缺陷系统，不操作真实生产环境。
- 不硬编码真实项目、账号或凭据。

## 最终审查

覆盖用需求矩阵证明；统计从资产重算；多平台失败/阻塞不能被单端通过掩盖；剩余风险必须写明。
