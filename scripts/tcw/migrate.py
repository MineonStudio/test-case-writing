from __future__ import annotations

import copy

from .constants import LEGACY_SCHEMA, SCHEMA_VERSION
from .model import case_id_of, split_ids, steps_from_legacy, text


FIELD_PAIRS = [
    ("case_id", "用例编号"),
    ("title", "用例标题"),
    ("priority", "优先级"),
    ("module", "所属模块"),
    ("preconditions", "前置条件"),
]


def _conflict(case, left, right):
    a, b = text(case.get(left)).strip(), text(case.get(right)).strip()
    return bool(a and b and a != b)


def migrate_case(case, findings):
    item = copy.deepcopy(case)
    for left, right in FIELD_PAIRS:
        if _conflict(item, left, right):
            findings.append(f"field conflict {case_id_of(item)}: {left} vs {right}")
    cid = case_id_of(item)
    item["case_id"] = cid
    item["case_revision"] = int(item.get("case_revision") or 1)
    item["module"] = text(item.get("module") or item.get("所属模块"))
    item["title"] = text(item.get("title") or item.get("用例标题"))
    item["priority"] = text(item.get("priority") or item.get("优先级") or "P2")
    item["preconditions"] = text(item.get("preconditions") or item.get("前置条件"))
    item["specialty"] = text(item.get("specialty") or item.get("归属专项"))
    if not item.get("steps"):
        try:
            item["steps"] = steps_from_legacy(item.get("测试步骤"), item.get("期待结果"))
        except ValueError as exc:
            findings.append(f"{cid} steps: {exc}")
            item["steps"] = []
    elif item.get("测试步骤") or item.get("期待结果"):
        from .model import steps_to_columns
        a, e = steps_to_columns(item["steps"])
        if text(item.get("测试步骤")).strip() and text(item.get("测试步骤")).strip() != a:
            findings.append(f"{cid} steps conflict with 测试步骤")
        if text(item.get("期待结果")).strip() and text(item.get("期待结果")).strip() != e:
            findings.append(f"{cid} expected conflict with 期待结果")
    legacy_mode = text(item.get("执行方式") or item.get("execution_method"))
    readiness = text((item.get("execution") or {}).get("readiness"))
    if not readiness:
        if legacy_mode == "AI 执行":
            readiness = "AI_CONDITIONAL"
        elif text(item.get("design_status")) == "研发自查":
            readiness = "DEV_CHECK"
        elif text(item.get("design_status")) == "待澄清":
            readiness = "NEEDS_CLARIFICATION"
        else:
            readiness = "AI_ASSISTED" if "真机" in text(item.get("前置条件") or item.get("preconditions")) else "MANUAL_ONLY"
    item["execution"] = {
        "preferred_method": "AI" if readiness.startswith("AI_") else "MANUAL",
        "readiness": readiness,
        "reason": text(item.get("execution_reason") or item.get("前置条件")),
        "required_capabilities": item.get("required_capabilities") or [],
        "required_environment": text(item.get("required_environment") or item.get("前置条件")),
        "required_permissions": item.get("required_permissions") or [],
    }
    item.setdefault("requirement_ids", split_ids(item.get("requirement_ids")))
    item.setdefault("design_status", item.get("design_status") or "可执行")
    item.setdefault("lifecycle_status", item.get("lifecycle_status") or "有效")
    item.setdefault("depends_on", item.get("depends_on") or [])
    item.setdefault("test_data", item.get("test_data") or {})
    item.setdefault("evidence_requirements", item.get("evidence_requirements") or ["关键步骤截图或日志"])
    item.setdefault("cleanup", item.get("cleanup") or "恢复本次测试改动的可控数据")
    return item


def extract_runs(asset):
    runs = []
    grouped = {}
    for row in asset.get("execution_runs") or []:
        key = (
            text(row.get("run_id") or "RUN-LEGACY"),
            text(row.get("platform") or "UNSPECIFIED"),
            text(row.get("device")),
            text(row.get("environment")),
            text(row.get("test_version") or (asset.get("metadata") or {}).get("current_test_version")),
        )
        grouped.setdefault(key, []).append(row)
    for (run_id, platform, device, environment, version), rows in grouped.items():
        results = []
        selected = []
        for row in rows:
            selected.append({"case_id": text(row.get("case_id")), "case_revision": int(row.get("case_revision") or 1)})
            results.append(
                {
                    "case_id": text(row.get("case_id")),
                    "case_revision": int(row.get("case_revision") or 1),
                    "result": text(row.get("result") or "未执行"),
                    "actual_result": text(row.get("actual_result")),
                    "failure_category": text(row.get("failure_category") or ("NEEDS_REVIEW" if text(row.get("result")) == "失败" else "")),
                    "evidence": row.get("evidence") or [],
                    "attempts": int(row.get("attempts") or 1),
                    "record_status": text(row.get("record_status") or "有效"),
                }
            )
        runs.append(
            {
                "schema_version": "1.0.0",
                "project_id": text((asset.get("metadata") or {}).get("project_id")),
                "run_id": run_id,
                "test_version": version,
                "asset_revision": int((asset.get("metadata") or {}).get("asset_revision") or 1),
                "platform": platform,
                "device": device,
                "environment": environment,
                "selected_cases": selected,
                "results": results,
                "source": "migrated-legacy-execution",
            }
        )
    return runs


def migrate_asset(asset):
    findings = []
    version = text(asset.get("schema_version"))
    if version not in LEGACY_SCHEMA and version != SCHEMA_VERSION:
        findings.append(f"unsupported schema_version {version}")
    design = copy.deepcopy(asset)
    design["schema_version"] = SCHEMA_VERSION
    design["cases"] = [migrate_case(c, findings) for c in asset.get("cases") or []]
    if not design.get("requirements"):
        design["requirements"] = [
            {"requirement_id": text(r.get("需求编号") or r.get("requirement_id")), "title": text(r.get("独立需求点") or r.get("title"))}
            for r in asset.get("requirement_matrix") or []
            if text(r.get("需求编号") or r.get("requirement_id"))
        ]
    hist = []
    for case in asset.get("historical_cases") or []:
        item = migrate_case(case, findings)
        if case.get("测试结果"):
            item["historical_result_snapshot"] = case.get("测试结果")
        hist.append(item)
    design["historical_cases"] = hist
    for key in ("execution_runs", "execution_plans", "execution_instances", "session_context", "platform_matrix", "defects"):
        design.pop(key, None)
    runs = extract_runs(asset)
    unmapped = [k for k in asset.keys() if k not in design and k not in {"execution_runs", "execution_plans", "execution_instances", "session_context", "platform_matrix", "defects", "schema_version"}]
    return {
        "design": design,
        "runs": runs,
        "findings": findings,
        "counts": {
            "cases_before": len(asset.get("cases") or []),
            "cases_after": len(design.get("cases") or []),
            "runs_extracted": len(runs),
        },
        "unmapped_fields": unmapped,
    }
