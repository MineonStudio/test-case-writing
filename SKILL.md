---
name: "test-case-writing"
description: "Design and maintain AI-executable test-case assets, then hand them off for automation and read independent run reports. Use when writing, updating, reviewing, querying, selecting regression scope, validating run reports, or exporting Excel/CSV. Do not use for ordinary coding, operating production systems, or running a manual test-management workflow. 用于设计并维护面向 AI 自动化执行的测试用例资产，交接执行并只读分析独立结果；普通编码、操作生产系统或人工测试管理时不要使用。"
---

# 测试用例编写

本技能聚焦三件事：高质量测试设计、长期设计资产维护、给 AI 自动化执行提供标准输入并只读分析独立执行报告。

资产保存在用户项目目录。设计资产与执行结果分离：`test-cases.json` 不写死单次执行状态；每轮/每平台/每设备输出独立 `runs/*.json`。

## 按任务读取

| 任务 | 读取 |
| --- | --- |
| 正式设计 / 增量 / 评审 / 补漏 | `references/architecture-guide.md`、`references/delivery-standard.md`、`references/asset-management.md`、`references/design-methods.md`、`references/risk-and-priority.md`、`references/task-modes.md` |
| 自动化准备分级 | `references/automation-readiness.md` |
| 执行交接 | `references/execution-handoff.md` |
| 覆盖率与追踪 | `references/coverage-rules.md` |
| 回归选择 | `references/regression-management.md` |
| 报告只读汇总 | `references/reporting.md` |
| 示例 | `references/examples/` |
| 专项 | `references/coverage-rules.md` 与 `references/specializations/` |
| 检查点抽取 | `python3 scripts/query_framework.py --role R3 --category 金额与数值计算` |

知识库当前为 **34 个一级分类、184 个二级主题、659 个三级检查点**。

## 默认工作方式

1. 生成或更新 4.0.0 设计资产，会话先给概览。
2. `scripts/validate_cases.py` 做正式校验。3.x 资产先 `scripts/migrate_asset.py`。
3. `scripts/query_cases.py` 只读查询，支持 overview/list/card/json。
4. 把设计资产交给 AI 执行器；执行器写出独立 run 报告。
5. `scripts/validate_run.py` 与 `scripts/summarize_run.py` 只读校验和汇总。
6. `scripts/select_regression.py` 按变更、失败报告和缺陷选择回归范围。
7. 仅在需要 Excel/CSV 时单向导出。

## 任务模式

全量设计、增量设计、冒烟测试、回归测试、专项测试、缺陷回归、用例评审、覆盖补充。

## 设计流程

正式设计仍走 S0–S4：定界 → 拆解 → 适用性/风险/深度/可执行性 → 实例化 → 覆盖审查。查询、回归选择和报告汇总不重跑全套设计。

## 红线

- Excel 主表仍固定 11 列，仅作导出视图。
- JSON 步骤使用成对 `steps`，预期必须可观察。
- 不默认生成 Playwright/Appium/XPath 脚本。
- 真机用例按真实能力标注 readiness，不因平台默认人工执行。
- 查询、回归选择、报告汇总只读。
- 不自动安装依赖，不提交外部缺陷系统，不操作真实生产环境，不保存真实凭据。
