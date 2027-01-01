# 脚本说明

全部脚本默认离线。查询、回归选择和报告汇总只读。

| 脚本 | 用途 |
| --- | --- |
| `validate_framework.py` | 校验知识库与文档计数 |
| `validate_cases.py` | 校验 4.0.0 设计资产；3.x 需先迁移 |
| `migrate_asset.py` | 安全迁移旧资产，默认不覆盖源文件和已有目标 |
| `query_cases.py` | 只读查询，支持 overview/list/card/json |
| `select_regression.py` | 风险驱动回归选择 |
| `validate_run.py` | 校验独立执行报告 |
| `summarize_run.py` | 只读汇总独立执行报告 |
| `export_xlsx.py` / `json_to_xlsx.py` | 单向导出 4-Sheet Excel |
| `export_csv.py` | 单向 CSV 导出，含公式前缀防护 |
| `query_framework.py` | 按角色/分类/主题/检查点抽取 |
| `run_local_checks.py` | 本地一键校验 |
