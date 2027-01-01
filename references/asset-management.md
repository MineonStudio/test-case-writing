# JSON 测试资产管理

JSON 是唯一权威结构化数据源，Schema 见 `schemas/test-cases.schema.json`。

## 文件组织

- 小项目：单个 `test-assets.json`
- 大项目：`test-assets/metadata.json` + 分模块 cases，但对外校验前应能汇总为同一逻辑资产
- 资产放在用户项目目录，不放进 Skill 仓库

## 关键对象

`metadata`、`requirements`、`cases`、`requirement_matrix`、`change_relations`、`execution_plans`、`execution_runs`、`platform_matrix`、`clarifications`、`dev_checks`、`environment_dependencies`、`defects`、`residual_risks`、`session_context`、`stats`

`stats` 可随时重算，不能当权威事实。未知扩展字段必须保留。

## 稳定 ID

`project_id`、`requirement_id`、`case_id`、`case_revision`、`plan_id`、`run_id`、`execution_id`、`defect_id`、`clarification_id`、`dev_check_id`

## 写入安全

写入前校验结构与版本；用 `asset_revision` 做乐观锁；临时文件 + `os.replace`；写后重读。查询脚本不得改资产。
