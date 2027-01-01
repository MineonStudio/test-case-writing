#!/usr/bin/env python3
"""Read-only progress, defect summary, and test report."""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from asset_lib import (  # noqa: E402
    compute_coverage,
    compute_execution_stats,
    load_json_file,
    normalize_asset,
    recompute_stats,
    split_ids,
    text,
)


def defect_summary(asset):
    defects = asset.get("defects") or []
    by_case = defaultdict(list)
    by_defect_cases = {}
    hints = []
    titles = []
    for defect in defects:
        did = text(defect.get("defect_id") or defect.get("缺陷编号"))
        cases = split_ids(defect.get("case_ids") or defect.get("关联用例编号"))
        by_defect_cases[did] = cases
        for cid in cases:
            by_case[cid].append(did)
        title = text(defect.get("title") or defect.get("标题"))
        for prev in titles:
            if title and prev and (title in prev or prev in title):
                hints.append({"a": prev, "b": title, "action": "提示相似，不自动合并"})
        titles.append(title)
    kinds = defaultdict(int)
    for defect in defects:
        kinds[text(defect.get("kind") or defect.get("类型") or "产品缺陷")] += 1
    return {
        "defect_count": len(defects),
        "case_to_defects": dict(by_case),
        "defect_to_cases": by_defect_cases,
        "kinds": dict(kinds),
        "similar_hints": hints,
        "external_submission": "forbidden_without_authorization",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compute progress and reports without modifying assets.")
    parser.add_argument("path")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    path = Path(args.path)
    before = path.read_bytes()
    try:
        asset = normalize_asset(load_json_file(path))
        report = {
            "coverage": compute_coverage(asset),
            "execution": compute_execution_stats(asset),
            "stats": recompute_stats(asset),
            "defects": defect_summary(asset),
            "residual_risks": asset.get("residual_risks") or [],
        }
        after = path.read_bytes()
        if before != after:
            raise RuntimeError("progress query mutated the asset")
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            cov = report["coverage"]
            exe = report["execution"]
            print(f"需求设计覆盖率: {cov['需求设计覆盖率']}")
            print(f"可执行需求覆盖率: {cov['可执行需求覆盖率']}")
            print(f"实际执行完成率: {exe['实际执行完成率']}")
            print(f"实际执行通过率: {exe['实际执行通过率']}")
            print(f"计划通过率: {exe['计划通过率']}")
            print(f"阻塞: {exe['阻塞']} 未执行: {exe['未执行']}")
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
