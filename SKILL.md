---
name: "test-case-writing"
description: "Design, review, and incrementally maintain structured test cases, then deliver AI-executable JSON. Use when writing, reviewing, or updating test cases from requirements or existing cases. Do not use for ordinary coding, operating devices, recording execution results, or managing defects. 用于设计、评审和增量维护结构化测试用例并交付面向 AI 执行的 JSON；普通编码、操作设备、记录执行结果或管理缺陷时不要使用。"
---

# 测试用例编写

本技能只做四件事：测试用例设计、测试用例评审、测试用例增量维护、输出面向 AI 自动化执行的结构化 JSON。

职责止于测试设计及其结构化交付。设备操作、执行、记录、汇总和缺陷管理交给独立执行 Agent 或宿主 AI。

## 按任务读取

| 任务 | 读取 |
| --- | --- |
| 简单设计或补字段 | `references/case-format.md`；需要时再读对应专项。设计仍先写 `test-points.json` 再 1:1 展开用例 |
| 正式设计 / 补漏 | `references/case-format.md`、`references/task-modes.md`、`references/coverage-rules.md`；复杂规则再读 `references/design-methods.md`、`references/risk-and-priority.md`、`references/architecture-guide.md` |
| 评审 | `references/case-format.md`、`references/task-modes.md` |
| 增量维护 | `references/incremental-design.md`、`references/case-format.md` |
| 规则冲突 | `references/conflict-resolution.md` |
| 专项 | `references/specializations/` |
| 检查点抽取 | `python3 scripts/query_framework.py --role R3 --category 金额与数值计算` |
| 格式样例 | `examples/` |

知识库当前为 **34 个一级分类、184 个二级主题、659 个三级检查点、877 个唯一节点**。

## 三条路径

1. **设计用例**：无论需求大小，先写出原子测试点清单 `test-points.json`，再按测试点 1:1 实例化 `test-cases.json`，并运行 `python3 scripts/validate_cases.py test-cases.json --points test-points.json`。用户要求仅会话展示时不写文件。
2. **评审用例**：默认只读，不改原文件，不新建 `test-cases.json` 或 `test-points.json`。仅当用户明确要求修改时才写。
3. **增量维护**：只读保护原输入，不擅自覆盖同名文件。按需先产出增量 `test-points.json`，再展开为新的用例文件或用户指定路径。

不要写入本 Skill 安装目录。

## 任务模式

全量设计、增量设计、冒烟测试、回归测试、专项测试、缺陷回归、用例评审、覆盖补充。

## 设计流程

正式设计走 S0–S4：定界 → 拆解 → 适用性/风险/深度/可执行性并产出原子 `test-points.json` → 按测试点 1:1 实例化 `test-cases.json` → 覆盖审查与 `--points` 闭环校验。大需求与小需求使用同一两阶段流水线；可按模块分批实例化再合并。评审保持只读。增量维护按需先列增量测试点再展开。评审和增量维护不重跑无关全套设计。

## 红线

- 不虚构阈值、超时、重试、错误码、接口字段、SLA、文案或平台。
- 每步预期必须可观察，禁止“运行正常”“符合预期”一类模糊判定。
- 不因真机平台默认改成人工执行；自动化条件只在确有必要时写入 `execution_requirements`。
- 不默认生成 Playwright/Appium/XPath/CSS 脚本。
- 不保存真实凭据，不操作真实生产环境，不自动安装依赖。
- 失效历史用例不得留在当前可执行 `cases` 中。
- 不覆盖用户原文件，不删除未知业务信息，不复用已有编号。
