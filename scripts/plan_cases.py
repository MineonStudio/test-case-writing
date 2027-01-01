#!/usr/bin/env python3
"""Execution plan CLI: list, show, switch, create, and change run status."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tcw.io import AssetError, load_json_file, locked_update  # noqa: E402
from tcw.plans import create_plan, list_plans, set_plan_status, start_run, switch_plan  # noqa: E402
from tcw.validate import validate_formal_asset  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description="Manage execution plans.")
    parser.add_argument("path")
    parser.add_argument("--command", choices=["list", "show", "switch", "create", "start_run", "pause", "resume", "finish"], required=True)
    parser.add_argument("--plan-id")
    parser.add_argument("--plan-name", default="plan")
    parser.add_argument("--priority")
    parser.add_argument("--module")
    parser.add_argument("--platform")
    parser.add_argument("--specialty")
    parser.add_argument("--from-failed", action="store_true")
    parser.add_argument("--defect-id")
    parser.add_argument("--change-type")
    parser.add_argument("--expected-revision", type=int)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    path = Path(args.path)
    try:
        if args.command in {"list", "show"}:
            before = path.read_bytes()
            asset = load_json_file(path)
            plans = list_plans(asset)
            if args.command == "show":
                plans = [p for p in plans if p.get("plan_id") == args.plan_id]
            if path.read_bytes() != before:
                raise RuntimeError("plan query mutated asset")
            print(json.dumps({"plans": plans}, ensure_ascii=False, indent=2))
            return 0
        if args.expected_revision is None:
            raise AssetError("expected_revision is required for plan writes")

        def mutator(asset):
            if args.command == "create":
                create_plan(
                    asset,
                    args.plan_name,
                    priority=args.priority,
                    platforms=[args.platform] if args.platform else None,
                    module=args.module,
                    specialty=args.specialty,
                    from_failed=args.from_failed,
                    defect_id=args.defect_id,
                    change_type=args.change_type,
                )
            elif args.command == "switch":
                switch_plan(asset, args.plan_id)
            elif args.command == "start_run":
                start_run(asset, args.plan_id)
            elif args.command == "pause":
                set_plan_status(asset, args.plan_id, "暂停")
            elif args.command == "resume":
                set_plan_status(asset, args.plan_id, "进行中")
            elif args.command == "finish":
                set_plan_status(asset, args.plan_id, "已完成")
            asset["metadata"]["asset_revision"] = int(asset["metadata"]["asset_revision"]) + 1
            return asset

        saved = locked_update(path, args.expected_revision, mutator, validate=validate_formal_asset)
        print(json.dumps({"ok": True, "asset_revision": saved["metadata"]["asset_revision"], "current_plan_id": saved["metadata"].get("current_plan_id")}, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
