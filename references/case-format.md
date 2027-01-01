# 精简 JSON 用例格式

推荐默认文件名：`test-cases.json`。写入用户项目目录，不写入 Skill 安装目录。

## 顶层

必有：

- `cases`：非空数组

按需：

- `feature`、`scope`
- `requirements`：`[{ "id", "description" }]`
- `clarifications`
- `residual_risks`

不强制 `project_id`、`asset_revision`、`case_revision`、覆盖矩阵、统计对象或执行报告字段。若输入自行带有 `completeness` 并试图降低校验，校验器必须拒绝。

## 用例最小必要字段

每条正式可执行用例包含：

- `id`：非空且在文件内唯一，延续用户既有编号格式
- `module`
- `title`
- `priority`：`P0` / `P1` / `P2` / `P3`
- `steps`：非空数组，每项含非空 `action` 与可观察 `expected`

有明确平台时写 `platforms`。有必要时写 `preconditions`。

## 按需字段

仅在确有必要时输出，不堆砌空数组、空对象或默认值：

- `requirement_ids`
- `risk`
- `tags`
- `test_data`
- `depends_on`
- `execution_requirements`
- `assertions`
- `evidence`
- `cleanup`
- `notes`

## 质量要求

- 每步预期可观察，禁止模糊判定。
- 业务内容必须与测试目标一致，例如 Android 购物车用例不得套用 Web 登录步骤。
- 不保存真实密码、Token、Cookie 或密钥。
- 不虚构 XPath、CSS、Resource ID 或自动化脚本。
- `depends_on` 只能引用本文件中真实存在的用例，且不得成环。
- 若同时声明 `requirements` 与 `requirement_ids`，引用必须完整。
- 当前可执行 `cases` 只保留仍有效的用例；失效历史用例不得混入当前集合。
- 评审默认只读；增量维护不覆盖原始输入文件。
