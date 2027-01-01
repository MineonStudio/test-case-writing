# 示例 3：读取 Android 与 iOS 独立报告并只选仍失败项

前提：先准备一份设计资产和两份独立报告。下面命令使用临时文件，不改仓库样例。

```bash
python3 scripts/query_cases.py evals/samples/normalized_asset_demo.json --mode json --platform Android
```

分析步骤：

1. 分别 `validate_run.py` 校验 Android、iOS 报告的项目、修订、平台和用例修订。
2. `summarize_run.py` 分别汇总，不把两端结果写回设计资产。
3. `select_regression.py --rerun-failed --platform Android --run-report ...` 只选择该平台最新仍失败的用例。

若 Android 失败而 iOS 通过，复测范围不得自动带上 iOS。若历史失败但最新复测已通过，不得再进入失败复测集合。
