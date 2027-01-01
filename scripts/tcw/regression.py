from __future__ import annotations

from .model import case_id_of, get_current_baseline, split_ids, text
from .runs import latest_still_failed


def select_regression(asset, requirement_ids=None, modules=None, platforms=None, defect_case_ids=None, reports=None, priority=None, limit=None, rerun_failed=False):
    baseline = get_current_baseline(asset)
    selected = {}
    deferred = []

    def add(case, reason, bucket):
        cid = case_id_of(case)
        selected.setdefault(cid, {"case_id": cid, "reasons": [], "bucket": bucket, "priority": text(case.get("priority") or case.get("优先级"))})
        if reason not in selected[cid]["reasons"]:
            selected[cid]["reasons"].append(reason)

    reqs = set(requirement_ids or [])
    mods = set(modules or [])
    plats = set(platforms or [])
    if not any([reqs, mods, plats, defect_case_ids, reports, priority, rerun_failed]):
        return {"selected": [], "deferred": [], "uncovered_risks": ["empty filter returns empty"], "readonly": True}

    for case in baseline:
        cid = case_id_of(case)
        case_reqs = set(split_ids(case.get("requirement_ids")))
        module = text(case.get("module") or case.get("所属模块"))
        case_plats = set(case.get("applicable_platforms") or (asset.get("metadata") or {}).get("platforms") or [])
        if reqs and case_reqs & reqs:
            add(case, "直接影响：需求变更", "direct")
        elif mods and module in mods:
            add(case, "关联影响：模块变更", "related")
        if plats and case_plats and not (case_plats & plats) and cid in selected:
            selected.pop(cid, None)
        if priority and cid in selected and text(case.get("priority") or case.get("优先级")) != priority:
            deferred.append({"case_id": cid, "reason": "优先级未命中"})
            selected.pop(cid, None)

    for case in baseline:
        for dep in split_ids(case.get("depends_on")):
            if case_id_of(case) in selected:
                dep_case = next((c for c in baseline if case_id_of(c) == dep), None)
                if dep_case:
                    add(dep_case, f"必要前置依赖：{case_id_of(case)}", "dependency")

    for cid in defect_case_ids or []:
        case = next((c for c in baseline if case_id_of(c) == cid), None)
        if case:
            add(case, "缺陷复测", "defect")

    if rerun_failed:
        failed = latest_still_failed(reports or [], platform=(platforms[0] if platforms else None))
        for item in failed:
            case = next((c for c in baseline if case_id_of(c) == item["case_id"]), None)
            if case:
                add(case, f"最新仍失败：{item['platform']}", "retest")

    rows = list(selected.values())
    if limit is not None:
        rows = rows[: int(limit)]
    uncovered = []
    if reqs:
        covered = set()
        for case in baseline:
            if case_id_of(case) in {r["case_id"] for r in rows}:
                covered |= set(split_ids(case.get("requirement_ids")))
        for rid in reqs - covered:
            uncovered.append(f"{rid} 未进入本次回归选择")
    return {"selected": rows, "deferred": deferred, "uncovered_risks": uncovered, "readonly": True}
