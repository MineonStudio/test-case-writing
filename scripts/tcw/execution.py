from __future__ import annotations

from .constants import FLOW_STATUSES, RESULTS
from .model import case_id_of, case_platforms, get_current_baseline, next_id, ratio_or_na, text, utc_now


class ExecutionError(Exception):
    pass


def instance_key(inst):
    return (
        text(inst.get("project_id")),
        text(inst.get("plan_id")),
        text(inst.get("run_id")),
        text(inst.get("test_version")),
        text(inst.get("case_id")),
        text(inst.get("platform")),
        text(inst.get("device")),
        text(inst.get("environment")),
    )


def make_instance_id(inst):
    parts = [
        text(inst.get("plan_id") or "PLAN"),
        text(inst.get("run_id") or "RUN"),
        text(inst.get("case_id")),
        text(inst.get("platform") or "NA"),
        text(inst.get("device") or "DEV"),
        text(inst.get("environment") or "ENV"),
    ]
    return "INST-" + "-".join(parts)


def resolve_execution_scope(asset, project_id=None, plan_id=None, run_id=None, test_version=None, allow_history=False):
    meta = asset.get("metadata") or {}
    plans = asset.get("execution_plans") or []
    current_plans = [p for p in plans if text(p.get("status")) in {"进行中", "active", "当前", ""} or p.get("is_current")]
    scope = {
        "project_id": project_id or meta.get("project_id"),
        "plan_id": plan_id or meta.get("current_plan_id"),
        "run_id": run_id or meta.get("current_run_id"),
        "test_version": test_version or meta.get("current_test_version"),
    }
    if project_id and meta.get("project_id") and project_id != meta.get("project_id"):
        if not allow_history:
            raise ExecutionError("project_id does not match current asset")
    if not scope["plan_id"]:
        currents = [p for p in plans if p.get("is_current")]
        if len(currents) > 1 and not allow_history:
            raise ExecutionError("multiple current plans; specify plan_id")
        if len(currents) == 1:
            scope["plan_id"] = currents[0].get("plan_id")
            scope["run_id"] = scope["run_id"] or currents[0].get("run_id")
            scope["test_version"] = scope["test_version"] or currents[0].get("test_version")
    if not scope["run_id"]:
        plan = next((p for p in plans if text(p.get("plan_id")) == text(scope["plan_id"])), None)
        if plan:
            runs = plan.get("runs") or []
            current_runs = [r for r in runs if r.get("is_current") or text(r.get("status")) in {"进行中", "active"}]
            if len(current_runs) > 1 and not allow_history:
                raise ExecutionError("multiple current runs; specify run_id")
            if len(current_runs) == 1:
                scope["run_id"] = current_runs[0].get("run_id")
            elif plan.get("run_id"):
                scope["run_id"] = plan.get("run_id")
    if not scope["test_version"]:
        raise ExecutionError("test_version is required; empty version is not a wildcard")
    return scope


def get_planned_instances(asset, scope=None):
    scope = scope or resolve_execution_scope(asset)
    stored = asset.get("execution_instances") or []
    if stored:
        out = []
        for inst in stored:
            if text(inst.get("project_id") or scope["project_id"]) != text(scope["project_id"]):
                continue
            if scope.get("plan_id") and text(inst.get("plan_id")) != text(scope["plan_id"]):
                continue
            if scope.get("run_id") and text(inst.get("run_id")) != text(scope["run_id"]):
                continue
            if text(inst.get("test_version")) != text(scope["test_version"]):
                continue
            out.append(inst)
        return out
    # derive from current plan snapshot or baseline
    plan = None
    if scope.get("plan_id"):
        plan = next((p for p in asset.get("execution_plans") or [] if text(p.get("plan_id")) == text(scope["plan_id"])), None)
    cases = get_current_baseline(asset)
    if plan and plan.get("selected_case_ids"):
        selected = set(plan.get("selected_case_ids") or [])
        cases = [c for c in cases if case_id_of(c) in selected]
    instances = []
    for case in cases:
        plats = case_platforms(case, asset)
        if not plats:
            plats = [""]
        devices = (plan or {}).get("devices") or [""]
        envs = (plan or {}).get("environments") or [""]
        for plat in plats:
            for device in devices:
                for env in envs:
                    inst = {
                        "project_id": scope["project_id"],
                        "plan_id": scope.get("plan_id") or "",
                        "run_id": scope.get("run_id") or "",
                        "test_version": scope["test_version"],
                        "case_id": case_id_of(case),
                        "case_revision": case.get("case_revision") or 1,
                        "platform": plat,
                        "device": device,
                        "environment": env,
                        "priority": case.get("优先级") or case.get("priority"),
                    }
                    inst["instance_id"] = make_instance_id(inst)
                    instances.append(inst)
    return instances


def _event_sort_key(run):
    return (text(run.get("executed_at")), text(run.get("execution_id")))


def get_effective_execution_results(asset, scope=None):
    scope = scope or resolve_execution_scope(asset)
    latest = {}
    history = []
    for run in asset.get("execution_runs") or []:
        status = text(run.get("record_status") or "有效")
        if status in {"撤销", "已更正"}:
            continue
        if text(run.get("project_id") or scope["project_id"]) != text(scope["project_id"]):
            continue
        if scope.get("plan_id") and text(run.get("plan_id")) and text(run.get("plan_id")) != text(scope["plan_id"]):
            continue
        if scope.get("run_id") and text(run.get("run_id")) != text(scope["run_id"]):
            continue
        if text(run.get("test_version") or run.get("version")) != text(scope["test_version"]):
            continue
        history.append(run)
        iid = text(run.get("instance_id"))
        if not iid:
            iid = make_instance_id(run)
        prev = latest.get(iid)
        if prev is None or _event_sort_key(run) >= _event_sort_key(prev):
            latest[iid] = run
    return latest, history


def get_instance_status(asset, instance, scope=None):
    latest, _ = get_effective_execution_results(asset, scope)
    rec = latest.get(text(instance.get("instance_id")))
    if not rec:
        return "未执行"
    return text(rec.get("result") or "未执行")


def get_pending_instances(asset, scope=None):
    scope = scope or resolve_execution_scope(asset)
    pending = []
    ctx = asset.get("session_context") or {}
    skipped = set(ctx.get("skipped_instance_ids") or [])
    for inst in get_planned_instances(asset, scope):
        status = get_instance_status(asset, inst, scope)
        if status == "未执行" and text(inst.get("instance_id")) not in skipped:
            pending.append(inst)
    return pending


def resolve_execution_instance(asset, case_id, platform=None, device=None, environment=None, scope=None):
    scope = scope or resolve_execution_scope(asset)
    case = next((c for c in asset.get("cases") or [] if case_id_of(c) == case_id), None)
    if not case:
        raise ExecutionError(f"unknown case_id {case_id}")
    plats = case_platforms(case, asset)
    specified = text(platform)
    ctx_platform = text((asset.get("session_context") or {}).get("platform"))
    if not specified:
        if len(plats) > 1:
            if ctx_platform and ctx_platform in plats:
                specified = ctx_platform
            else:
                raise ExecutionError("platform is required when a case applies to multiple platforms")
        elif len(plats) == 1:
            specified = plats[0]
        else:
            specified = ""
    if plats and specified and specified not in plats:
        raise ExecutionError(f"platform {specified} is not applicable to {case_id}")
    candidates = []
    for inst in get_planned_instances(asset, scope):
        if text(inst.get("case_id")) != case_id:
            continue
        if specified and text(inst.get("platform")) != specified:
            continue
        if device and text(inst.get("device")) != text(device):
            continue
        if environment and text(inst.get("environment")) != text(environment):
            continue
        candidates.append(inst)
    if not candidates:
        # synthesize a single instance in current scope
        inst = {
            "project_id": scope["project_id"],
            "plan_id": scope.get("plan_id") or "",
            "run_id": scope.get("run_id") or "",
            "test_version": scope["test_version"],
            "case_id": case_id,
            "case_revision": case.get("case_revision") or 1,
            "platform": specified,
            "device": text(device),
            "environment": text(environment),
        }
        inst["instance_id"] = make_instance_id(inst)
        return inst
    if len(candidates) > 1 and (not device or not environment):
        # if multiple devices/envs remain, require clarification
        uniq = {(text(c.get("device")), text(c.get("environment"))) for c in candidates}
        if len(uniq) > 1:
            raise ExecutionError("multiple candidate instances; specify device and environment")
    return candidates[0]


def validate_execution_context(asset, item, scope=None):
    scope = scope or resolve_execution_scope(
        asset,
        project_id=item.get("project_id"),
        plan_id=item.get("plan_id"),
        run_id=item.get("run_id"),
        test_version=item.get("test_version") or item.get("version"),
    )
    if item.get("project_id") and item.get("project_id") != scope["project_id"]:
        raise ExecutionError("project_id mismatch")
    return scope


def record_execution(asset, item, source="script"):
    scope = validate_execution_context(asset, item)
    case_id = text(item.get("case_id"))
    batch_id = text(item.get("batch_id") or (asset.get("session_context") or {}).get("current_batch_id"))
    if item.get("temp_index") is not None and not case_id:
        batch = (asset.get("session_context") or {}).get("current_batch") or {}
        if text(batch.get("batch_id")) != batch_id:
            raise ExecutionError("temp_index is only valid for the current batch_id")
        mapping = batch.get("temp_index_map") or {}
        iid = mapping.get(str(item["temp_index"]))
        if not iid:
            raise ExecutionError("temp_index not in current batch")
        inst = next((i for i in get_planned_instances(asset, scope) if text(i.get("instance_id")) == iid), None)
        if not inst:
            raise ExecutionError("batch instance missing")
        case_id = inst["case_id"]
        item = dict(item)
        item["case_id"] = case_id
        item.setdefault("platform", inst.get("platform"))
        item.setdefault("device", inst.get("device"))
        item.setdefault("environment", inst.get("environment"))
    result = text(item.get("result"))
    if result not in RESULTS:
        raise ExecutionError(f"invalid result {result}")
    inst = resolve_execution_instance(
        asset,
        case_id,
        platform=item.get("platform"),
        device=item.get("device"),
        environment=item.get("environment"),
        scope=scope,
    )
    op_id = text(item.get("operation_id") or item.get("request_id"))
    if not op_id:
        raise ExecutionError("operation_id/request_id is required")
    for run in asset.get("execution_runs") or []:
        if text(run.get("operation_id")) == op_id:
            same = (
                text(run.get("instance_id")) == text(inst.get("instance_id"))
                and text(run.get("result")) == result
                and text(run.get("actual_result")) == text(item.get("actual_result"))
            )
            if same:
                return run, False
            raise ExecutionError("operation_id conflict: same id with different content")
    if item.get("correct_of"):
        old = next((r for r in asset.get("execution_runs") or [] if text(r.get("execution_id")) == text(item.get("correct_of"))), None)
        if not old:
            raise ExecutionError("correct_of not found")
        for field in ("instance_id", "project_id", "plan_id", "run_id", "test_version", "platform", "device", "environment"):
            left = text(old.get(field) or (inst.get(field) if field != "instance_id" else old.get("instance_id")))
            right = text(inst.get(field) if field != "test_version" else scope["test_version"])
            if field == "instance_id":
                right = text(inst.get("instance_id"))
            if field == "project_id":
                right = text(scope["project_id"])
            if field == "plan_id":
                right = text(scope.get("plan_id"))
            if field == "run_id":
                right = text(scope.get("run_id"))
            if field == "test_version":
                right = text(scope["test_version"])
            if text(old.get(field)) and right and text(old.get(field)) != right:
                raise ExecutionError(f"correction cannot cross {field}")
        old["record_status"] = "已更正"
    execution_id = next_id("EXE", [r.get("execution_id") for r in asset.get("execution_runs") or []])
    record = {
        "execution_id": execution_id,
        "instance_id": inst["instance_id"],
        "operation_id": op_id,
        "project_id": scope["project_id"],
        "plan_id": scope.get("plan_id") or "",
        "run_id": scope.get("run_id") or "",
        "case_id": case_id,
        "case_revision": inst.get("case_revision") or 1,
        "test_version": scope["test_version"],
        "platform": inst.get("platform") or "",
        "device": inst.get("device") or "",
        "environment": inst.get("environment") or "",
        "result": result,
        "actual_result": text(item.get("actual_result")),
        "evidence": item.get("evidence") or [],
        "defect_ids": item.get("defect_ids") or [],
        "executed_at": item.get("executed_at") or utc_now(),
        "source": source,
        "record_status": "有效",
        "correct_of": item.get("correct_of") or "",
        "flow_status": item.get("flow_status") or ("已完成" if result in {"通过", "失败", "阻塞"} else "等待反馈"),
    }
    if record["flow_status"] not in FLOW_STATUSES:
        raise ExecutionError("invalid flow_status")
    asset.setdefault("execution_runs", []).append(record)
    _refresh_completed(asset, scope)
    return record, True


def undo_execution(asset, execution_id=None, operation_id=None):
    targets = []
    for run in asset.get("execution_runs") or []:
        if execution_id and text(run.get("execution_id")) == execution_id:
            targets.append(run)
        if operation_id and text(run.get("operation_id")) == operation_id:
            targets.append(run)
    if not targets:
        raise ExecutionError("nothing to undo")
    for run in targets:
        run["record_status"] = "撤销"
        run["voided_at"] = utc_now()
        if run.get("correct_of"):
            prev = next((r for r in asset["execution_runs"] if text(r.get("execution_id")) == text(run.get("correct_of"))), None)
            if prev and text(prev.get("record_status")) == "已更正":
                prev["record_status"] = "有效"
    scope = resolve_execution_scope(asset)
    _refresh_completed(asset, scope)
    return targets


def _refresh_completed(asset, scope):
    latest, _ = get_effective_execution_results(asset, scope)
    completed = []
    for inst in get_planned_instances(asset, scope):
        rec = latest.get(text(inst.get("instance_id")))
        if rec and text(rec.get("result")) in {"通过", "失败", "阻塞"}:
            completed.append(inst["instance_id"])
    ctx = asset.setdefault("session_context", {})
    ctx["completed_instance_ids"] = completed
    ctx["asset_revision"] = (asset.get("metadata") or {}).get("asset_revision")


def recompute_execution_statistics(asset, scope=None):
    scope = scope or resolve_execution_scope(asset)
    instances = get_planned_instances(asset, scope)
    latest, history = get_effective_execution_results(asset, scope)
    results = []
    p0_results = []
    case_pri = {case_id_of(c): text(c.get("优先级") or c.get("priority")) for c in asset.get("cases") or []}
    for inst in instances:
        status = get_instance_status(asset, inst, scope)
        results.append(status)
        if case_pri.get(text(inst.get("case_id"))) == "P0":
            p0_results.append(status)
    total = len(results)
    passed = results.count("通过")
    failed = results.count("失败")
    blocked = results.count("阻塞")
    pending = results.count("未执行")
    p0_total = len(p0_results)
    p0_done = p0_results.count("通过") + p0_results.count("失败")
    history_fail = sum(1 for r in history if text(r.get("result")) == "失败")
    overall = "通过"
    if any(s in {"失败", "阻塞", "未执行"} for s in results) or not results:
        overall = "未通过"
    return {
        "scope": scope,
        "应执行实例总数": total,
        "通过": passed,
        "失败": failed,
        "阻塞": blocked,
        "未执行": pending,
        "实际执行完成率": ratio_or_na(passed + failed, total),
        "实际执行通过率": ratio_or_na(passed, passed + failed),
        "计划通过率": ratio_or_na(passed, total),
        "阻塞率": ratio_or_na(blocked, total),
        "P0应执行实例总数": p0_total,
        "P0完成率": ratio_or_na(p0_done, p0_total),
        "P0通过率": ratio_or_na(p0_results.count("通过"), p0_done),
        "历史总执行次数": len(history),
        "历史失败次数": history_fail,
        "整体结论": overall,
        "资产用例总数": len(asset.get("cases") or []),
        "当前有效用例数": len(get_current_baseline(asset)),
        "计划用例数": len({text(i.get("case_id")) for i in instances}),
    }
