# test-case-writing

面向测试用例设计、评审、增量维护和 AI 可执行 JSON 交付的技能。职责止于结构化设计交付。

覆盖知识库当前为 **34** 个一级分类、**184** 个二级主题、**659** 个三级检查点、**877** 个唯一节点。

## 常用命令

```bash
python3 scripts/validate_cases.py examples/web.json
python3 scripts/validate_cases.py examples/web.json --points examples/web.points.json
python3 scripts/query_framework.py --role R3 --category 金额与数值计算 --json
python3 -m unittest discover -s tests -v
```

设计类任务无论需求大小，统一先按两遍扫描产出 `test-points.json`（正式设计写入 `sweep_audit`），再按测试点 1:1 实例化 `test-cases.json`，最后运行：

```bash
python3 scripts/validate_cases.py test-cases.json --points test-points.json
```

不传 `--points` 时，校验器保持原有用例结构检查。格式见 `references/case-format.md`，样例见 `examples/`。

评审默认只读，不改原文件、不新建交付文件。增量维护不覆盖原始输入，按需先写增量测试点再展开用例。
