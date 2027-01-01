# 历史验收追踪

本表只作工程审查材料，不进入 Skill 默认加载。

| 历史编号 | 分类 | 说明 |
| --- | --- | --- |
| 原 FIX 中的设计校验、追踪、覆盖率、11 列导出 | RETAINED | 仍由 validate_cases / export_xlsx 承担 |
| 原 FIX 中的人工记录、分批、回填、计划状态机 | RETIRED | 第四轮已退出核心，本轮未恢复 |
| 第二轮 FIX-01～FIX-09 执行实例与批次 | RETIRED | 改为独立 run 报告 |
| 第二轮 FIX-10～FIX-20 校验与导出 | MODIFIED | 校验保留，Excel 改为单向导出 |
| 第二轮 FIX-21～FIX-27 文档 | MODIFIED | 文档已按 AI 执行交接重写 |
| T01～T100 | MOVED | 不再作为当前编号；对应目标并入 DESIGN/ASSET/EXPORT 等原 127 项 |
| R2-001～R2-060 | RETIRED / MOVED | 人工续测与回填 RETIRED；校验与统计目标 MOVED 到 RUN/SAFE |
| 场景 A～C | RETAINED | 样例保留并升级到 4.0.0 |
| 场景 D～M 人工执行流 | RETIRED | 由新 A～K 工作流替代 |
| 第三轮问题中的报告覆盖 | MODIFIED | 验收报告改为单一收集器并绑定 commit |

未在旧提交中找到独立定义文本的条目不猜测为 PASS，记为 MISSING_SPEC 的仅限无法从现存文档恢复原文的历史编号。当前仓库未保留 T/R2 逐条原文，因此 T01～T100 与 R2 逐条原文记为 MISSING_SPEC，只保留归类，不把它们计入本轮 PASS。
