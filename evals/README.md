# 回归评估集

`scenarios.json` 含 20 个固定模拟需求。每条包含 11 项评估要素：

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
