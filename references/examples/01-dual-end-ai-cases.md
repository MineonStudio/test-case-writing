# 示例 1：从需求生成 Android/iOS 真机 AI 可执行用例

前提：使用仓库内模拟样例 `evals/samples/scenario-c-dual-end-acceptance.json`，不连接真实设备。

用户：

```text
省流量开关要在 Android 和 iOS 真机验证，请给出 AI 可执行用例。
```

预期资产特征：

- 用例 `execution.readiness` 为 `AI_CONDITIONAL`，因为需要真机条件
- 不因真机平台默认写成人工执行
- `steps` 成对且预期可观察

可运行命令：

```bash
python3 scripts/validate_cases.py evals/samples/scenario-c-dual-end-acceptance.json
python3 scripts/query_cases.py evals/samples/scenario-c-dual-end-acceptance.json --mode card --platform Android
```
