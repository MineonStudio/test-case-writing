# 回归评估集

`scenarios.json` 含 22 个固定模拟需求，并增加自动化执行评估维度。核心验收定义见 `evals/acceptance-requirements.json`。每条包含 11 项评估要素：

1. `id`
2. `name`
3. `requirement`
4. `task_mode`
5. `constraints`
6. `expected_behaviors`
7. `forbidden_behaviors`
8. `coverage_focus`
9. `delivery_checks`
10. `pass_criteria`
11. `fail_criteria`

`samples/` 中的场景 A/B/C 是可被 `scripts/validate_cases.py` 直接校验的交付样例。评估集用于回归技能行为，不替代真实项目材料。

必须区分：

- 静态检查 / 单测 / 固定样例检查
- 模型真实生成评估
- 语义评审

预写样例通过，不等于模型已经真实生成过这些用例。`evals/workflows/conversation-scenarios.json` 中 D–M 目前只验证脚本确定性流转；AI 自然语言理解未做现场模型实测。
