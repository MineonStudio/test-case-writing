#!/usr/bin/env python3
"""Safely migrate 3.x assets. Never overwrite source or existing targets."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tcw.io import atomic_write_json, load_json_file  # noqa: E402
from tcw.migrate import migrate_asset, run_filename  # noqa: E402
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
    source_bytes = src.read_bytes()
    asset = load_json_file(src)
    migrated = migrate_asset(asset)
    findings = []
    # Migrated design may still carry legacy archive; formal 4.0 validation applies to design cases.
    validate_design_asset(migrated["design"], findings)
    run_errors = []
    if migrated["runs"] and not args.runs_dir and not args.dry_run:
        print(json.dumps({"ok": False, "error": "execution history exists; specify --runs-dir before writing"}, ensure_ascii=False))
        return 1
    targets = []
    if args.runs_dir:
        run_dir = Path(args.runs_dir).resolve()
        names = set()
        for report in migrated["runs"]:
            target = (run_dir / run_filename(report)).resolve()
            if run_dir not in target.parents and target != run_dir:
                print(json.dumps({"ok": False, "error": "run path escaped runs-dir"}, ensure_ascii=False))
                return 1
            if target.name in names or target.exists():
                print(json.dumps({"ok": False, "error": f"run target conflict: {target}"}, ensure_ascii=False))
                return 1
            names.add(target.name)
            targets.append((target, report))
    design_errors = [f for f in findings if f["level"] == "ERROR"]
    hard = [x for x in migrated["findings"] if "conflict" in x or "missing execution.readiness" in x or "missing priority" in x or "steps:" in x]
    payload = {
        "ok": not design_errors and not hard and not run_errors,
        "dry_run": args.dry_run,
        "counts": migrated["counts"],
        "migration_findings": migrated["findings"],
        "archive_keys": migrated["counts"].get("archived_keys"),
        "validation": findings,
        "planned_run_files": [str(t) for t, _ in targets],
    }
    if args.dry_run or not payload["ok"]:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if payload["ok"] else 1
    atomic_write_json(out, migrated["design"])
    for target, report in targets:
        target.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(target, report)
    if src.read_bytes() != source_bytes:
        print(json.dumps({"ok": False, "error": "source file changed during migration"}, ensure_ascii=False))
        return 1
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
