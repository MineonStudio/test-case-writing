from __future__ import annotations

import copy

from .execution import get_effective_execution_results, get_planned_instances, recompute_execution_statistics, resolve_execution_scope
from .model import case_id_of, normalize_case_for_export, text
from .validate import compute_coverage


def prepare_export_asset(data):
    """Rebuild export rows from the shared kernel. Never trust stale legacy_result/stats."""
    asset = copy.deepcopy(data) if isinstance(data, dict) else {"cases": data}
    try:
        scope = resolve_execution_scope(asset, allow_history=True)
        latest, _ = get_effective_execution_results(asset, scope)
        instances = get_planned_instances(asset, scope)
    except Exception:
        scope = None
        latest, instances = {}, []

    by_case = {}
    platform_rows = []
    for inst in instances:
        rec = latest.get(text(inst.get("instance_id")))
        result = text((rec or {}).get("result") or "未执行")
        cid = text(inst.get("case_id"))
        by_case.setdefault(cid, []).append(result)
        platform_rows.append(
            {
                "用例编号": cid,
                "平台": text(inst.get("platform")),
                "系统版本": "",
                "设备型号": text(inst.get("device")),
                "应用版本": text(inst.get("test_version")),
                "执行结果": result,
                "实测信息": text((rec or {}).get("actual_result")),
                "缺陷编号": ",".join((rec or {}).get("defect_ids") or []),
                "证据位置": ",".join((rec or {}).get("evidence") or []) if isinstance((rec or {}).get("evidence"), list) else text((rec or {}).get("evidence")),
            }
        )

    cases = []
    for case in asset.get("cases") or []:
        item = normalize_case_for_export(case)
        cid = case_id_of(item)
        results = by_case.get(cid) or []
        if results:
            if all(r == "通过" for r in results):
                item["测试结果"] = "通过"
            elif any(r == "失败" for r in results):
                item["测试结果"] = "失败"
            elif any(r == "阻塞" for r in results):
                item["测试结果"] = "阻塞"
            else:
                item["测试结果"] = "未执行"
        else:
            item["测试结果"] = text(item.get("测试结果") or "未执行")
        cases.append(item)
    asset["cases"] = cases

    stats = dict(compute_coverage(asset))
    if scope:
        try:
            stats.update(recompute_execution_statistics(asset, scope))
        except Exception:
            pass
    meta = asset.get("metadata") or {}
    stats["用例总数"] = len(cases)
    stats["schema_version"] = asset.get("schema_version") or "3.1.0"
    stats["project_id"] = meta.get("project_id") or ""
    stats["asset_revision"] = meta.get("asset_revision") or 1
    stats["current_test_version"] = meta.get("current_test_version") or ""
    asset["stats"] = stats
    if platform_rows:
        asset["platform_matrix"] = platform_rows
    return asset
