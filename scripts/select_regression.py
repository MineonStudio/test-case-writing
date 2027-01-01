#!/usr/bin/env python3
"""Read-only risk-driven regression selection."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tcw.io import load_json_file  # noqa: E402
from tcw.model import split_ids  # noqa: E402
from tcw.regression import select_regression  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    parser.add_argument("--requirement-id", action="append", default=[])
    parser.add_argument("--module", action="append", default=[])
    parser.add_argument("--platform", action="append", default=[])
    parser.add_argument("--defect-case-id", action="append", default=[])
    parser.add_argument("--run-report", action="append", default=[])
    parser.add_argument("--priority")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--rerun-failed", action="store_true")
    parser.add_argument("--case-id", action="append", default=[])
    args = parser.parse_args(argv)
    path = Path(args.path)
    before = path.read_bytes()
    asset = load_json_file(path)
    reports = [load_json_file(Path(p)) for p in args.run_report]
    result = select_regression(
        asset,
        requirement_ids=args.requirement_id,
        modules=args.module,
        platforms=args.platform,
        defect_case_ids=args.defect_case_id,
        reports=reports,
        priority=args.priority,
        limit=args.limit,
        rerun_failed=args.rerun_failed,
        case_ids=args.case_id,
    )
    if path.read_bytes() != before:
        raise SystemExit("selection mutated asset")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
