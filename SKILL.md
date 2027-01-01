---
name: "test-case-writing"
description: "Design, review, and incrementally maintain structured test cases, then deliver AI-executable JSON. Use when writing, reviewing, or updating test cases from requirements or existing cases. Do not use for ordinary coding, operating devices, recording execution results, or managing defects. 用于设计、评审和增量维护结构化测试用例并交付面向 AI 执行的 JSON；普通编码、操作设备、记录执行结果或管理缺陷时不要使用。"
---

# 测试用例编写

本技能只做四件事：测试用例设计、测试用例评审、测试用例增量维护、输出面向 AI 自动化执行的结构化 JSON。

职责止于测试设计及其结构化交付。设备操作、执行、记录、汇总和缺陷管理交给独立执行 Agent 或宿主 AI。

推荐把结果保存为用户项目中的 `test-cases.json`，不要写入本 Skill 安装目录。

## 按任务读取

| 任务 | 读取 |
| --- | --- |
| 正式设计 / 评审 / 增量 / 补漏 | `references/architecture-guide.md`、`references/case-format.md`、`references/design-methods.md`、`references/risk-and-priority.md`、`references/task-modes.md` |
| 增量维护 | `references/incremental-design.md` |
| 覆盖与适用性 | `references/coverage-rules.md` |
| 规则冲突 | `references/conflict-resolution.md` |
| 专项 | `references/coverage-rules.md` 与 `references/specializations/` |
| 检查点抽取 | `python3 scripts/query_framework.py --role R3 --category 金额与数值计算` |
| 格式样例 | `examples/` |

知识库当前为 **34 个一级分类、184 个二级主题、659 个三级检查点、877 个唯一节点**。

## 默认工作方式

1. 按任务模式完成设计、评审或增量维护。
2. 正式交付写入 `test-cases.json`，字段遵守 `references/case-format.md`。
3. 运行 `python3 scripts/validate_cases.py test-cases.json`。
4. 会话只给简明汇报：范围、用例数、待澄清、剩余风险。不默认输出整份 JSON 或宽表。

## 任务模式

全量设计、增量设计、冒烟测试、回归测试、专项测试、缺陷回归、用例评审、覆盖补充。

## 设计流程

正式设计走 S0–S4：定界 → 拆解 → 适用性/风险/深度/可执行性 → 实例化 → 覆盖审查。评审和增量维护不重跑无关全套设计。

## 红线

- 不虚构阈值、超时、重试、错误码、接口字段、SLA、文案或平台。
- 每步预期必须可观察，禁止“运行正常”“符合预期”一类模糊判定。
- 不因真机平台默认改成人工执行；自动化条件只在确有必要时写入 `execution_requirements`。
- 不默认生成 Playwright/Appium/XPath/CSS 脚本。
- 不保存真实凭据，不操作真实生产环境，不自动安装依赖。
- 评审默认只读，未经授权不改原文件。
- 不覆盖用户原文件，不删除未知业务信息，不复用已有编号。
