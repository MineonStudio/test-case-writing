# 报告

使用独立 run 报告汇总，不从设计资产里的静态结果字段计算。

```bash
python3 scripts/summarize_run.py test-cases.json runs/RUN-001-Android.json
```

- 分母是本轮 `selected_cases` 数量
- 零分母返回 `N/A`
- 结果不完整时状态为 `PARTIAL`，计划通过率为 `N/A`
- 脚本只读，不修改设计资产和原始报告
