# test-case-writing

AI 原生的 JSON 测试资产与会话式测试协作技能。给需求后，默认生成并维护 JSON，在会话中展示概览、分批执行、记录结果、续测和出报告。Excel/CSV 仅在对外交付或第三方导入时按需导出。

## 架构

保留五角色与 S0–S4。轻量查询、记录、续测和报告不必重跑完整设计流程。

覆盖知识库当前为 **34** 个一级分类、**184** 个二级主题、**659** 个三级检查点。

## 常用命令

```bash
python3 scripts/validate_framework.py
python3 scripts/validate_cases.py path/to/asset.json
python3 scripts/query_cases.py path/to/asset.json --batch-size 3 --mode card
python3 scripts/record_results.py path/to/asset.json --expected-revision 1 --payload '{"case_id":"TEST-001","platform":"Web","result":"通过","operation_id":"OP-1"}'
python3 scripts/plan_cases.py path/to/asset.json --command list
python3 scripts/import_execution_results.py path/to/asset.json --mode import-xlsx --xlsx path/to/asset.xlsx --expected-revision 1
python3 scripts/test_progress.py path/to/asset.json
python3 scripts/export_xlsx.py path/to/asset.json --output path/to/asset.xlsx
python3 scripts/run_local_checks.py
```

完整中文操作示例见 `references/end-to-end-example.md`。规范化示范资产见 `evals/samples/normalized_asset_demo.json`。

`openpyxl` 仍是可选依赖，脚本不会自动安装。无 Python 时只能人工维护资产，失去脚本校验与原子写入。

## 目录

```
.
├── SKILL.md
├── schemas/test-cases.schema.json
├── references/
├── scripts/
└── evals/
```
