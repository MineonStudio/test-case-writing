# 验收编号映射

本文件记录原始 T01–T100 与本轮 R2-001–R2-060 的验收目标。自动化实现位于：

- `scripts/tests/test_acceptance.py`：T01–T100
- `scripts/tests/test_r2.py`：R2-001–R2-060
- `scripts/tests/test_workflows.py`：A–M 脚本端到端

状态只允许：PASS / FAIL / PARTIAL / SKIPPED / NOT_VERIFIED / NOT_APPLICABLE / MISSING_SPEC。

未安装 `openpyxl` 时，T01、T02、T03、T50、R2-051 至 R2-055、场景 M 记为 SKIPPED，不得记为 PASS。

AI 自然语言理解评估记为 NOT_VERIFIED。固定样例校验不等于模型真实生成。

报告默认不写回仓库。仅当设置 `TCW_REPORT_OUT` 时输出到指定路径。
