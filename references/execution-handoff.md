# 执行交接

设计资产只描述如何执行，不保存单次结果。

交接给 AI 执行器的最小内容：

- `case_id`、`case_revision`
- `preconditions`、`test_data`
- `execution.readiness` 与所需能力/环境/权限
- 成对 `steps`
- `depends_on`、`evidence_requirements`、`cleanup`

执行器为每个平台/设备/轮次写出独立报告，结构见 `schemas/test-run.schema.json`。

随后只读运行：

```bash
python3 scripts/validate_run.py test-cases.json runs/android-run.json
python3 scripts/summarize_run.py test-cases.json runs/android-run.json
```

失败必须给出 11 类原因之一。不完整报告标记 `PARTIAL`，不虚构完成率。
