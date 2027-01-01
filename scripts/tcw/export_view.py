from __future__ import annotations

import copy

from .model import case_id_of, normalize_case_for_export, text
from .validate import compute_coverage


def legacy_exec_mode(case):
    ready = text((case.get("execution") or {}).get("readiness"))
    if ready in {"AI_READY", "AI_CONDITIONAL", "AI_ASSISTED"}:
        return "AI 执行"
    return "人工执行"


def prepare_export_asset(data, report=None):
    asset = copy.deepcopy(data) if isinstance(data, dict) else {"cases": data}
    results = {}
    if report:
        for row in report.get("results") or []:
            results[text(row.get("case_id"))] = text(row.get("result") or "未执行")
    cases = []
    for case in asset.get("cases") or []:
        item = normalize_case_for_export(case)
        item["执行方式"] = legacy_exec_mode(case)
        item["测试结果"] = results.get(case_id_of(case), "未执行")
        cases.append(item)
    asset["cases"] = cases
    stats = compute_coverage(data if isinstance(data, dict) else asset)
    stats["用例总数"] = len(cases)
    meta = (data or {}).get("metadata") or {}
    stats["schema_version"] = (data or {}).get("schema_version") or "4.0.0"
    stats["project_id"] = meta.get("project_id") or ""
    stats["asset_revision"] = meta.get("asset_revision") or 1
    asset["stats"] = stats
    return asset
