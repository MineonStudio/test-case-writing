#!/usr/bin/env python3
"""Read-only query. Never writes the asset."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tcw.execution import get_instance_status, get_planned_instances, resolve_execution_scope  # noqa: E402
from tcw.io import load_json_file  # noqa: E402
from tcw.model import case_id_of, get_current_baseline, split_ids, text  # noqa: E402


def natural_key(case_id):
    prefix, _, num = case_id.rpartition("-")
    try:
        return (prefix, int(num))
    except ValueError:
        return (case_id, 0)


def in_range(case_id, spec):
    if not spec:
        return True
    if ":" in spec:
        start, end = spec.split(":", 1)
        return natural_key(start) <= natural_key(case_id) <= natural_key(end)
    return case_id == spec


def main(argv=None):
    parser = argparse.ArgumentParser(description="Read-only case/instance query.")
    parser.add_argument("path")
    parser.add_argument("--project")
    parser.add_argument("--version")
    parser.add_argument("--plan-id")
    parser.add_argument("--run-id")
    parser.add_argument("--module")
    parser.add_argument("--case-id")
    parser.add_argument("--requirement-id")
    parser.add_argument("--priority")
    parser.add_argument("--specialty")
    parser.add_argument("--risk")
    parser.add_argument("--platform")
    parser.add_argument("--device")
    parser.add_argument("--environment")
    parser.add_argument("--execution-method")
    parser.add_argument("--result")
    parser.add_argument("--design-status")
    parser.add_argument("--flow-status")
    parser.add_argument("--lifecycle")
    parser.add_argument("--change-type")
    parser.add_argument("--defect-id")
    parser.add_argument("--in-plan", action="store_true")
    parser.add_argument("--keyword")
    parser.add_argument("--baseline-only", action="store_true", default=True)
    parser.add_argument("--include-inactive", action="store_true")
    parser.add_argument("--pending-only", action="store_true")
    parser.add_argument("--batch-size", type=int, default=0)
    parser.add_argument("--batch-index", type=int, default=0)
    parser.add_argument("--mode", choices=["overview", "list", "card"], default="overview")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--history", action="store_true")
    args = parser.parse_args(argv)
    path = Path(args.path)
    before = path.read_bytes()
    try:
        asset = load_json_file(path)
        scope = resolve_execution_scope(
            asset,
            project_id=args.project,
            plan_id=args.plan_id,
            run_id=args.run_id,
            test_version=args.version,
            allow_history=args.history,
        )
        cases = {case_id_of(c): c for c in (asset.get("cases") or [])}
        baseline = {case_id_of(c) for c in get_current_baseline(asset)}
        instances = get_planned_instances(asset, scope)
        rows = []
        for inst in instances:
            case = cases.get(text(inst.get("case_id"))) or {}
            cid = text(inst.get("case_id"))
            if not args.include_inactive and cid not in baseline:
                continue
            if args.module and args.module not in text(case.get("所属模块") or case.get("module")):
                continue
            if args.case_id and not in_range(cid, args.case_id):
                continue
            if args.requirement_id and args.requirement_id not in split_ids(case.get("requirement_ids")):
                continue
            if args.priority and text(case.get("优先级") or case.get("priority")) != args.priority:
                continue
            if args.specialty and args.specialty not in text(case.get("归属专项") or case.get("specialty")):
                continue
            if args.risk and text(case.get("risk_level")) != args.risk:
                continue
            if args.platform and text(inst.get("platform")) != args.platform:
                continue
            if args.device and text(inst.get("device")) != args.device:
                continue
            if args.environment and text(inst.get("environment")) != args.environment:
                continue
            if args.execution_method and text(case.get("执行方式") or case.get("execution_method")) != args.execution_method:
                continue
            status = get_instance_status(asset, inst, scope)
            if args.result and status != args.result:
                continue
            if args.design_status and text(case.get("design_status")) != args.design_status:
                continue
            if args.lifecycle and text(case.get("lifecycle_status")) != args.lifecycle:
                continue
            if args.pending_only and status != "未执行":
                continue
            if args.keyword and args.keyword not in json.dumps(case, ensure_ascii=False):
                continue
            if args.change_type:
                hit = any(
                    text(r.get("变更类型")) == args.change_type and cid in {text(r.get("原用例编号")), text(r.get("新用例编号"))}
                    for r in asset.get("change_relations") or []
                )
                if not hit:
                    continue
            if args.defect_id:
                hit = any(args.defect_id == text(d.get("defect_id")) and cid in split_ids(d.get("case_ids")) for d in asset.get("defects") or [])
                if not hit:
                    continue
            if args.in_plan:
                plan = next((p for p in asset.get("execution_plans") or [] if text(p.get("plan_id")) == text(scope.get("plan_id"))), None)
                if not plan or cid not in (plan.get("selected_case_ids") or []):
                    continue
            flow = ((asset.get("session_context") or {}).get("flow_status") or {}).get(text(inst.get("instance_id")))
            if args.flow_status and flow != args.flow_status:
                continue
            rows.append({"instance_id": inst.get("instance_id"), "case_id": cid, "platform": inst.get("platform"), "result": status, "title": case.get("用例标题") or case.get("title")})
        batch = rows
        if args.batch_size:
            start = args.batch_index * args.batch_size
            batch = rows[start:start + args.batch_size]
        after = path.read_bytes()
        if before != after:
            raise RuntimeError("query mutated asset")
        payload = {"count": len(rows), "batch_count": len(batch), "cases": batch, "marked_executed": False, "scope": scope}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            for row in batch:
                print(f"{row['case_id']}\t{row['platform']}\t{row['result']}\t{row['title']}")
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
