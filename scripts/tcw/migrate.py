from __future__ import annotations

import copy
import re

from .constants import LEGACY_SCHEMA, SCHEMA_VERSION
from .model import case_id_of, split_ids, steps_from_legacy, steps_to_columns, text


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
    if not cid:
        findings.append("case missing id")
    item["case_id"] = cid
    if "case_revision" not in item:
        item["case_revision"] = 1
        item["case_revision_uncertain"] = True
        findings.append(f"{cid} case_revision missing; recorded as uncertain and set to 1 for schema")
    if item.get("module") or item.get("所属模块"):
        item["module"] = text(item.get("module") or item.get("所属模块"))
    if item.get("title") or item.get("用例标题"):
        item["title"] = text(item.get("title") or item.get("用例标题"))
    if item.get("priority") or item.get("优先级"):
        item["priority"] = text(item.get("priority") or item.get("优先级"))
    elif "priority" not in item and "优先级" not in item:
        findings.append(f"{cid} missing priority")
    if item.get("preconditions") or item.get("前置条件"):
        item["preconditions"] = text(item.get("preconditions") or item.get("前置条件"))
    if not item.get("steps"):
        try:
            item["steps"] = steps_from_legacy(item.get("测试步骤"), item.get("期待结果"))
        except ValueError as exc:
            findings.append(f"{cid} steps: {exc}")
    elif item.get("测试步骤") or item.get("期待结果"):
        a, e = steps_to_columns(item["steps"])
        if text(item.get("测试步骤")).strip() and text(item.get("测试步骤")).strip() != a:
            findings.append(f"{cid} steps conflict with 测试步骤")
        if text(item.get("期待结果")).strip() and text(item.get("期待结果")).strip() != e:
            findings.append(f"{cid} expected conflict with 期待结果")
    existing = copy.deepcopy(item.get("execution") or {})
    if not text(existing.get("readiness")):
        mode = text(item.get("执行方式") or item.get("execution_method"))
        if mode == "人工执行":
            existing.update({"preferred_method": "MANUAL", "readiness": "MANUAL_ONLY", "reason": text(item.get("execution_reason") or item.get("前置条件") or "旧资产标记为人工执行")})
            findings.append(f"{cid} mapped legacy 人工执行 to MANUAL_ONLY")
        elif mode == "AI 执行":
            existing.update({"preferred_method": "AI", "readiness": "AI_CONDITIONAL", "reason": text(item.get("execution_reason") or "旧资产标记为 AI 执行，当前条件未复核")})
            findings.append(f"{cid} mapped legacy AI 执行 to AI_CONDITIONAL")
        else:
            findings.append(f"{cid} missing execution.readiness")
    item["execution"] = existing
    if "requirement_ids" not in item:
        item["requirement_ids"] = split_ids(item.get("执行备注"))
    return item


def _safe_name(value):
    raw = text(value) or "NA"
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", raw)
    return cleaned[:80] or "NA"


def extract_runs(asset):
    runs = []
    grouped = {}
    for row in asset.get("execution_runs") or []:
        key = (
            text(row.get("run_id") or ""),
            text(row.get("platform") or ""),
            text(row.get("device")),
            text(row.get("environment")),
            text(row.get("test_version") or ""),
        )
        grouped.setdefault(key, []).append(row)
    for (run_id, platform, device, environment, version), rows in grouped.items():
        results = []
        selected = []
        for row in rows:
            revision = row.get("case_revision")
            selected.append({"case_id": text(row.get("case_id")), "case_revision": revision if revision is not None else None})
            kept = copy.deepcopy(row)
            kept.update({
                "case_id": text(row.get("case_id")),
                "result": text(row.get("result") or "未执行"),
                "actual_result": text(row.get("actual_result")),
                "record_status": text(row.get("record_status") or "有效"),
            })
            if revision is None:
                kept["case_revision_uncertain"] = True
            else:
                kept["case_revision"] = int(revision)
            results.append(kept)
        runs.append({
            "schema_version": "1.0.0",
            "project_id": text((asset.get("metadata") or {}).get("project_id")),
            "run_id": run_id or "RUN-UNKNOWN",
            "test_version": version or "UNKNOWN",
            "asset_revision": int((asset.get("metadata") or {}).get("asset_revision") or 1),
            "platform": platform or "UNSPECIFIED",
            "device": device,
            "environment": environment,
            "selected_cases": selected,
            "results": results,
            "source": "migrated-legacy-execution",
            "legacy_rows": rows,
        })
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
            {
                "requirement_id": text(r.get("需求编号") or r.get("requirement_id")),
                "title": text(r.get("独立需求点") or r.get("title")),
                "source": text(r.get("需求来源")),
                "module": text(r.get("所属模块")),
                "risk_level": text(r.get("风险等级")),
            }
            for r in asset.get("requirement_matrix") or []
            if text(r.get("需求编号") or r.get("requirement_id"))
        ]
    design["historical_cases"] = [migrate_case(c, findings) for c in asset.get("historical_cases") or []]
    archive = {}
    for key in ("execution_runs", "execution_plans", "execution_instances", "session_context", "platform_matrix", "defects"):
        if key in asset:
            archive[key] = copy.deepcopy(asset.get(key))
            design.pop(key, None)
    if archive:
        design["legacy_archive"] = archive
    runs = extract_runs(asset)
    return {
        "design": design,
        "runs": runs,
        "findings": findings,
        "counts": {
            "cases_before": len(asset.get("cases") or []),
            "cases_after": len(design.get("cases") or []),
            "runs_extracted": len(runs),
            "archived_keys": sorted(archive),
        },
        "unmapped_fields": [],
        "archive": archive,
    }


def run_filename(report):
    parts = [
        _safe_name(report.get("run_id")),
        _safe_name(report.get("platform")),
        _safe_name(report.get("device")),
        _safe_name(report.get("environment")),
        _safe_name(report.get("test_version")),
    ]
    return "-".join(parts) + ".json"
