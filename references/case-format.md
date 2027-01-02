# 精简 JSON 用例格式

推荐默认文件名：先 `test-points.json`，再 `test-cases.json`。写入用户项目目录，不写入 Skill 安装目录。

## 阶段 A：`test-points.json`

设计类任务无论大小，先按两遍扫描产出原子测试点清单，只列测试点，不写操作步骤与详细断言。

- **Pass 1 · 纵向功能与完整主链路**：逐个需求/能力拆完整闭环（入口 → 核心操作 → 状态落库/变更 → 关联页面刷新/返回 → 边界值与异常拦截）。禁止只孤立测改动控件而脱离所属主链路。
- **Pass 2 · 横向 6 大通用盲区扫盲**：写完 Pass 1 后，对照本次需求涉及的实体、接口、状态与端，逐项扫 `identity_sync`、`data_consistency`、`race_and_recovery`、`security_abuse`、`observability_stats`、`protocol_and_boundary`。细则见 `coverage-rules.md`。

顶层必有非空 `points` 数组。每条测试点最小字段：

- `id`：如 `TP-001`，文件内唯一
- `module`
- `requirement_id`：非空字符串
- `target`：本测试点唯一主判定目标，必须是单一主判定句
- `dimension`：如 `happy_path`、`boundary`、`negative`、`state`、`security`、`analytics`、`compatibility`、`concurrency`、`recovery`
- `priority`：`P0` / `P1` / `P2` / `P3`

可选：`platforms`、`checkpoint_refs`、`notes`。

顶层可选对象 `sweep_audit`：正式设计应写出，用于审计 Pass 2。键必须是上述 6 个固定维度名，且 6 项都要出现。每项含 `status`：`"applicable"` 或 `"na"`。

- `status == "applicable"`：必须提供非空 `point_ids` 字符串数组，每个 ID 必须真实存在于 `points`。
- `status == "na"`：必须提供非空 `reason`，说明本次需求确实不涉及该横切面。

不提供 `sweep_audit` 时，校验器保持向后兼容，不因此报错。

每条 `TP-*` 的 `target` 只写一个主判定句：

- 禁止用中文分号 `；` 或英文分号 `;` 串联多个目标
- 禁止在一条内合并正常分支与“否则 / 反之 / 若缺失则回退”等逆分支或兜底分支
- 禁止在一条内写入两个及以上不同的 HTTP 4xx/5xx 状态码或业务错误码
- 同一页面或同一响应中的静态同源展示字段可用顿号或逗号并列，单分支前置条件句保持 1 条

阶段 A 产出大量测试点时，按模块分批产出并汇总，确保每条都保持单一判定目标且不压缩。`validate_cases.py --points` 对上述打包写法报 `POINT_MULTI_TARGET`。

原子边界正反判据：

必须拆为独立 `TP-*`：

- 不同的前置状态或账号/角色（如未开通新购、在期续费、过期重购、已持最高档拦截）
- 不同的等价类或输入边界判定（如有效下限、有效上限、空输入拦截、超上限拦截；不得把“下限和上限通过，空和超上限拦截”合并为 1 条）
- 不同的触发路径或不同结果/错误码分支（如确认提交成功、点击取消不生效、余额不足拦截、并发冲突拒绝）
- 不同的失败恢复路径（如弱网重试、接口失败提示、断流重放）
- 存在真实行为差异的不同平台/形态（如独立应用态、浏览器标签页、原生 App）

不应机械拆碎：

- 同一前置状态、同一操作后、在同一页面或同一接口响应中同时呈现的一组静态同源展示字段（例如同一张商品/套餐卡片上同时展示的标题、原价、折后价与折合单价，或同一默认页同时选中的默认分类与默认选项），保留为 1 个 `TP-*`，在阶段 B 写成该用例的多条 `assertions`，不得按“一个字段一条测试点”拆碎
- 多端行为完全一致的功能点，保持 1 个 `TP-*` 并在 `platforms` 中列出适用端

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
