# 精简 JSON 用例格式

推荐默认文件名：先 `test-points.json`，再 `test-cases.json`。写入用户项目目录，不写入 Skill 安装目录。

## 阶段 A：`test-points.json`

设计类任务无论大小，先产出原子测试点清单，只列测试点，不写操作步骤与详细断言。

顶层必有非空 `points` 数组。每条测试点最小字段：

- `id`：如 `TP-001`，文件内唯一
- `module`
- `requirement_id`：非空字符串
- `target`：本测试点唯一主判定目标
- `dimension`：如 `happy_path`、`boundary`、`negative`、`state`、`security`、`analytics`、`compatibility`、`concurrency`、`recovery`
- `priority`：`P0` / `P1` / `P2` / `P3`

可选：`platforms`、`checkpoint_refs`、`notes`。

原子性：不同账号/角色、不同前置状态、不同规则分支或异常结果必须拆成独立测试点。跨平台仅当行为完全一致时共用 1 个 `TP-*`。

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

设计交付时每条用例还必须有：

- `test_point_id`：非空字符串，与 `test-points.json` 中恰好一个 `TP-*` 一一对应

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
- 设计交付用 `python3 scripts/validate_cases.py test-cases.json --points test-points.json` 校验 1:1 闭环：不得漏点、不得把多个测试点打包进一条用例、不得重复映射、不得引用不存在的 `test_point_id`。
- 不传 `--points` 时，校验器只做既有用例结构检查。
- 评审默认只读；增量维护不覆盖原始输入文件。
