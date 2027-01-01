#!/usr/bin/env python3
"""Read-only summary of an independent run report."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tcw.io import load_json_file  # noqa: E402
from tcw.runs import summarize_run, validate_run  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("asset")
    parser.add_argument("report")
    args = parser.parse_args(argv)
    asset_path, report_path = Path(args.asset), Path(args.report)
    before_a, before_r = asset_path.read_bytes(), report_path.read_bytes()
    asset, report = load_json_file(asset_path), load_json_file(report_path)
    findings = []
    validate_run(asset, report, findings)
    summary = summarize_run(asset, report)
    summary["validation_errors"] = len([f for f in findings if f["level"] == "ERROR"])
    if asset_path.read_bytes() != before_a or report_path.read_bytes() != before_r:
        raise SystemExit("summary mutated files")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["validation_errors"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
