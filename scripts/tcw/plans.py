from __future__ import annotations

from .execution import get_planned_instances, make_instance_id, resolve_execution_scope
from .model import case_id_of, case_platforms, get_current_baseline, next_id, text, utc_now


def create_plan(asset, name, selected_case_ids=None, priority=None, platforms=None, test_version=None):
    meta = asset.setdefault("metadata", {})
    plan_id = next_id("PLAN", [p.get("plan_id") for p in asset.get("execution_plans") or []])
    cases = get_current_baseline(asset)
    if selected_case_ids:
        selected = [c for c in cases if case_id_of(c) in set(selected_case_ids)]
    elif priority:
        selected = [c for c in cases if text(c.get("优先级") or c.get("priority")) == priority]
    else:
        selected = list(cases)
    version = test_version or meta.get("current_test_version")
    run_id = "RUN-001"
    plan = {
        "plan_id": plan_id,
        "project_id": meta.get("project_id"),
        "plan_name": name,
        "test_version": version,
        "run_id": run_id,
        "scope": priority or "custom",
        "selected_case_ids": [case_id_of(c) for c in selected],
        "platforms": platforms or meta.get("platforms") or [],
        "devices": [""],
        "environments": [""],
        "priority_filter": priority or "",
        "created_at": utc_now(),
        "status": "进行中",
        "is_current": True,
        "baseline_revision": meta.get("asset_revision"),
        "runs": [{"run_id": run_id, "status": "进行中", "is_current": True}],
    }
    instances = []
    for case in selected:
        plats = platforms or case_platforms(case, asset) or [""]
        for plat in plats:
            inst = {
                "project_id": plan["project_id"],
                "plan_id": plan_id,
                "run_id": run_id,
                "test_version": version,
                "case_id": case_id_of(case),
                "case_revision": case.get("case_revision") or 1,
                "platform": plat,
                "device": "",
                "environment": "",
                "priority": case.get("优先级") or case.get("priority"),
            }
            inst["instance_id"] = make_instance_id(inst)
            instances.append(inst)
    plan["execution_instance_ids"] = [i["instance_id"] for i in instances]
    for old in asset.get("execution_plans") or []:
        old["is_current"] = False
    asset.setdefault("execution_plans", []).append(plan)
    asset.setdefault("execution_instances", []).extend(instances)
    meta["current_plan_id"] = plan_id
    meta["current_run_id"] = run_id
    meta["current_test_version"] = version
    return plan


def start_run(asset, plan_id, run_id=None):
    plan = next((p for p in asset.get("execution_plans") or [] if text(p.get("plan_id")) == plan_id), None)
    if not plan:
        raise ValueError("plan not found")
    new_run = run_id or next_id("RUN", [r.get("run_id") for r in plan.get("runs") or []])
    for r in plan.get("runs") or []:
        r["is_current"] = False
    plan.setdefault("runs", []).append({"run_id": new_run, "status": "进行中", "is_current": True})
    plan["run_id"] = new_run
    plan["status"] = "进行中"
    # snapshot instances for new run; do not change selected_case_ids
    for iid in list(plan.get("execution_instance_ids") or []):
        old = next((i for i in asset.get("execution_instances") or [] if i.get("instance_id") == iid), None)
        if not old:
            continue
        inst = dict(old)
        inst["run_id"] = new_run
        inst["instance_id"] = make_instance_id(inst)
        asset.setdefault("execution_instances", []).append(inst)
        plan.setdefault("execution_instance_ids", []).append(inst["instance_id"])
    asset["metadata"]["current_plan_id"] = plan_id
    asset["metadata"]["current_run_id"] = new_run
    return plan


def set_plan_status(asset, plan_id, status):
    plan = next((p for p in asset.get("execution_plans") or [] if text(p.get("plan_id")) == plan_id), None)
    if not plan:
        raise ValueError("plan not found")
    plan["status"] = status
    return plan
