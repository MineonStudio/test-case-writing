#!/usr/bin/env python3
"""Read-only query and batch dispatch for test-case assets."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from asset_lib import (  # noqa: E402
    case_id_of,
    current_baseline_cases,
    exact_ids_in_text,
    load_json_file,
    normalize_asset,
    split_ids,
    text,
)


def _match_range(case_id, spec):
    if not spec:
        return True
    if "-" in spec and spec.count("-") >= 2:
        # PREFIX-001:PREFIX-010 or PREFIX-001-PREFIX-010 unsupported; use start:end
        pass
    if ":" in spec:
        start, end = spec.split(":", 1)
        return start <= case_id <= end
    return case_id == spec or spec in case_id


def filter_cases(asset, args):
    cases = current_baseline_cases(asset) if args.baseline_only else list(asset.get("cases") or [])
    plan_ids = set()
    if args.in_plan:
        for plan in asset.get("execution_plans") or []:
            if not args.plan_id or text(plan.get("plan_id")) == args.plan_id:
                plan_ids.update(split_ids(plan.get("case_ids")))
    latest = {}
    for run in asset.get("execution_runs") or []:
        if text(run.get("record_status") or "有效") == "撤销":
            continue
        latest[text(run.get("case_id"))] = run
    out = []
    for case in cases:
        cid = case_id_of(case)
        if args.project and text(asset.get("metadata", {}).get("project_id")) != args.project:
            continue
        if args.version and text(asset.get("metadata", {}).get("current_test_version")) not in {"", args.version}:
            if args.version != text(asset.get("metadata", {}).get("current_test_version")):
                continue
        if args.module and args.module not in text(case.get("所属模块") or case.get("module")):
            continue
        if args.case_id and not _match_range(cid, args.case_id):
            continue
        if args.requirement_id and args.requirement_id not in split_ids(case.get("requirement_ids")) and args.requirement_id not in exact_ids_in_text(case.get("执行备注")):
            continue
        if args.priority and text(case.get("优先级") or case.get("priority")) != args.priority:
            continue
        if args.specialty and args.specialty not in text(case.get("归属专项") or case.get("specialty")):
            continue
        if args.risk and text(case.get("risk_level")) != args.risk:
            continue
        plats = case.get("applicable_platforms") or asset.get("metadata", {}).get("platforms") or []
        if args.platform and args.platform not in plats and plats:
            continue
        if args.execution_method and text(case.get("执行方式") or case.get("execution_method")) != args.execution_method:
            continue
        result = text((latest.get(cid) or {}).get("result") or case.get("测试结果") or "未执行")
        if args.result and result != args.result:
            continue
        if args.design_status and text(case.get("design_status")) != args.design_status:
            continue
        if args.lifecycle and text(case.get("lifecycle_status")) != args.lifecycle:
            continue
        if args.change_type:
            hit = any(text(r.get("变更类型")) == args.change_type and cid in {text(r.get("原用例编号")), text(r.get("新用例编号"))} for r in asset.get("change_relations") or [])
            if not hit:
                continue
        if args.defect_id:
            hit = any(args.defect_id in split_ids(d.get("defect_id") or d.get("缺陷编号")) or args.defect_id == text(d.get("defect_id")) for d in asset.get("defects") or [] if cid in split_ids(d.get("case_ids")))
            if not hit:
                continue
        if args.in_plan and cid not in plan_ids:
            continue
        if args.keyword:
            blob = json.dumps(case, ensure_ascii=False)
            if args.keyword not in blob:
                continue
        if args.pending_only and result not in {"未执行", ""}:
            continue
        out.append(case)
    return out


def render(cases, mode, batch_index=None):
    if mode == "overview":
        lines = [f"待执行 {len(cases)} 条"]
        for case in cases:
            lines.append(f"- {case_id_of(case)} [{case.get('优先级')}] {case.get('用例标题')}")
        return "\n".join(lines)
    if mode == "list":
        return "\n".join(f"{case_id_of(c)}\t{c.get('优先级')}\t{c.get('用例标题')}" for c in cases)
    # card
    blocks = []
    for i, case in enumerate(cases, start=1):
        prefix = f"批次序号 {i} / 正式编号 {case_id_of(case)}"
        steps = case.get("steps") or []
        step_lines = "\n".join(f"{s.get('index')}. {s.get('action')} => {s.get('expected')}" for s in steps)
        blocks.append(
            f"## {prefix}\n标题: {case.get('用例标题')}\n优先级: {case.get('优先级')}\n执行方式: {case.get('执行方式')}\n前置: {case.get('前置条件')}\n{step_lines}"
        )
    return "\n\n".join(blocks)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Query test cases without modifying assets.")
    parser.add_argument("path")
    parser.add_argument("--project")
    parser.add_argument("--version")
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
    parser.add_argument("--lifecycle")
    parser.add_argument("--change-type")
    parser.add_argument("--defect-id")
    parser.add_argument("--baseline-only", action="store_true", default=True)
    parser.add_argument("--include-inactive", action="store_true")
    parser.add_argument("--in-plan", action="store_true")
    parser.add_argument("--plan-id")
    parser.add_argument("--keyword")
    parser.add_argument("--pending-only", action="store_true")
    parser.add_argument("--batch-size", type=int, default=0)
    parser.add_argument("--batch-index", type=int, default=0)
    parser.add_argument("--mode", choices=["overview", "list", "card"], default="overview")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.include_inactive:
        args.baseline_only = False
    try:
        asset = normalize_asset(load_json_file(Path(args.path)))
        cases = filter_cases(asset, args)
        completed = set()
        ctx = asset.get("session_context") or {}
        completed.update(ctx.get("completed_instance_ids") or [])
        if args.pending_only or args.batch_size:
            cases = [c for c in cases if case_id_of(c) not in completed]
        batch = cases
        if args.batch_size:
            start = args.batch_index * args.batch_size
            batch = cases[start : start + args.batch_size]
        payload = {
            "count": len(cases),
            "batch_count": len(batch),
            "batch_index": args.batch_index,
            "cases": [
                {
                    "temp_index": i,
                    "case_id": case_id_of(c),
                    "title": c.get("用例标题"),
                    "priority": c.get("优先级"),
                    "execution_method": c.get("执行方式"),
                }
                for i, c in enumerate(batch, start=1)
            ],
            "marked_executed": False,
        }
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(render(batch, args.mode))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
