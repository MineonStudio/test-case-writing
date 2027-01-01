#!/usr/bin/env python3
"""One-way CSV export with formula-prefix protection."""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tcw.constants import MAIN_COLUMNS  # noqa: E402
from tcw.export_view import prepare_export_asset  # noqa: E402
from tcw.io import load_json_file  # noqa: E402
from tcw.model import text  # noqa: E402

FORMULA_PREFIXES = ("=", "+", "-", "@")


def sanitize(value):
    raw = text(value)
    if raw.lstrip().startswith(FORMULA_PREFIXES):
        return "'" + raw
    return raw


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    parser.add_argument("--output", required=True)
    parser.add_argument("--run-report")
    args = parser.parse_args(argv)
    src, out = Path(args.path), Path(args.output)
    if out.exists() or out.resolve() == src.resolve():
        print("ERROR: refusing to overwrite existing or source file", file=sys.stderr)
        return 1
    if args.run_report and out.resolve() == Path(args.run_report).resolve():
        print("ERROR: refusing to overwrite run report", file=sys.stderr)
        return 1
    report = load_json_file(Path(args.run_report)) if args.run_report else None
    if report:
        from tcw.runs import validate_run
        findings = []
        validate_run(load_json_file(src), report, findings)
        if any(f["level"] == "ERROR" for f in findings):
            print("ERROR: run report failed identity validation", file=sys.stderr)
            return 1
    asset = prepare_export_asset(load_json_file(src), report)
    with out.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=MAIN_COLUMNS)
        writer.writeheader()
        for case in asset.get("cases") or []:
            writer.writerow({col: sanitize(case.get(col)) for col in MAIN_COLUMNS})
    print(f"exported: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
