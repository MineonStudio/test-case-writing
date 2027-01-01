#!/usr/bin/env python3
"""Safely migrate 3.x design+execution assets into 4.0 design assets and run reports."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tcw.io import atomic_write_json, load_json_file  # noqa: E402
from tcw.migrate import migrate_asset  # noqa: E402
from tcw.runs import validate_run  # noqa: E402
from tcw.validate import validate_design_asset  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    parser.add_argument("--output", required=True)
    parser.add_argument("--runs-dir")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    src = Path(args.path)
    out = Path(args.output)
    if out.resolve() == src.resolve():
        print(json.dumps({"ok": False, "error": "refusing to overwrite source file"}, ensure_ascii=False))
        return 1
    if out.exists():
        print(json.dumps({"ok": False, "error": f"target exists: {out}"}, ensure_ascii=False))
        return 1
    asset = load_json_file(src)
    migrated = migrate_asset(asset)
    findings = []
    validate_design_asset(migrated["design"], findings)
    run_findings = []
    for report in migrated["runs"]:
        validate_run(migrated["design"], report, run_findings)
    payload = {
        "ok": not any(f["level"] == "ERROR" for f in findings) and not migrated["findings"],
        "dry_run": args.dry_run,
        "counts": migrated["counts"],
        "migration_findings": migrated["findings"],
        "unmapped_fields": migrated["unmapped_fields"],
        "validation": findings,
        "run_validation": run_findings,
    }
    if args.dry_run:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if payload["ok"] else 1
    if not payload["ok"]:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 1
    atomic_write_json(out, migrated["design"])
    if args.runs_dir:
        run_dir = Path(args.runs_dir)
        run_dir.mkdir(parents=True, exist_ok=True)
        for report in migrated["runs"]:
            target = run_dir / f"{report['run_id']}-{report['platform'] or 'NA'}.json"
            if target.exists():
                print(json.dumps({"ok": False, "error": f"run target exists: {target}"}, ensure_ascii=False))
                return 1
            atomic_write_json(target, report)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
