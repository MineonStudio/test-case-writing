# 只读查询与展示

本技能不再维护人工分批状态机。查询使用：

```bash
python3 scripts/query_cases.py test-cases.json --mode overview
python3 scripts/query_cases.py test-cases.json --mode list --priority P0
python3 scripts/query_cases.py test-cases.json --mode card --case-id TEST-001
python3 scripts/query_cases.py test-cases.json --mode json --readiness AI_READY
```

四种模式：

- `overview`：项目、修订号、命中条数
- `list`：编号 / 优先级 / 标题
- `card`：前置条件与成对步骤预期
- `json`：完整执行上下文，包括 steps、execution、test_data、depends_on

查询只读。只有传入 `--run-report` 时才能按执行结果过滤。
