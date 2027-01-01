# 示例 2：会员免邮门槛增量更新与自动化回归选择

前提：使用 `evals/samples/scenario-a-web-mall-incremental.json`。该样例把免邮门槛从满 100 元改为满 120 元。

```bash
python3 scripts/validate_cases.py evals/samples/scenario-a-web-mall-incremental.json
python3 scripts/select_regression.py evals/samples/scenario-a-web-mall-incremental.json --requirement-id REQ-SHIP-002
```

预期：

- 只选择与 `REQ-SHIP-002` 相关的当前基线用例
- 已被替代的 `TEST-001` 不进入当前回归
- 命令只读，不改样例文件
