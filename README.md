# test-case-writing

面向测试用例设计、评审、增量维护和 AI 可执行 JSON 交付的技能。职责止于结构化设计交付。

覆盖知识库当前为 **34** 个一级分类、**184** 个二级主题、**659** 个三级检查点、**877** 个唯一节点。

## 常用命令

```bash
python3 scripts/validate_cases.py examples/web.json
python3 scripts/query_framework.py --role R3 --category 金额与数值计算 --json
python3 -m unittest discover -s tests -v
```

推荐交付文件名：`test-cases.json`。格式见 `references/case-format.md`，样例见 `examples/`。

设计任务默认可保存并校验 `test-cases.json`。评审默认只读，不改原文件、不新建交付文件。增量维护不覆盖原始输入。
