#!/usr/bin/env python3
"""Read-only progress and report."""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tcw.execution import recompute_execution_statistics, resolve_execution_scope  # noqa: E402
from tcw.io import load_json_file  # noqa: E402
from tcw.model import split_ids, text  # noqa: E402
from tcw.validate import compute_coverage  # noqa: E402


def defect_summary(asset):
    defects = asset.get("defects") or []
    by_case = defaultdict(list)
    by_defect = {}
    hints = []
    titles = []
    kinds = defaultdict(int)
    for defect in defects:
        did = text(defect.get("defect_id"))
        cases = split_ids(defect.get("case_ids"))
        by_defect[did] = cases
        for cid in cases:
            by_case[cid].append(did)
        title = text(defect.get("title"))
        for prev in titles:
            if title and prev and (title in prev or prev in title) and title != prev:
                hints.append({"a": prev, "b": title, "action": "提示相似，不自动合并"})
        titles.append(title)
        kinds[text(defect.get("kind") or "产品缺陷")] += 1
    return {
        "defect_count": len(defects),
        "case_to_defects": dict(by_case),
        "defect_to_cases": by_defect,
        "kinds": dict(kinds),
        "similar_hints": hints,
        "external_submission": "forbidden_without_authorization",
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--project")
    parser.add_argument("--plan-id")
    parser.add_argument("--run-id")
    parser.add_argument("--version")
    args = parser.parse_args(argv)
    path = Path(args.path)
    before = path.read_bytes()
    try:
        asset = load_json_file(path)
        scope = resolve_execution_scope(asset, args.project, args.plan_id, args.run_id, args.version, allow_history=True)
        report = {
            "coverage": compute_coverage(asset),
            "execution": recompute_execution_statistics(asset, scope),
            "defects": defect_summary(asset),
            "residual_risks": asset.get("residual_risks") or [],
        }
        if path.read_bytes() != before:
            raise RuntimeError("progress mutated asset")
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            exe = report["execution"]
            print(f"计划用例数: {exe['计划用例数']}")
            print(f"实际执行完成率: {exe['实际执行完成率']}")
            print(f"实际执行通过率: {exe['实际执行通过率']}")
            print(f"计划通过率: {exe['计划通过率']}")
            print(f"整体结论: {exe['整体结论']}")
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
