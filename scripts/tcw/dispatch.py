from __future__ import annotations

from .execution import get_instance_status, get_planned_instances, resolve_execution_scope
from .model import next_id, text, utc_now


def start_run_session(asset):
    scope = resolve_execution_scope(asset)
    ctx = asset.setdefault("session_context", {})
    ctx.update(
        {
            "project_id": scope["project_id"],
            "plan_id": scope.get("plan_id"),
            "run_id": scope.get("run_id"),
            "test_version": scope["test_version"],
            "status": "进行中",
            "undispatched_instance_ids": [i["instance_id"] for i in get_planned_instances(asset, scope)],
            "current_batch_id": "",
            "current_batch": {},
        }
    )
    return ctx


def dispatch_batch(asset, batch_size=5):
    scope = resolve_execution_scope(asset)
    ctx = asset.setdefault("session_context", {})
    if not ctx.get("undispatched_instance_ids"):
        start_run_session(asset)
        ctx = asset["session_context"]
    queue = list(ctx.get("undispatched_instance_ids") or [])
    skipped = set(ctx.get("skipped_instance_ids") or [])
    pending = []
    for iid in queue:
        inst = next((i for i in get_planned_instances(asset, scope) if i["instance_id"] == iid), None)
        if not inst:
            continue
        if get_instance_status(asset, inst, scope) == "未执行" and iid not in skipped:
            pending.append(iid)
    if not pending:
        # reclaim skipped instances that are still unexecuted; never loop forever
        reclaim = []
        for iid in list(ctx.get("reclaimable_instance_ids") or []) + list(skipped):
            if iid in reclaim:
                continue
            inst = next((i for i in get_planned_instances(asset, scope) if i["instance_id"] == iid), None)
            if inst and get_instance_status(asset, inst, scope) == "未执行":
                reclaim.append(iid)
        pending = reclaim
        if pending:
            ctx["skipped_instance_ids"] = [iid for iid in skipped if iid not in pending]
            ctx["reclaimable_instance_ids"] = []
    chosen = pending[:batch_size]
    batch_id = next_id("BATCH", [b.get("batch_id") for b in ctx.get("batches") or []])
    mapping = {str(i): iid for i, iid in enumerate(chosen, start=1)}
    batch = {
        "batch_id": batch_id,
        "batch_number": len(ctx.get("batches") or []) + 1,
        "dispatched_instance_ids": chosen,
        "temp_index_map": mapping,
        "feedback": {},
        "skipped": [],
        "status": "已下发",
        "asset_revision": (asset.get("metadata") or {}).get("asset_revision"),
        "created_at": utc_now(),
    }
    ctx["current_batch_id"] = batch_id
    ctx["current_batch"] = batch
    ctx.setdefault("batches", []).append(batch)
    ctx["undispatched_instance_ids"] = [iid for iid in queue if iid not in chosen]
    ctx["flow_status"] = {iid: "已下发" for iid in chosen}
    return batch


def get_current_batch(asset):
    return (asset.get("session_context") or {}).get("current_batch") or {}


def skip_instance(asset, instance_id):
    ctx = asset.setdefault("session_context", {})
    skipped = set(ctx.get("skipped_instance_ids") or [])
    skipped.add(instance_id)
    ctx["skipped_instance_ids"] = sorted(skipped)
    batch = ctx.get("current_batch") or {}
    if instance_id in (batch.get("dispatched_instance_ids") or []):
        batch.setdefault("skipped", []).append(instance_id)
        batch.setdefault("feedback", {})[instance_id] = "暂时跳过"
    # skipped instances can be reclaimed later
    if instance_id not in (ctx.get("undispatched_instance_ids") or []):
        ctx.setdefault("reclaimable_instance_ids", []).append(instance_id)
    return ctx


def pause_run(asset):
    ctx = asset.setdefault("session_context", {})
    ctx["status"] = "暂停"
    return ctx


def resume_run(asset):
    ctx = asset.setdefault("session_context", {})
    ctx["status"] = "进行中"
    return ctx


def finish_run(asset):
    ctx = asset.setdefault("session_context", {})
    ctx["status"] = "已完成"
    return ctx
