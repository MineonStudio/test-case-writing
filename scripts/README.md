# 校验与导出脚本

默认离线、本地运行。不联网、不上传、不执行 Excel 公式或宏。校验脚本只读；导出脚本不修改源 JSON。

## 依赖

- Python 3 标准库即可运行核心校验，以及导出前的表格映射、防注入和覆盖保护。
- XLSX 为可选能力：仅当环境已安装 `openpyxl` 时读取或写入工作簿。未安装时会明确报错并给出安装指引，脚本**不会**自动安装任何依赖。
- 无 Python 时，按 `references/delivery-standard.md` 做人工或 AI 自检。

## 推荐双轨交付

1. 生成符合本 Skill 标准结构的交付 JSON（唯一真源）。
2. `python3 scripts/validate_cases.py path/to/delivery.json`
3. `python3 scripts/export_xlsx.py path/to/delivery.json --output path/to/delivery.xlsx`

用户只要纯 JSON、纯 Excel 或轻量 Markdown 时，按当次指定格式交付。

## 用法

```bash
python3 scripts/validate_framework.py
python3 scripts/validate_cases.py path/to/cases.json
python3 scripts/validate_cases.py path/to/cases.csv
python3 scripts/validate_cases.py path/to/cases.xlsx
python3 scripts/export_xlsx.py path/to/delivery.json --output path/to/delivery.xlsx
python3 scripts/export_xlsx.py path/to/delivery.json --output path/to/delivery.xlsx --overwrite
python3 -m unittest discover -s scripts/tests -v
```

`export_xlsx.py` 默认先复用 `validate_cases.py` 的校验逻辑；存在 ERROR 时不写文件。可用 `--skip-validate` 跳过。默认拒绝覆盖已有输出文件，除非显式传入 `--overwrite`。

存在 `ERROR` 时退出码为 1，否则为 0。`WARNING` 与 `INFO` 不单独导致失败。

`validate_cases.py` 能做确定性检查（列、枚举、编号、步骤行数、统计加总、引用）。预期是否足够具体、覆盖是否充分，仍需语义评审。
