#!/usr/bin/env python3
"""Deterministic execution-result recorder. NL understanding stays with the AI."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from asset_lib import (  # noqa: E402
    FLOW_STATUSES,
    RESULTS,
    atomic_write_json,
    case_id_of,
    load_json_file,
    normalize_asset,
    text,
    utc_now,
)


def next_id(prefix, existing):
    nums = []
    for item in existing:
        raw = text(item)
        if raw.startswith(prefix + "-"):
            try:
                nums.append(int(raw.split("-")[-1]))
            except ValueError:
                pass
    return f"{prefix}-{(max(nums) + 1) if nums else 1:03d}"


def find_run(asset, execution_id):
    for run in asset.get("execution_runs") or []:
        if text(run.get("execution_id")) == execution_id:
            return run
    return None


def record_one(asset, item, source="script"):
    case_id = text(item.get("case_id"))
    if item.get("temp_index") and not case_id:
        batch = (asset.get("session_context") or {}).get("current_batch") or []
        idx = int(item["temp_index"])
        match = next((b for b in batch if int(b.get("temp_index")) == idx), None)
        if not match:
            raise ValueError(f"temp_index {idx} is not in current batch")
        case_id = match["case_id"]
    cases = {case_id_of(c): c for c in asset.get("cases") or []}
    if case_id not in cases:
        raise ValueError(f"unknown case_id {case_id}")
    result = text(item.get("result"))
    if result not in RESULTS:
        raise ValueError(f"invalid result {result}")
    platform = text(item.get("platform"))
    platforms = cases[case_id].get("applicable_platforms") or asset.get("metadata", {}).get("platforms") or []
    if item.get("batch_platforms") and not platform:
        raise ValueError("platform is required for multi-platform batch updates")
    if platform and platforms and platform not in platforms:
        raise ValueError(f"platform {platform} not applicable to {case_id}")

    # idempotency: same case/platform/run/result/actual without correction flag
    run_id = text(item.get("run_id") or (asset.get("session_context") or {}).get("run_id") or "RUN-001")
    for run in asset.get("execution_runs") or []:
        if (
            text(run.get("record_status") or "有效") == "有效"
            and text(run.get("case_id")) == case_id
            and text(run.get("platform")) == platform
            and text(run.get("run_id")) == run_id
            and text(run.get("result")) == result
            and text(run.get("actual_result")) == text(item.get("actual_result"))
            and not item.get("correct_of")
        ):
            return run

    execution_id = next_id("EXE", [r.get("execution_id") for r in asset.get("execution_runs") or []])
    record = {
        "execution_id": execution_id,
        "run_id": run_id,
        "case_id": case_id,
        "case_revision": cases[case_id].get("case_revision") or 1,
        "version": text(item.get("version") or asset.get("metadata", {}).get("current_test_version")),
        "platform": platform,
        "environment": text(item.get("environment")),
        "device": text(item.get("device")),
        "result": result,
        "actual_result": text(item.get("actual_result")),
        "defect_ids": item.get("defect_ids") or [],
        "evidence": item.get("evidence") or [],
        "executed_at": utc_now(),
        "source": source,
        "record_status": "有效",
        "correct_of": item.get("correct_of") or "",
        "flow_status": item.get("flow_status") or ("已完成" if result in {"通过", "失败", "阻塞"} else "等待反馈"),
    }
    if record["flow_status"] not in FLOW_STATUSES:
        raise ValueError("invalid flow_status")
    asset.setdefault("execution_runs", []).append(record)
    ctx = asset.setdefault("session_context", {})
    completed = set(ctx.get("completed_instance_ids") or [])
    if result in {"通过", "失败", "阻塞"}:
        completed.add(case_id if not platform else f"{case_id}@{platform}")
    ctx["completed_instance_ids"] = sorted(completed)
    ctx["last_success_execution_id"] = execution_id
    ctx["asset_revision"] = asset.get("metadata", {}).get("asset_revision")
    return record


def apply_flow(asset, case_id, flow_status):
    if flow_status not in FLOW_STATUSES:
        raise ValueError("invalid flow_status")
    ctx = asset.setdefault("session_context", {})
    flows = ctx.setdefault("flow_status", {})
    flows[case_id] = flow_status
    if flow_status == "暂时跳过":
        skipped = set(ctx.get("skipped_case_ids") or [])
        skipped.add(case_id)
        ctx["skipped_case_ids"] = sorted(skipped)


def save_asset(path: Path, asset, expected_revision):
    current = int(asset.get("metadata", {}).get("asset_revision") or 1)
    if expected_revision is not None and int(expected_revision) != current:
        raise RuntimeError(f"asset_revision conflict: expected {expected_revision}, actual {current}")
    asset["metadata"]["asset_revision"] = current + 1
    asset["metadata"]["updated_at"] = utc_now()
    if asset.get("session_context") is not None:
        asset["session_context"]["asset_revision"] = asset["metadata"]["asset_revision"]
    return atomic_write_json(path, asset)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Record execution results into a JSON asset.")
    parser.add_argument("path")
    parser.add_argument("--expected-revision", type=int)
    parser.add_argument("--payload", help="JSON object or list of structured result items")
    parser.add_argument("--undo", help="execution_id to void")
    parser.add_argument("--flow-case")
    parser.add_argument("--flow-status")
    parser.add_argument("--save-context", help="JSON session context to persist")
    args = parser.parse_args(argv)
    path = Path(args.path)
    try:
        original = load_json_file(path)
        asset = normalize_asset(original)
        # preserve unknown fields from original root
        for key, value in original.items():
            if key not in asset:
                asset[key] = value
        if args.save_context:
            ctx = json.loads(args.save_context)
            asset["session_context"] = ctx
        if args.undo:
            run = find_run(asset, args.undo)
            if not run:
                raise ValueError("execution_id not found")
            run["record_status"] = "撤销"
            run["voided_at"] = utc_now()
        if args.flow_case and args.flow_status:
            apply_flow(asset, args.flow_case, args.flow_status)
        if args.payload:
            payload = json.loads(args.payload)
            items = payload if isinstance(payload, list) else [payload]
            written = []
            for item in items:
                if item.get("correct_of"):
                    old = find_run(asset, item["correct_of"])
                    if not old:
                        raise ValueError("correct_of not found")
                    old["record_status"] = "已更正"
                written.append(record_one(asset, item))
        saved = save_asset(path, asset, args.expected_revision)
        print(json.dumps({"ok": True, "asset_revision": saved["metadata"]["asset_revision"]}, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
