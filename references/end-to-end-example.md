# 端到端操作示例

本示例演示：设计用例 → 只发 Android P0 每次 3 条 → 1 通过 / 2 失败 / 3 先跳过 → 次日跨会话继续 → 生成本轮测试报告。

资产文件：`evals/samples/normalized_asset_demo.json` 的同类结构。下面用临时副本说明命令，不改仓库样例。

## 1. 设计用例

用户：

```text
按省流量开关需求设计 Android/iOS 用例，先出 JSON。
```

AI 生成 JSON 资产，结构化 `steps` 为权威步骤，并运行：

```bash
python3 scripts/validate_cases.py asset.json
```

会话先给概览，不默认甩出 11 列宽表。

## 2. 只发 Android P0，每次 3 条

用户：

```text
只执行 Android 的 P0，每次 3 条。
```

结构化操作：

```bash
python3 scripts/plan_cases.py asset.json --command create --expected-revision 1 --plan-name "Android P0" --priority P0 --platform Android
python3 scripts/record_results.py asset.json --expected-revision 2 --command start_run
python3 scripts/record_results.py asset.json --expected-revision 3 --command dispatch_batch --batch-size 3
python3 scripts/query_cases.py asset.json --platform Android --priority P0 --json
```

资产变化：新增计划快照 `selected_case_ids`，`session_context.current_batch` 写入本批 `instance_id`。查询不改变结果。

## 3. 第 1 条通过、第 2 条失败、第 3 条先跳过

用户：

```text
第1条通过，第2条失败，开关默认是开的，第3条先跳过。
```

结构化操作：

```bash
python3 scripts/record_results.py asset.json --expected-revision 4 --payload '{"temp_index":1,"batch_id":"BATCH-001","platform":"Android","result":"通过","operation_id":"OP-1"}'
python3 scripts/record_results.py asset.json --expected-revision 5 --payload '{"temp_index":2,"batch_id":"BATCH-001","platform":"Android","result":"失败","actual_result":"开关默认开启","operation_id":"OP-2"}'
python3 scripts/record_results.py asset.json --expected-revision 6 --command skip_instance --instance-id INST-...
```

资产变化：
- 第 1 条当前结果为通过
- 第 2 条当前结果为失败，可生成本地缺陷草稿
- 第 3 条流程状态为暂时跳过，正式结果仍为未执行

## 4. 次日跨会话继续

用户：

```text
昨天做到一半，继续。
```

新进程重新读取同一 JSON：

```bash
python3 scripts/query_cases.py asset.json --pending-only --json
python3 scripts/record_results.py asset.json --expected-revision 7 --command resume_run
python3 scripts/record_results.py asset.json --expected-revision 8 --command dispatch_batch --batch-size 3
```

资产变化：已通过/失败实例不再进入待测；跳过实例可重新领取；未反馈实例仍为未执行。

## 5. 生成本轮测试报告

```bash
python3 scripts/test_progress.py asset.json --json
```

报告必须重算完成率、通过率、计划通过率、阻塞率和 P0 指标。任一必测平台失败、阻塞或未执行时，整体不得判通过。未经授权不得向外部缺陷系统提单。
