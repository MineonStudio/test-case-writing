# 脚本说明

全部脚本默认离线。查询和统计只读。写入脚本不自动安装依赖。

| 脚本 | 用途 |
| --- | --- |
| `validate_framework.py` | 校验知识库与文档计数 |
| `validate_cases.py` | 校验 JSON/CSV/XLSX；CSV 返回 PARTIAL |
| `query_cases.py` | 只读查询与分批 |
| `record_results.py` | 结构化记录、更正、撤销、续测上下文 |
| `test_progress.py` | 只读进度、缺陷、报告 |
| `export_xlsx.py` / `json_to_xlsx.py` | 可选导出 4-Sheet Excel |
| `import_execution_results.py` | Excel 回填、旧表迁移、CSV 导出 |
| `query_framework.py` | 按角色/分类抽取检查点 |
| `run_local_checks.py` | 本地一键校验 |

XLSX 读写需要已安装的 `openpyxl`。未安装时明确报错，不自动安装。当前若环境无该库，真实 `.xlsx` 写入标记为未验证。
