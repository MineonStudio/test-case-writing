from __future__ import annotations

from datetime import datetime

from .constants import FAILURE_CATEGORIES, RESULTS, RUN_SCHEMA_VERSION
from .model import case_id_of, ratio_or_na, text
from .schema import validate_schema


def _parse_time(value):
    raw = text(value).strip()
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


def _run_order(report):
    stamp = _parse_time(report.get("finished_at")) or _parse_time(report.get("started_at"))
    run_id = text(report.get("run_id"))
    num = None
    tail = run_id.split("-")[-1]
    if tail.isdigit():
        num = int(tail)
    return (stamp is not None, stamp.timestamp() if stamp else 0, num if num is not None else -1, run_id)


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
    if not text(report.get("test_version")):
        add("ERROR", "VERSION", "test_version is required")
    platform = text(report.get("platform"))
    if not platform:
        add("ERROR", "PLATFORM", "empty platform is not a wildcard")
    cases = {case_id_of(c): c for c in asset.get("cases") or []}
    selected_rows = report.get("selected_cases") or []
    selected = []
    seen_sel = set()
    for item in selected_rows:
        key = (text(item.get("case_id")), int(item.get("case_revision") or 0))
        if key in seen_sel:
            add("ERROR", "DUP_ID", f"duplicate selected case {key[0]}")
        seen_sel.add(key)
        selected.append(key)
        cid = key[0]
        case = cases.get(cid)
        if not case:
            add("ERROR", "BAD_REF", f"selected case {cid} missing")
            continue
        if key[1] != int(case.get("case_revision") or 1):
            add("ERROR", "REVISION", f"{cid} case_revision mismatch")
        plats = case.get("applicable_platforms") or meta.get("platforms") or []
        if platform and plats and platform not in plats:
            add("ERROR", "PLATFORM", f"{cid} platform {platform} not applicable")
    if not selected_rows and (report.get("results") or []):
        add("ERROR", "SCOPE", "empty selected_cases cannot carry results")
    seen_res = set()
    for row in report.get("results") or []:
        cid = text(row.get("case_id"))
        key = (cid, int(row.get("case_revision") or 0))
        if key in seen_res and text(row.get("record_status") or "有效") == "有效":
            add("ERROR", "DUP_ID", f"duplicate effective result {cid}")
        seen_res.add(key)
        if text(row.get("result")) not in RESULTS:
            add("ERROR", "ENUM", f"{cid} invalid result")
        if selected and key not in set(selected):
            add("ERROR", "BAD_REF", f"result {cid} not in selected_cases")
        if cid not in cases:
            add("ERROR", "BAD_REF", f"result references missing {cid}")
        cat = text(row.get("failure_category"))
        if text(row.get("result")) == "失败" and cat and cat not in FAILURE_CATEGORIES:
            add("ERROR", "ENUM", f"{cid} invalid failure_category")
        if text(row.get("result")) == "失败" and not cat:
            add("ERROR", "CATEGORY", f"{cid} failed result needs failure_category")


def effective_results(report):
    chosen = {}
    for row in report.get("results") or []:
        if text(row.get("record_status") or "有效") != "有效":
            continue
        cid = text(row.get("case_id"))
        chosen[cid] = row
    return chosen


def summarize_run(asset, report):
    selected = report.get("selected_cases") or []
    results = effective_results(report)
    statuses = []
    p0 = []
    pri = {case_id_of(c): text(c.get("priority") or c.get("优先级")) for c in asset.get("cases") or []}
    missing = 0
    categories = {}
    p0_failed = []
    p0_incomplete = []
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
                p0_failed.append(cid)
            if status in {"未执行", "阻塞"}:
                p0_incomplete.append(cid)
        if status == "失败":
            cat = text((row or {}).get("failure_category") or "NEEDS_REVIEW")
            categories[cat] = categories.get(cat, 0) + 1
    total = len(selected)
    passed = statuses.count("通过")
    failed = statuses.count("失败")
    blocked = statuses.count("阻塞")
    pending = statuses.count("未执行")
    complete = bool(selected) and missing == 0 and pending == 0
    return {
        "status": "COMPLETE" if complete else "PARTIAL",
        "设计资产用例总数": len(asset.get("cases") or []),
        "本轮选择用例数": total,
        "应执行实例数": total,
        "通过": passed,
        "失败": failed,
        "阻塞": blocked,
        "未执行": pending,
        "实际执行完成率": ratio_or_na(passed + failed, total),
        "实际执行通过率": ratio_or_na(passed, passed + failed),
        "计划通过率": ratio_or_na(passed, total),
        "阻塞率": ratio_or_na(blocked, total),
        "P0应执行数": len(p0),
        "P0完成率": ratio_or_na(p0.count("通过") + p0.count("失败"), len(p0)),
        "P0通过率": ratio_or_na(p0.count("通过"), p0.count("通过") + p0.count("失败")),
        "P0失败项": p0_failed,
        "P0未完成项": p0_incomplete,
        "failure_categories": categories,
        "清单完整": bool(selected),
        "结果记录缺失": missing,
        "schema_version": RUN_SCHEMA_VERSION,
    }


def comparable_key(report, row):
    return (
        text(report.get("project_id")),
        text(report.get("test_version")),
        int(report.get("asset_revision") or 0),
        text(row.get("case_id")),
        int(row.get("case_revision") or 0),
        text(report.get("platform")),
        text(report.get("device")),
        text(report.get("environment")),
    )


def latest_still_failed(reports, platform=None, case_ids=None, test_version=None, asset_revision=None, project_id=None):
    latest = {}
    ambiguous = []
    for report in reports:
        if platform and text(report.get("platform")) != platform:
            continue
        if test_version and text(report.get("test_version")) != test_version:
            continue
        if asset_revision is not None and int(report.get("asset_revision") or 0) != int(asset_revision):
            continue
        if project_id and text(report.get("project_id")) != project_id:
            continue
        order = _run_order(report)
        if not order[0] and order[2] < 0:
            ambiguous.append(text(report.get("run_id")))
            continue
        for row in report.get("results") or []:
            if text(row.get("record_status") or "有效") != "有效":
                continue
            cid = text(row.get("case_id"))
            if case_ids and cid not in case_ids:
                continue
            key = comparable_key(report, row)
            prev = latest.get(key)
            if prev is None or order > prev[0]:
                latest[key] = (order, row, report)
            elif order == prev[0] and text(prev[1].get("result")) != text(row.get("result")):
                ambiguous.append(cid)
    out = []
    for key, (_, row, report) in latest.items():
        if text(row.get("result")) == "失败":
            out.append({
                "case_id": key[3],
                "case_revision": key[4],
                "platform": key[5],
                "device": key[6],
                "environment": key[7],
                "run_id": report.get("run_id"),
                "test_version": key[1],
                "result": "失败",
            })
    return out
