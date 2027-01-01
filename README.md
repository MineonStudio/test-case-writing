# test-case-writing

跨项目通用的软件测试用例设计技能。根据真实需求材料识别测试范围，生成可执行、可追踪、可维护的测试用例，并同时交付待澄清项、研发自查项与剩余风险。

不预设默认平台，不把未来规划当作已实现功能，不虚构业务规则、验收标准或技术参数。

## 架构

保留五角色：

1. **被测对象层**：拆解独立功能单元与端到端链路。
2. **场景与输入引擎**：施加场景压力、构造输入、选择设计方法。
3. **插件式专项检查点库**：按适用性与风险挂载专项。
4. **预期与验证器**：约束期待结果可观察、可对账。
5. **治理与门禁层**：覆盖审查、追踪、版本与交付门禁。

保留五阶段：S0 上下文定界与模式识别 → S1 拆解 → S2 风险与检查点选择 → S3 实例化与颗粒度控制 → S4 覆盖审查与交付。

## 覆盖知识库

`references/coverage-framework.json` 为结构化候选库，当前精确统计为：

- **34** 个一级分类
- **184** 个二级主题
- **659** 个三级检查点

检查点带稳定 ID，并通过分类默认值、主题继承和检查点覆盖减少重复。候选库用于按需选择，不是项目覆盖率分母。

相对上一版 25 / 142 / 426，原有检查点名称全部保留；新增分类用于恢复金额计算、业务风控、埋点等能力，并补齐异步任务、隐私生命周期、发布回滚、AI 产品等专项。

## 交付

主表固定 11 列：`用例编号`、`所属模块`、`用例标题`、`优先级`、`前置条件`、`测试步骤`、`执行方式`、`期待结果`、`测试结果`、`归属专项`、`执行备注`。

默认 4 个工作表：`测试用例`、`统计`、`待澄清清单`、`研发单测与代码自查项`。需求覆盖矩阵、变更关系、多平台执行矩阵和环境依赖优先写入 `统计`。

推荐双轨交付：JSON 作为唯一真源，先用 `validate_cases.py` 校验，再用 `export_xlsx.py` 导出 4-Sheet Excel 作为对外交付件。用户只要纯 JSON、纯 Excel 或轻量 Markdown 时，按当次指定格式交付。

## 校验与导出脚本

```bash
python3 scripts/validate_framework.py
python3 scripts/validate_cases.py evals/samples/scenario-a-web-mall-incremental.json
python3 scripts/export_xlsx.py evals/samples/scenario-b-async-jobs-smoke.json --output /tmp/scenario-b.xlsx
python3 -m unittest discover -s scripts/tests -v
```

脚本离线运行。XLSX 读写需要环境中已安装 `openpyxl`；未安装时脚本会明确提示，不会自动安装依赖。无 Python 时，仍可按 `references/delivery-standard.md` 做人工或 AI 自检。

## 目录结构

```
.
├── SKILL.md
├── skill.yaml
├── README.md
├── agents/openai.yaml
├── references/
│   ├── architecture-guide.md
│   ├── coverage-framework.json
│   ├── coverage-rules.md
│   ├── risk-and-priority.md
│   ├── regression-management.md
│   ├── delivery-standard.md
│   ├── design-methods.md
│   ├── task-modes.md
│   ├── conflict-resolution.md
│   └── specializations/
├── scripts/
└── evals/
```

详细规则以 `SKILL.md` 与 `references/` 为准。
