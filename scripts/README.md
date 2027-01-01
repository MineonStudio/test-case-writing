# 校验脚本

只读、离线、本地运行。不联网、不上传、不修改被校验文件、不执行 Excel 公式或宏。

## 依赖

- Python 3 标准库即可运行核心校验。
- XLSX 为可选能力：仅当环境已安装 `openpyxl` 时读取工作簿。未安装时会明确报错提示，脚本**不会**自动安装任何依赖。
- 无 Python 时，按 `references/delivery-standard.md` 做人工或 AI 自检。

## 用法

```bash
python3 scripts/validate_framework.py
python3 scripts/validate_cases.py path/to/cases.json
python3 scripts/validate_cases.py path/to/cases.csv
python3 scripts/validate_cases.py path/to/cases.xlsx
python3 -m unittest discover -s scripts/tests -v
```

存在 `ERROR` 时退出码为 1，否则为 0。`WARNING` 与 `INFO` 不单独导致失败。

`validate_cases.py` 能做确定性检查（列、枚举、编号、步骤行数、统计加总、引用）。预期是否足够具体、覆盖是否充分，仍需语义评审。
