#!/usr/bin/env python3
"""Read-only validator for simplified test-case JSON. Standard library only."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

PRIORITIES = {"P0", "P1", "P2", "P3"}
VAGUE = ["正常显示", "运行正常", "符合预期", "无异常", "成功即可", "页面正确", "显示正常", "功能正常", "操作成功", "没有异常", "逻辑正确", "数据正常", "体验良好", "响应较快"]
SECRET_MARKERS = ["password=", "passwd=", "token=", "cookie=", "authorization:", "bearer "]


class DuplicateKeyError(ValueError):
    pass


def no_duplicate_pairs(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise DuplicateKeyError(f"duplicate JSON key: {key}")
        seen[key] = value
    return seen


def reject_nan(value):
    raise ValueError(f"invalid numeric constant: {value}")


def parse_finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"non-finite number: {value}")
    return number


def load_json(path: Path):
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        raise ValueError("empty file")
    return json.loads(raw, object_pairs_hook=no_duplicate_pairs, parse_constant=reject_nan, parse_float=parse_finite_float)


def add(findings, level, code, message):
    findings.append({"level": level, "code": code, "message": message})


def text(value):
    return "" if value is None else str(value)


def cycle(graph):
    seen, stack = set(), set()

    def dfs(node):
        if node in stack:
            return True
        if node in seen:
            return False
        seen.add(node)
        stack.add(node)
        for nxt in graph.get(node, []):
            if dfs(nxt):
                return True
        stack.remove(node)
        return False

    return any(dfs(node) for node in list(graph))


def validate_cases(data, findings):
    if not isinstance(data, dict):
        add(findings, "ERROR", "SCHEMA", "top-level value must be an object")
        return
    if "completeness" in data:
        add(findings, "ERROR", "INVALID_COMPLETENESS", "input JSON cannot lower validation via completeness")
    cases = data.get("cases")
    if not isinstance(cases, list) or not cases:
        add(findings, "ERROR", "EMPTY_CASES", "cases must be a non-empty array")
        return
    requirements = data.get("requirements")
    req_ids = set()
    if requirements is not None:
        if not isinstance(requirements, list):
            add(findings, "ERROR", "TYPE", "requirements must be an array")
        else:
            for item in requirements:
                if not isinstance(item, dict) or not text(item.get("id")).strip():
                    add(findings, "ERROR", "REQUIREMENT", "each requirement needs a non-empty id")
                    continue
                rid = text(item.get("id")).strip()
                if rid in req_ids:
                    add(findings, "ERROR", "DUP_ID", f"duplicate requirement id {rid}")
                req_ids.add(rid)
    ids = []
    titles = []
    graph = {}
    for idx, case in enumerate(cases, start=1):
        if not isinstance(case, dict):
            add(findings, "ERROR", "TYPE", f"case #{idx} must be an object")
            continue
        cid = text(case.get("id")).strip()
        if not cid:
            add(findings, "ERROR", "MISSING_FIELD", f"case #{idx} empty id")
        ids.append(cid)
        title = text(case.get("title")).strip()
        if not title:
            add(findings, "ERROR", "MISSING_FIELD", f"{cid or idx} empty title")
        titles.append(title)
        if not text(case.get("module")).strip():
            add(findings, "ERROR", "MISSING_FIELD", f"{cid or idx} empty module")
        priority = text(case.get("priority")).strip()
        if priority not in PRIORITIES:
            add(findings, "ERROR", "ENUM", f"{cid or idx} invalid priority")
        if "platforms" in case:
            platforms = case.get("platforms")
            if not isinstance(platforms, list) or not platforms or any(not text(p).strip() for p in platforms):
                add(findings, "ERROR", "TYPE", f"{cid or idx} platforms must be a non-empty string array")
        steps = case.get("steps")
        if not isinstance(steps, list) or not steps:
            add(findings, "ERROR", "STEP_EMPTY", f"{cid or idx} steps must be a non-empty array")
            steps = []
        for sidx, step in enumerate(steps, start=1):
            if not isinstance(step, dict):
                add(findings, "ERROR", "TYPE", f"{cid or idx} step #{sidx} must be an object")
                continue
            action = text(step.get("action")).strip()
            expected = text(step.get("expected")).strip()
            if not action or not expected:
                add(findings, "ERROR", "STEP_EMPTY", f"{cid or idx} step #{sidx} needs action and expected")
            if expected and any(v == expected or (v in expected and len(expected) <= 8) for v in VAGUE):
                add(findings, "WARNING", "VAGUE_EXPECTED", f"{cid or idx} vague expected result")
        if "requirement_ids" in case:
            rids = case.get("requirement_ids")
            if not isinstance(rids, list) or any(not text(r).strip() for r in rids):
                add(findings, "ERROR", "TYPE", f"{cid or idx} requirement_ids must be a string array")
            elif req_ids:
                missing = [r for r in rids if r not in req_ids]
                if missing:
                    add(findings, "ERROR", "BAD_REF", f"{cid or idx} references missing requirements {missing}")
        if "depends_on" in case:
            deps = case.get("depends_on")
            if not isinstance(deps, list) or any(not text(d).strip() for d in deps):
                add(findings, "ERROR", "TYPE", f"{cid or idx} depends_on must be a string array")
                deps = []
            graph[cid] = [text(d).strip() for d in deps]
        else:
            graph[cid] = []
        if "assertions" in case:
            assertions = case.get("assertions")
            if not isinstance(assertions, list):
                add(findings, "ERROR", "TYPE", f"{cid or idx} assertions must be an array")
            else:
                for assertion in assertions:
                    if not isinstance(assertion, dict) or not assertion:
                        add(findings, "ERROR", "ASSERTION", f"{cid or idx} assertion must be a non-empty object")
        if "test_data" in case and not isinstance(case.get("test_data"), (dict, list)):
            add(findings, "ERROR", "TYPE", f"{cid or idx} test_data must be object or array")
        blob = json.dumps(case, ensure_ascii=False).lower()
        if any(marker in blob for marker in SECRET_MARKERS):
            add(findings, "WARNING", "SECRET", f"{cid or idx} may contain credential markers")
        if case.get("cleanup") in (None, "") and any(word in blob for word in ("安装", "卸载", "开关", "登录", "创建")):
            add(findings, "WARNING", "CLEANUP", f"{cid or idx} changes state but has no cleanup")
        exe = case.get("execution_requirements")
        if isinstance(exe, dict) and exe.get("manual_only") and "android" in blob and "浏览器" in blob:
            add(findings, "WARNING", "EXECUTION", f"{cid or idx} has contradictory execution requirements")
    known = {i for i in ids if i}
    if [i for i in ids if i and ids.count(i) > 1]:
        add(findings, "ERROR", "DUP_ID", "duplicate case ids")
    dup_titles = [t for t in titles if t and titles.count(t) > 1]
    if dup_titles:
        add(findings, "WARNING", "DUP_TITLE", f"duplicate titles: {sorted(set(dup_titles))}")
    for cid, deps in graph.items():
        for dep in deps:
            if dep not in known:
                add(findings, "ERROR", "DEPENDS", f"{cid} depends on missing {dep}")
            if dep == cid:
                add(findings, "ERROR", "DEPENDS", f"{cid} cannot depend on itself")
    if cycle(graph):
        add(findings, "ERROR", "DEPENDS", "cyclic depends_on")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate simplified test-case JSON.")
    parser.add_argument("path")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    path = Path(args.path)
    findings = []
    before = path.read_bytes() if path.exists() else None
    if not path.exists():
        add(findings, "ERROR", "NOT_FOUND", f"file not found: {path}")
    else:
        try:
            data = load_json(path)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            add(findings, "ERROR", "INVALID_JSON", str(exc))
            data = None
        if data is not None:
            validate_cases(data, findings)
        if path.read_bytes() != before:
            add(findings, "ERROR", "MUTATED", "validation modified the input file")
    errors = [f for f in findings if f["level"] == "ERROR"]
    report = {
        "ok": not errors,
        "errors": len(errors),
        "warnings": len([f for f in findings if f["level"] == "WARNING"]),
        "findings": findings,
        "path": str(path),
    }
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"validate_cases: {path}")
        print(f"status: {'PASS' if report['ok'] else 'FAIL'}")
        if report["ok"] and not findings:
            print("OK: no findings")
        for item in findings:
            print(f"{item['level']}: {item['code']}: {item['message']}")
        print(f"summary: errors={report['errors']} warnings={report['warnings']}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
