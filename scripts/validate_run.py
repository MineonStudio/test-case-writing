#!/usr/bin/env python3
"""Read-only validator for independent run reports."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tcw.io import load_json_file  # noqa: E402
from tcw.runs import validate_run  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("asset")
    parser.add_argument("report")
    args = parser.parse_args(argv)
    asset_path, report_path = Path(args.asset), Path(args.report)
    before_a, before_r = asset_path.read_bytes(), report_path.read_bytes()
    findings = []
    validate_run(load_json_file(asset_path), load_json_file(report_path), findings)
    if asset_path.read_bytes() != before_a or report_path.read_bytes() != before_r:
        raise SystemExit("validation mutated files")
    errors = [f for f in findings if f["level"] == "ERROR"]
    print(json.dumps({"ok": not errors, "errors": len(errors), "findings": findings}, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
