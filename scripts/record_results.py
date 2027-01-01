#!/usr/bin/env python3
"""Structured execution recorder using the shared kernel and safe writes."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tcw.dispatch import dispatch_batch, finish_run, pause_run, resume_run, skip_instance, start_run_session  # noqa: E402
from tcw.execution import ExecutionError, record_execution, undo_execution  # noqa: E402
from tcw.io import AssetError, locked_update  # noqa: E402
from tcw.plans import create_plan, set_plan_status, start_run  # noqa: E402
from tcw.validate import validate_formal_asset  # noqa: E402


def mutate_record(payload):
    def _mut(asset):
        items = payload if isinstance(payload, list) else [payload]
        for item in items:
            record_execution(asset, item)
        meta = asset.setdefault("metadata", {})
        meta["asset_revision"] = int(meta.get("asset_revision") or 1) + 1
        return asset
    return _mut


def main(argv=None):
    parser = argparse.ArgumentParser(description="Record results, plans, and batches.")
    parser.add_argument("path")
    parser.add_argument("--expected-revision", type=int, required=True)
    parser.add_argument("--project-id")
    parser.add_argument("--payload")
    parser.add_argument("--undo")
    parser.add_argument("--undo-operation")
    parser.add_argument("--command", choices=[
        "record", "undo", "start_run", "dispatch_batch", "skip_instance",
        "pause_run", "resume_run", "finish_run", "create_plan",
    ], default="record")
    parser.add_argument("--batch-size", type=int, default=5)
    parser.add_argument("--instance-id")
    parser.add_argument("--plan-name", default="default")
    parser.add_argument("--priority")
    parser.add_argument("--plan-id")
    args = parser.parse_args(argv)
    path = Path(args.path)

    def mutator(asset):
        if args.command == "record":
            payload = json.loads(args.payload or "{}")
            items = payload if isinstance(payload, list) else [payload]
            changed = False
            for item in items:
                _, wrote = record_execution(asset, item)
                changed = changed or wrote
            if changed:
                asset["metadata"]["asset_revision"] = int(asset["metadata"]["asset_revision"]) + 1
            return asset
        if args.command == "undo":
            undo_execution(asset, execution_id=args.undo, operation_id=args.undo_operation)
        elif args.command == "start_run":
            start_run_session(asset)
        elif args.command == "dispatch_batch":
            dispatch_batch(asset, args.batch_size)
        elif args.command == "skip_instance":
            skip_instance(asset, args.instance_id)
        elif args.command == "pause_run":
            pause_run(asset)
        elif args.command == "resume_run":
            resume_run(asset)
        elif args.command == "finish_run":
            finish_run(asset)
        elif args.command == "create_plan":
            create_plan(asset, args.plan_name, priority=args.priority)
        asset["metadata"]["asset_revision"] = int(asset["metadata"]["asset_revision"]) + 1
        return asset

    try:
        saved = locked_update(path, args.expected_revision, mutator, project_id=args.project_id, validate=validate_formal_asset)
        print(json.dumps({"ok": True, "asset_revision": saved["metadata"]["asset_revision"]}, ensure_ascii=False))
        return 0
    except (AssetError, ExecutionError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
