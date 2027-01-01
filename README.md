# test-case-writing

面向 AI 自动化执行的测试用例设计与资产维护技能。默认维护 4.0.0 JSON 设计资产，把执行结果放到独立 run 报告中只读分析。

覆盖知识库当前为 **34** 个一级分类、**184** 个二级主题、**659** 个三级检查点。

## 常用命令

```bash
python3 scripts/validate_framework.py
python3 scripts/validate_cases.py evals/samples/normalized_asset_demo.json
python3 scripts/query_cases.py evals/samples/normalized_asset_demo.json --mode json
python3 scripts/select_regression.py evals/samples/scenario-a-web-mall-incremental.json --requirement-id REQ-SHIP-002
python3 scripts/export_xlsx.py evals/samples/scenario-b-async-jobs-smoke.json --output /tmp/sample-b.xlsx
python3 scripts/run_local_checks.py
```

3.x 资产先迁移：

```bash
python3 scripts/migrate_asset.py old.json --output new.json --dry-run
```

示例见 `references/examples/`。`openpyxl` 仍是可选依赖，脚本不会自动安装。
