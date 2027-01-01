from __future__ import annotations

from .constants import FAILURE_CATEGORIES, RESULTS, RUN_SCHEMA_VERSION
from .model import case_id_of, ratio_or_na, text
from .schema import validate_schema


def validate_run(asset, report, findings):
    def add(level, code, message):
        findings.append({"level": level, "code": code, "message": message, "deterministic": True})

    if not isinstance(report, dict):
        add("ERROR", "SCHEMA", "run report must be object")
        return
    for err in validate_schema(report, kind="run"):
        add("ERROR", "SCHEMA", err)
    meta = asset.get("metadata") or {}
    if text(report.get("project_id")) != text(meta.get("project_id")):
        add("ERROR", "PROJECT", "run project_id does not match design asset")
    if int(report.get("asset_revision") or 0) != int(meta.get("asset_revision") or 0):
        add("ERROR", "REVISION", "run asset_revision does not match design asset")
    platform = text(report.get("platform"))
    if not platform:
        add("ERROR", "PLATFORM", "empty platform is not a wildcard")
    cases = {case_id_of(c): c for c in asset.get("cases") or []}
    selected = {(text(i.get("case_id")), int(i.get("case_revision") or 0)) for i in report.get("selected_cases") or []}
    for item in report.get("selected_cases") or []:
        cid = text(item.get("case_id"))
        case = cases.get(cid)
        if not case:
            add("ERROR", "BAD_REF", f"selected case {cid} missing")
            continue
        if int(item.get("case_revision") or 0) != int(case.get("case_revision") or 1):
            add("ERROR", "REVISION", f"{cid} case_revision mismatch")
        plats = case.get("applicable_platforms") or meta.get("platforms") or []
        if platform and plats and platform not in plats:
            add("ERROR", "PLATFORM", f"{cid} platform {platform} not applicable")
    for row in report.get("results") or []:
        cid = text(row.get("case_id"))
        if text(row.get("result")) not in RESULTS:
            add("ERROR", "ENUM", f"{cid} invalid result")
        if (cid, int(row.get("case_revision") or 0)) not in selected and selected:
            add("ERROR", "BAD_REF", f"result {cid} not in selected_cases")
        cat = text(row.get("failure_category"))
        if text(row.get("result")) == "失败" and cat and cat not in FAILURE_CATEGORIES:
            add("ERROR", "ENUM", f"{cid} invalid failure_category")
        if text(row.get("result")) == "失败" and not cat:
            add("ERROR", "CATEGORY", f"{cid} failed result needs failure_category")


def summarize_run(asset, report):
    selected = report.get("selected_cases") or []
    results = {text(r.get("case_id")): r for r in report.get("results") or []}
    statuses = []
    p0 = []
    pri = {case_id_of(c): text(c.get("priority") or c.get("优先级")) for c in asset.get("cases") or []}
    missing = 0
    categories = {}
    for item in selected:
        cid = text(item.get("case_id"))
        row = results.get(cid)
        status = text((row or {}).get("result") or "未执行")
        if row is None:
            missing += 1
            status = "未执行"
        statuses.append(status)
        if pri.get(cid) == "P0":
            p0.append(status)
        if status == "失败":
            cat = text((row or {}).get("failure_category") or "NEEDS_REVIEW")
            categories[cat] = categories.get(cat, 0) + 1
    total = len(selected)
    passed = statuses.count("通过")
    failed = statuses.count("失败")
    blocked = statuses.count("阻塞")
    complete = missing == 0 and all(s != "未执行" for s in statuses) and total > 0
    return {
        "status": "COMPLETE" if complete else "PARTIAL",
        "应执行实例数": total,
        "通过": passed,
        "失败": failed,
        "阻塞": blocked,
        "未执行": statuses.count("未执行"),
        "实际执行完成率": ratio_or_na(passed + failed, total) if complete or total else "N/A",
        "实际执行通过率": ratio_or_na(passed, passed + failed),
        "计划通过率": ratio_or_na(passed, total) if complete else "N/A",
        "阻塞率": ratio_or_na(blocked, total),
        "P0完成率": ratio_or_na(p0.count("通过") + p0.count("失败"), len(p0)),
        "P0通过率": ratio_or_na(p0.count("通过"), p0.count("通过") + p0.count("失败")),
        "failure_categories": categories,
        "schema_version": RUN_SCHEMA_VERSION,
    }


def latest_still_failed(reports, platform=None, case_ids=None):
    latest = {}
    for report in reports:
        if platform and text(report.get("platform")) != platform:
            continue
        stamp = text(report.get("finished_at") or report.get("started_at") or report.get("run_id"))
        for row in report.get("results") or []:
            if text(row.get("record_status") or "有效") != "有效":
                continue
            cid = text(row.get("case_id"))
            if case_ids and cid not in case_ids:
                continue
            key = (cid, text(report.get("platform")), text(report.get("device")), text(report.get("environment")))
            prev = latest.get(key)
            if prev is None or stamp >= prev[0]:
                latest[key] = (stamp, row, report)
    out = []
    for key, (_, row, report) in latest.items():
        if text(row.get("result")) == "失败":
            out.append({"case_id": key[0], "platform": key[1], "run_id": report.get("run_id"), "result": "失败"})
    return out
