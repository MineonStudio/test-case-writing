from __future__ import annotations

from .constants import MAIN_COLUMNS
from .execution import ExecutionError, record_execution, resolve_execution_instance, resolve_execution_scope
from .model import case_id_of, case_platforms, normalize_case_for_export, text


DESIGN_FIELDS = ["所属模块", "用例标题", "优先级", "前置条件", "测试步骤", "执行方式", "期待结果", "归属专项"]


class BackfillError(Exception):
    pass


def _design_diffs(json_case, excel_case):
    left = normalize_case_for_export(json_case)
    diffs = []
    for field in DESIGN_FIELDS:
        a = text(left.get(field)).strip()
        b = text(excel_case.get(field)).strip()
        if b and a and a != b:
            diffs.append({"case_id": case_id_of(json_case), "field": field, "json": a, "excel": b})
    return diffs


def backfill_results(asset, excel_payload, operation_prefix="XLSX"):
    """Apply Excel execution results transactionally. Design fields never overwrite JSON."""
    cases = {case_id_of(c): c for c in asset.get("cases") or []}
    diffs = []
    pending = []
    conflicts = []
    scope = resolve_execution_scope(asset, allow_history=True)
    matrix = excel_payload.get("platform_matrix") or asset.get("platform_matrix") or []

    for row in excel_payload.get("cases") or []:
        cid = text(row.get("用例编号") or row.get("case_id"))
        if cid not in cases:
            conflicts.append({"case_id": cid, "reason": "unknown case"})
            continue
        diffs.extend(_design_diffs(cases[cid], row))
        result = text(row.get("测试结果") or row.get("执行结果") or "未执行")
        if result in {"", "未执行"}:
            continue
        plats = case_platforms(cases[cid], asset)
        platform = text(row.get("平台") or row.get("platform"))
        if not platform:
            if len(plats) == 1:
                platform = plats[0]
            elif len(plats) > 1:
                matrix_rows = [m for m in matrix if text(m.get("用例编号") or m.get("case_id")) == cid]
                if not matrix_rows:
                    conflicts.append({"case_id": cid, "reason": "multi-platform result requires platform matrix"})
                    continue
                for mrow in matrix_rows:
                    pending.append(
                        {
                            "case_id": cid,
                            "platform": text(mrow.get("平台") or mrow.get("platform")),
                            "result": text(mrow.get("执行结果") or result),
                            "actual_result": text(mrow.get("实测信息")),
                            "operation_id": f"{operation_prefix}-{cid}-{text(mrow.get('平台'))}",
                        }
                    )
                continue
        try:
            resolve_execution_instance(asset, cid, platform=platform or None, scope=scope)
        except ExecutionError as exc:
            conflicts.append({"case_id": cid, "reason": str(exc)})
            continue
        pending.append(
            {
                "case_id": cid,
                "platform": platform,
                "result": result,
                "actual_result": text(row.get("执行备注")),
                "operation_id": f"{operation_prefix}-{cid}-{platform or 'default'}",
            }
        )

    if conflicts and not pending:
        raise BackfillError("all rows conflict; asset unchanged: " + conflicts[0]["reason"])

    wrote = 0
    for item in pending:
        if item["result"] not in {"通过", "失败", "阻塞"}:
            continue
        record_execution(asset, item, source="excel-backfill")
        wrote += 1
    if wrote:
        asset["metadata"]["asset_revision"] = int(asset["metadata"]["asset_revision"]) + 1
    return {"wrote": wrote, "diffs": diffs, "conflicts": conflicts, "columns": MAIN_COLUMNS}
