#!/usr/bin/env python3
"""Read-only design-asset query. Optional run report filters by result."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tcw.io import load_json_file  # noqa: E402
from tcw.model import case_id_of, get_current_baseline, split_ids, text  # noqa: E402


def natural_key(case_id):
    parts = case_id.split("-")
    key = []
    for part in parts:
        key.append(int(part) if part.isdigit() else part)
    return key


def in_range(case_id, spec):
    if not spec:
        return True
    if ":" in spec:
        start, end = spec.split(":", 1)
        return natural_key(start) <= natural_key(case_id) <= natural_key(end)
    return case_id == spec


def case_view(case, result=None):
    return {
        "case_id": case_id_of(case),
        "case_revision": case.get("case_revision") or 1,
        "module": case.get("module") or case.get("所属模块"),
        "title": case.get("title") or case.get("用例标题"),
        "priority": case.get("priority") or case.get("优先级"),
        "preconditions": case.get("preconditions") or case.get("前置条件"),
        "requirement_ids": case.get("requirement_ids") or [],
        "design_status": case.get("design_status"),
        "lifecycle_status": case.get("lifecycle_status"),
        "applicable_platforms": case.get("applicable_platforms") or [],
        "execution": case.get("execution") or {},
        "required_capabilities": (case.get("execution") or {}).get("required_capabilities") or [],
        "required_environment": (case.get("execution") or {}).get("required_environment"),
        "required_permissions": (case.get("execution") or {}).get("required_permissions") or [],
        "readiness": (case.get("execution") or {}).get("readiness"),
        "steps": case.get("steps") or [],
        "assertions": [step.get("assertions") for step in (case.get("steps") or []) if step.get("assertions")],
        "test_data": case.get("test_data") or {},
        "depends_on": case.get("depends_on") or [],
        "evidence_requirements": case.get("evidence_requirements") or [],
        "cleanup": case.get("cleanup"),
        "cleanup_timing": case.get("cleanup_timing"),
        "original_state": case.get("original_state"),
        "target_state": case.get("target_state"),
        "restore_target": case.get("restore_target"),
        "cleanup_failure_note": case.get("cleanup_failure_note"),
        "risk_level": case.get("risk_level"),
        "result": result,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Read-only case query.")
    parser.add_argument("path")
    parser.add_argument("--project")
    parser.add_argument("--module")
    parser.add_argument("--case-id")
    parser.add_argument("--requirement-id")
    parser.add_argument("--priority")
    parser.add_argument("--specialty")
    parser.add_argument("--risk")
    parser.add_argument("--platform")
    parser.add_argument("--readiness")
    parser.add_argument("--design-status")
    parser.add_argument("--lifecycle")
    parser.add_argument("--change-type")
    parser.add_argument("--keyword")
    parser.add_argument("--include-inactive", action="store_true")
    parser.add_argument("--result")
    parser.add_argument("--run-report")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--batch-size", type=int, default=0)
    parser.add_argument("--batch-index", type=int, default=0)
    parser.add_argument("--mode", choices=["overview", "list", "card", "json"], default="overview")
    args = parser.parse_args(argv)
    path = Path(args.path)
    before = path.read_bytes()
    try:
        asset = load_json_file(path)
        if args.project and text((asset.get("metadata") or {}).get("project_id")) != args.project:
            raise RuntimeError("project_id does not match")
        cases = list(asset.get("cases") or []) if args.include_inactive else get_current_baseline(asset)
        results = {}
        if args.run_report:
            report = load_json_file(Path(args.run_report))
            results = {text(r.get("case_id")): text(r.get("result")) for r in report.get("results") or []}
        rows = []
        for case in cases:
            cid = case_id_of(case)
            if args.module and args.module not in text(case.get("module") or case.get("所属模块")):
                continue
            if args.case_id and not in_range(cid, args.case_id):
                continue
            if args.requirement_id and args.requirement_id not in split_ids(case.get("requirement_ids")):
                continue
            if args.priority and text(case.get("priority") or case.get("优先级")) != args.priority:
                continue
            if args.specialty and args.specialty not in text(case.get("specialty") or case.get("归属专项")):
                continue
            if args.risk and text(case.get("risk_level")) != args.risk:
                continue
            plats = case.get("applicable_platforms") or (asset.get("metadata") or {}).get("platforms") or []
            if args.platform and args.platform not in plats:
                continue
            if args.readiness and text((case.get("execution") or {}).get("readiness")) != args.readiness:
                continue
            if args.design_status and text(case.get("design_status")) != args.design_status:
                continue
            if args.lifecycle and text(case.get("lifecycle_status")) != args.lifecycle:
                continue
            if args.keyword and args.keyword not in json.dumps(case, ensure_ascii=False):
                continue
            if args.change_type:
                hit = any(text(r.get("变更类型")) == args.change_type and cid in {text(r.get("原用例编号")), text(r.get("新用例编号"))} for r in asset.get("change_relations") or [])
                if not hit:
                    continue
            result = results.get(cid)
            if args.result:
                if not args.run_report:
                    raise RuntimeError("--result requires --run-report")
                if result != args.result:
                    continue
            rows.append(case_view(case, result))
        rows.sort(key=lambda r: natural_key(r["case_id"]))
        start = args.offset
        size = args.limit or args.batch_size
        if args.batch_size:
            start = args.batch_index * args.batch_size
        page = rows[start:start + size] if size else rows[start:]
        if path.read_bytes() != before:
            raise RuntimeError("query mutated asset")
        meta = asset.get("metadata") or {}
        if args.mode == "json":
            print(json.dumps({
                "project_id": meta.get("project_id"),
                "asset_revision": meta.get("asset_revision"),
                "target_platform": args.platform or "",
                "count": len(rows),
                "page_count": len(page),
                "offset": start,
                "cases": page,
                "readonly": True,
                "executed": False,
            }, ensure_ascii=False, indent=2))
        elif args.mode == "overview":
            from collections import Counter
            print(f"scope={meta.get('scope') or meta.get('task_mode') or '未提供'}")
            print(f"cases={len(rows)}")
            print("modules=" + json.dumps(dict(Counter(r.get("module") or "未提供" for r in rows)), ensure_ascii=False))
            print("priorities=" + json.dumps(dict(Counter(r.get("priority") or "未提供" for r in rows)), ensure_ascii=False))
            print("readiness=" + json.dumps(dict(Counter((r.get("execution") or {}).get("readiness") or "未提供" for r in rows)), ensure_ascii=False))
            print("clarifications=" + str(len(asset.get("clarifications") or [])))
            print("residual_risks=" + json.dumps(asset.get("residual_risks") or [], ensure_ascii=False))
        elif args.mode == "list":
            for row in page:
                plats = ",".join(row.get("applicable_platforms") or []) or "未提供"
                print(f"{row['case_id']}\t{row['priority']}\t{plats}\t{(row.get('execution') or {}).get('readiness')}\t{row['title']}")
        else:
            for row in page:
                print(f"# {row['case_id']} {row['title']}")
                print(f"module: {row.get('module')}")
                print(f"priority: {row['priority']}")
                print(f"platforms: {','.join(row.get('applicable_platforms') or []) or '未提供'}")
                print(f"readiness: {(row.get('execution') or {}).get('readiness')}")
                print(f"preconditions: {row.get('preconditions')}")
                print(f"test_data: {json.dumps(row.get('test_data') or {}, ensure_ascii=False)}")
                print(f"depends_on: {','.join(row.get('depends_on') or [])}")
                for step in row.get("steps") or []:
                    print(f"{step.get('index')}. {step.get('action')}")
                    print(f"   expected: {step.get('expected')}")
                    if step.get("assertions"):
                        print(f"   assertions: {json.dumps(step.get('assertions'), ensure_ascii=False)}")
                print(f"evidence: {','.join(row.get('evidence_requirements') or [])}")
                print(f"cleanup: {row.get('cleanup')}")
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
