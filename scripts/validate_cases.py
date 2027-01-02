#!/usr/bin/env python3
"""Read-only validator for simplified test-case JSON. Standard library only."""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path

PRIORITIES = {"P0", "P1", "P2", "P3"}
SWEEP_DIMENSIONS = (
    "identity_sync",
    "data_consistency",
    "race_and_recovery",
    "security_abuse",
    "observability_stats",
    "protocol_and_boundary",
)
SWEEP_DIMENSION_SET = set(SWEEP_DIMENSIONS)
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


def nonempty_str(value):
    return isinstance(value, str) and bool(value.strip())


def load_json_text(raw):
    if not raw.strip():
        raise ValueError("empty file")
    return json.loads(raw, object_pairs_hook=no_duplicate_pairs, parse_constant=reject_nan, parse_float=parse_finite_float)


def add(findings, level, code, message):
    findings.append({"level": level, "code": code, "message": message})


def has_cycle(graph):
    indegree = {node: 0 for node in graph}
    for node, deps in graph.items():
        for dep in deps:
            if dep in indegree:
                indegree[node] += 1
    ready = [node for node, degree in indegree.items() if degree == 0]
    seen = 0
    outgoing = {node: [] for node in graph}
    for node, deps in graph.items():
        for dep in deps:
            if dep in outgoing:
                outgoing[dep].append(node)
    while ready:
        node = ready.pop()
        seen += 1
        for nxt in outgoing.get(node, []):
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                ready.append(nxt)
    return seen != len(graph)


def validate_cases(data, findings):
    if data is None:
        add(findings, "ERROR", "SCHEMA", "top-level value must be an object, got null")
        return
    if not isinstance(data, dict):
        add(findings, "ERROR", "SCHEMA", f"top-level value must be an object, got {type(data).__name__}")
        return
    if not data:
        add(findings, "ERROR", "SCHEMA", "empty object is not a valid case file")
        return
    if "completeness" in data:
        add(findings, "ERROR", "INVALID_COMPLETENESS", "input JSON cannot lower validation via completeness")
    cases = data.get("cases")
    if not isinstance(cases, list) or not cases:
        add(findings, "ERROR", "EMPTY_CASES", "cases must be a non-empty array")
        return
    requirements_declared = "requirements" in data
    requirements = data.get("requirements")
    req_ids = set()
    if requirements_declared:
        if not isinstance(requirements, list):
            add(findings, "ERROR", "TYPE", "requirements must be an array")
            requirements = []
        for item in requirements:
            if not isinstance(item, dict) or not nonempty_str(item.get("id")):
                add(findings, "ERROR", "REQUIREMENT", "each requirement needs a non-empty string id")
                continue
            rid = item.get("id").strip()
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
        cid = case.get("id")
        if not nonempty_str(cid):
            add(findings, "ERROR", "MISSING_FIELD", f"case #{idx} empty id")
            cid = ""
        else:
            cid = cid.strip()
        ids.append(cid)
        title = case.get("title")
        if not nonempty_str(title):
            add(findings, "ERROR", "MISSING_FIELD", f"{cid or idx} empty title")
            titles.append("")
        else:
            titles.append(title.strip())
        if not nonempty_str(case.get("module")):
            add(findings, "ERROR", "MISSING_FIELD", f"{cid or idx} empty module")
        priority = case.get("priority")
        if not nonempty_str(priority) or priority.strip() not in PRIORITIES:
            add(findings, "ERROR", "ENUM", f"{cid or idx} invalid priority")
        if "platforms" in case:
            platforms = case.get("platforms")
            if not isinstance(platforms, list) or not platforms or any(not nonempty_str(p) for p in platforms):
                add(findings, "ERROR", "TYPE", f"{cid or idx} platforms must be a non-empty string array")
        steps = case.get("steps")
        if not isinstance(steps, list) or not steps:
            add(findings, "ERROR", "STEP_EMPTY", f"{cid or idx} steps must be a non-empty array")
            steps = []
        for sidx, step in enumerate(steps, start=1):
            if not isinstance(step, dict):
                add(findings, "ERROR", "TYPE", f"{cid or idx} step #{sidx} must be an object")
                continue
            if not nonempty_str(step.get("action")) or not nonempty_str(step.get("expected")):
                add(findings, "ERROR", "STEP_EMPTY", f"{cid or idx} step #{sidx} needs action and expected")
            expected = step.get("expected").strip() if nonempty_str(step.get("expected")) else ""
            if expected and any(v == expected or (v in expected and len(expected) <= 8) for v in VAGUE):
                add(findings, "WARNING", "VAGUE_EXPECTED", f"{cid or idx} vague expected result")
        if "requirement_ids" in case:
            rids = case.get("requirement_ids")
            if not isinstance(rids, list) or any(not nonempty_str(r) for r in rids):
                add(findings, "ERROR", "TYPE", f"{cid or idx} requirement_ids must be a string array")
            elif requirements_declared:
                missing = [r.strip() for r in rids if r.strip() not in req_ids]
                if missing:
                    add(findings, "ERROR", "BAD_REF", f"{cid or idx} references missing requirements {missing}")
        deps = []
        if "depends_on" in case:
            raw_deps = case.get("depends_on")
            if not isinstance(raw_deps, list) or any(not nonempty_str(d) for d in raw_deps):
                add(findings, "ERROR", "TYPE", f"{cid or idx} depends_on must be a string array")
            else:
                deps = [d.strip() for d in raw_deps]
        graph[cid or f"#{idx}"] = deps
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
    id_counts = Counter(i for i in ids if i)
    if any(count > 1 for count in id_counts.values()):
        add(findings, "ERROR", "DUP_ID", "duplicate case ids")
    title_counts = Counter(t for t in titles if t)
    dup_titles = [title for title, count in title_counts.items() if count > 1]
    if dup_titles:
        add(findings, "WARNING", "DUP_TITLE", f"duplicate titles: {sorted(dup_titles)}")
    known = {i for i in ids if i}
    for cid, deps in graph.items():
        for dep in deps:
            if dep not in known:
                add(findings, "ERROR", "DEPENDS", f"{cid} depends on missing {dep}")
            if dep == cid:
                add(findings, "ERROR", "DEPENDS", f"{cid} cannot depend on itself")
    if has_cycle({cid: [d for d in deps if d in graph] for cid, deps in graph.items()}):
        add(findings, "ERROR", "DEPENDS", "cyclic depends_on")


def confirm_unmodified(path, before, findings, label):
    if before is None or not path.exists() or not path.is_file():
        return
    try:
        if path.read_bytes() != before:
            add(findings, "ERROR", "MUTATED", f"validation modified the {label}")
    except OSError:
        pass


def validate_optional_string_array(findings, owner, field, value):
    if not isinstance(value, list) or not value or any(not nonempty_str(item) for item in value):
        add(findings, "ERROR", "TYPE", f"{owner} {field} must be a non-empty string array")
        return False
    return True


def validate_sweep_audit(data, point_ids, findings):
    """Validate optional top-level sweep_audit. Missing field is backward compatible."""
    if "sweep_audit" not in data:
        return
    audit = data.get("sweep_audit")
    if not isinstance(audit, dict):
        add(findings, "ERROR", "SWEEP_AUDIT_INVALID", "sweep_audit must be an object")
        return
    illegal = [key for key in audit if key not in SWEEP_DIMENSION_SET]
    for key in illegal:
        add(findings, "ERROR", "SWEEP_AUDIT_INVALID", f"sweep_audit has illegal dimension {key}")
    missing = [name for name in SWEEP_DIMENSIONS if name not in audit]
    if missing:
        add(findings, "ERROR", "SWEEP_AUDIT_INCOMPLETE", f"sweep_audit missing dimensions {missing}")
    known_ids = point_ids if isinstance(point_ids, set) else set()
    for name in SWEEP_DIMENSIONS:
        if name not in audit:
            continue
        item = audit.get(name)
        if not isinstance(item, dict):
            add(findings, "ERROR", "SWEEP_AUDIT_INVALID", f"sweep_audit.{name} must be an object")
            continue
        status = item.get("status")
        if status not in {"applicable", "na"}:
            add(findings, "ERROR", "SWEEP_AUDIT_INVALID", f"sweep_audit.{name} status must be applicable or na")
            continue
        if status == "applicable":
            refs = item.get("point_ids")
            if not isinstance(refs, list) or not refs or any(not nonempty_str(pid) for pid in refs):
                add(findings, "ERROR", "SWEEP_AUDIT_INVALID", f"sweep_audit.{name} point_ids must be a non-empty string array")
                continue
            for pid in refs:
                ref = pid.strip()
                if ref not in known_ids:
                    add(findings, "ERROR", "SWEEP_POINT_MISSING", f"sweep_audit.{name} references missing test point {ref}")
        elif not nonempty_str(item.get("reason")):
            add(findings, "ERROR", "SWEEP_AUDIT_INVALID", f"sweep_audit.{name} na requires a non-empty reason")


def validate_points(data, findings):
    """Validate test-points.json. Return unique point ids, or None if the file is unusable."""
    if data is None:
        add(findings, "ERROR", "SCHEMA", "test-points top-level value must be an object, got null")
        return None
    if not isinstance(data, dict):
        add(findings, "ERROR", "SCHEMA", f"test-points top-level value must be an object, got {type(data).__name__}")
        return None
    if not data:
        add(findings, "ERROR", "SCHEMA", "empty object is not a valid test-points file")
        return None
    points = data.get("points")
    if points is None:
        add(findings, "ERROR", "TYPE", "points must be a non-empty array, got null")
        return None
    if not isinstance(points, list) or not points:
        add(findings, "ERROR", "EMPTY_POINTS", "points must be a non-empty array")
        return None
    ids = []
    for idx, point in enumerate(points, start=1):
        if point is None or not isinstance(point, dict):
            add(findings, "ERROR", "TYPE", f"point #{idx} must be an object")
            continue
        pid = point.get("id")
        label = pid.strip() if nonempty_str(pid) else f"#{idx}"
        if not nonempty_str(pid):
            add(findings, "ERROR", "MISSING_FIELD", f"point #{idx} empty id")
            pid = ""
        else:
            pid = pid.strip()
        ids.append(pid)
        for field in ("module", "requirement_id", "target", "dimension"):
            if not nonempty_str(point.get(field)):
                add(findings, "ERROR", "MISSING_FIELD", f"{label} empty {field}")
        priority = point.get("priority")
        if not nonempty_str(priority) or priority.strip() not in PRIORITIES:
            add(findings, "ERROR", "ENUM", f"{label} invalid priority")
        if "platforms" in point:
            validate_optional_string_array(findings, label, "platforms", point.get("platforms"))
        if "checkpoint_refs" in point:
            validate_optional_string_array(findings, label, "checkpoint_refs", point.get("checkpoint_refs"))
        if "notes" in point and point.get("notes") is not None and not isinstance(point.get("notes"), str):
            add(findings, "ERROR", "TYPE", f"{label} notes must be a string")
    id_counts = Counter(i for i in ids if i)
    if any(count > 1 for count in id_counts.values()):
        add(findings, "ERROR", "DUP_ID", "duplicate test point ids")
    unique_ids = {i for i in ids if i}
    validate_sweep_audit(data, unique_ids, findings)
    return unique_ids


def validate_point_coverage(cases_data, point_ids, findings):
    """Enforce 1:1 mapping between test points and cases."""
    if not isinstance(point_ids, set):
        return
    cases = cases_data.get("cases") if isinstance(cases_data, dict) else None
    if not isinstance(cases, list):
        cases = []
    mapped = Counter()
    for idx, case in enumerate(cases, start=1):
        if not isinstance(case, dict):
            continue
        cid = case.get("id").strip() if nonempty_str(case.get("id")) else f"#{idx}"
        if "test_point_id" not in case:
            add(findings, "ERROR", "POINT_REF_INVALID", f"{cid} missing test_point_id")
            continue
        ref = case.get("test_point_id")
        if isinstance(ref, list):
            add(findings, "ERROR", "POINT_PACKED", f"{cid} test_point_id must be a single string, not an array")
            continue
        if not nonempty_str(ref):
            add(findings, "ERROR", "POINT_REF_INVALID", f"{cid} test_point_id must be a non-empty string")
            continue
        ref = ref.strip()
        if ref not in point_ids:
            add(findings, "ERROR", "POINT_REF_MISSING", f"{cid} references missing test point {ref}")
            continue
        mapped[ref] += 1
    for pid, count in sorted(mapped.items()):
        if count > 1:
            add(findings, "ERROR", "POINT_DUPLICATE", f"test point {pid} is mapped by {count} cases")
    for pid in sorted(point_ids):
        if mapped[pid] == 0:
            add(findings, "ERROR", "POINT_UNCOVERED", f"test point {pid} is not covered by any case")


def read_input(path: Path, findings):
    if not path.exists():
        add(findings, "ERROR", "NOT_FOUND", f"file not found: {path}")
        return False, None, None
    if path.is_dir():
        add(findings, "ERROR", "NOT_FILE", f"path is a directory: {path}")
        return False, None, None
    try:
        raw_bytes = path.read_bytes()
    except OSError as exc:
        add(findings, "ERROR", "UNREADABLE", str(exc))
        return False, None, None
    try:
        raw = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        add(findings, "ERROR", "INVALID_UTF8", str(exc))
        return False, None, raw_bytes
    try:
        return True, load_json_text(raw), raw_bytes
    except (ValueError, json.JSONDecodeError) as exc:
        add(findings, "ERROR", "INVALID_JSON", str(exc))
        return False, None, raw_bytes


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate simplified test-case JSON.")
    parser.add_argument("path")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--points", help="Optional test-points.json for 1:1 coverage validation")
    args = parser.parse_args(argv)
    path = Path(args.path)
    findings = []
    parsed, data, before = read_input(path, findings)
    if parsed:
        validate_cases(data, findings)
    confirm_unmodified(path, before, findings, "input file")
    if args.points:
        points_path = Path(args.points)
        points_parsed, points_data, points_before = read_input(points_path, findings)
        point_ids = validate_points(points_data, findings) if points_parsed else None
        if parsed and point_ids is not None:
            validate_point_coverage(data, point_ids, findings)
        confirm_unmodified(points_path, points_before, findings, "test-points file")
    errors = [f for f in findings if f["level"] == "ERROR"]
    report = {
        "ok": not errors,
        "errors": len(errors),
        "warnings": len([f for f in findings if f["level"] == "WARNING"]),
        "findings": findings,
        "path": str(path),
    }
    if args.points:
        report["points_path"] = str(Path(args.points))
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
