# 自动化准备分级

每条用例用 `execution.readiness` 标注，不因 Android/iOS 真机就默认人工执行。

| 值 | 含义 |
| --- | --- |
| `AI_READY` | 当前已确认的工具和环境足以由 AI 执行 |
| `AI_CONDITIONAL` | 具备条件后可由 AI 执行，例如已连接真机 |
| `AI_ASSISTED` | AI 可执行主要步骤，但关键观察需协助 |
| `MANUAL_ONLY` | 必须人工，且写明原因 |
| `DEV_CHECK` | 研发自查，不计入黑盒可执行覆盖 |
| `NEEDS_CLARIFICATION` | 规则未确认 |

同时记录 `required_capabilities`、`required_environment`、`required_permissions`。不默认生成 Playwright、Appium、XPath 或坐标脚本。

导出 Excel 时映射为旧 11 列的 `AI 执行` 或 `人工执行`。
