from __future__ import annotations

from .model import case_id_of, get_current_baseline, split_ids, text
from .runs import latest_still_failed

PRIORITY_RANK = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}


def _deps(case_id, by_id, seen=None):
    seen = seen or set()
    if case_id in seen:
        return []
    seen.add(case_id)
    case = by_id.get(case_id)
    if not case:
        return []
    ordered = []
    for dep in split_ids(case.get("depends_on")):
        ordered.extend(_deps(dep, by_id, seen))
        if dep not in ordered:
            ordered.append(dep)
    return ordered


def select_regression(asset, requirement_ids=None, modules=None, platforms=None, defect_case_ids=None, reports=None, priority=None, limit=None, rerun_failed=False, case_ids=None):
    baseline = get_current_baseline(asset)
    by_id = {case_id_of(c): c for c in baseline}
    selected = {}
    deferred = []
    notes = []

    def add(case, reason, bucket):
        cid = case_id_of(case)
        selected.setdefault(cid, {"case_id": cid, "case_revision": case.get("case_revision") or 1, "reasons": [], "bucket": bucket, "priority": text(case.get("priority") or case.get("优先级")), "risk_level": text(case.get("risk_level"))})
        if reason not in selected[cid]["reasons"]:
            selected[cid]["reasons"].append(reason)

    reqs = set(requirement_ids or [])
    mods = set(modules or [])
    plats = set(platforms or [])
    explicit = set(case_ids or [])
    if not any([reqs, mods, plats, defect_case_ids, reports, priority, rerun_failed, explicit]):
        return {"selected": [], "deferred": [], "uncovered_risks": ["empty filter returns empty"], "readonly": True}

    for case in baseline:
        cid = case_id_of(case)
        case_reqs = set(split_ids(case.get("requirement_ids")))
        module = text(case.get("module") or case.get("所属模块"))
        case_plats = set(case.get("applicable_platforms") or (asset.get("metadata") or {}).get("platforms") or [])
        pri = text(case.get("priority") or case.get("优先级"))
        matched = False
        if explicit and cid in explicit:
            add(case, "指定用例", "direct")
            matched = True
        if reqs and case_reqs & reqs:
            add(case, "直接影响：需求变更", "direct")
            matched = True
        if mods and module in mods:
            add(case, "关联影响：模块变更", "related")
            matched = True
        if plats and not reqs and not mods and not explicit and not defect_case_ids and not rerun_failed:
            if case_plats & plats and (not priority or pri == priority):
                add(case, "平台或优先级筛选", "filter")
                matched = True
        if priority and not reqs and not mods and not plats and not explicit and pri == priority:
            add(case, "优先级筛选", "filter")
            matched = True
        if plats and cid in selected and case_plats and not (case_plats & plats):
            selected.pop(cid, None)
        if priority and cid in selected and pri != priority and selected[cid]["bucket"] != "dependency":
            deferred.append({"case_id": cid, "reason": "优先级未命中"})
            selected.pop(cid, None)

    for cid in list(selected):
        for dep in _deps(cid, by_id):
            dep_case = by_id.get(dep)
            if not dep_case:
                notes.append(f"{cid} 依赖缺失 {dep}")
                continue
            add(dep_case, f"必要前置依赖：{cid}", "dependency")
            if plats:
                dep_plats = set(dep_case.get("applicable_platforms") or (asset.get("metadata") or {}).get("platforms") or [])
                if dep_plats and not (dep_plats & plats):
                    notes.append(f"依赖 {dep} 与目标平台不兼容，仍保留并披露")

    for cid in defect_case_ids or []:
        case = by_id.get(cid)
        if case:
            add(case, "缺陷复测", "defect")
            for dep in _deps(cid, by_id):
                if dep in by_id:
                    add(by_id[dep], f"必要前置依赖：{cid}", "dependency")

    failed_instances = []
    if rerun_failed:
        failed_instances = latest_still_failed(
            reports or [],
            platform=(next(iter(plats)) if len(plats) == 1 else None),
            project_id=(asset.get("metadata") or {}).get("project_id"),
            asset_revision=(asset.get("metadata") or {}).get("asset_revision"),
        )
        for item in failed_instances:
            case = by_id.get(item["case_id"])
            if case:
                add(case, f"最新仍失败：{item['platform']}", "retest")
                selected[item["case_id"]]["instance"] = item

    def sort_key(row):
        bucket_rank = {"direct": 0, "retest": 1, "defect": 2, "related": 3, "dependency": 4, "filter": 5}
        return (bucket_rank.get(row["bucket"], 9), 0 if row.get("risk_level") == "高" else 1, PRIORITY_RANK.get(row.get("priority"), 9), row["case_id"])

    rows = sorted(selected.values(), key=sort_key)
    # dependencies first in execution order
    ordered = []
    seen = set()
    for row in rows:
        for dep in _deps(row["case_id"], by_id):
            if dep in selected and dep not in seen:
                ordered.append(selected[dep])
                seen.add(dep)
        if row["case_id"] not in seen:
            ordered.append(row)
            seen.add(row["case_id"])
    limit_notes = []
    if limit is not None:
        kept = []
        for row in ordered:
            needed = [row["case_id"]] + [d for d in _deps(row["case_id"], by_id) if d in selected]
            if len(set([r["case_id"] for r in kept] + needed)) > int(limit) and row["bucket"] != "dependency":
                deferred.append({"case_id": row["case_id"], "reason": "数量限制无法容纳完整依赖集合"})
                limit_notes.append(row["case_id"])
                continue
            if row["case_id"] not in {r["case_id"] for r in kept}:
                kept.append(row)
        ordered = kept
    uncovered = list(notes) + [f"{cid} 因数量限制未纳入" for cid in limit_notes]
    if reqs:
        covered = set()
        for case in baseline:
            if case_id_of(case) in {r["case_id"] for r in ordered}:
                covered |= set(split_ids(case.get("requirement_ids")))
        for rid in reqs - covered:
            uncovered.append(f"{rid} 未进入本次回归选择")
    return {
        "selected": ordered,
        "deferred": deferred,
        "uncovered_risks": uncovered,
        "selected_count": len(ordered),
        "dependency_count": sum(1 for r in ordered if r["bucket"] == "dependency"),
        "failed_instances": failed_instances,
        "readonly": True,
    }
