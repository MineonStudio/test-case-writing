#!/usr/bin/env python3
"""Import execution results by stable IDs, migrate legacy Excel, or export CSV."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from asset_lib import (  # noqa: E402
    MAIN_COLUMNS,
    atomic_write_json,
    case_id_of,
    load_json_file,
    normalize_asset,
    text,
    utc_now,
)
from record_results import record_one, save_asset  # noqa: E402
from validate_cases import load_xlsx  # noqa: E402


def export_csv(asset, output: Path):
    with output.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=MAIN_COLUMNS)
        writer.writeheader()
        for case in asset.get("cases") or []:
            writer.writerow({col: text(case.get(col)) for col in MAIN_COLUMNS})


def migrate_xlsx(path: Path):
    findings = []
    payload = load_xlsx(path, findings)
    if payload is None:
        raise RuntimeError(findings[0]["message"] if findings else "xlsx load failed")
    asset = normalize_asset(payload)
    asset["metadata"]["source"] = f"migrated-from:{path.name}"
    asset["metadata"]["created_at"] = utc_now()
    return asset, findings


def import_results(asset, rows, version, run_id, platform_required=True):
    report = {"updated": [], "unknown": [], "conflicts": [], "skipped": []}
    known = {case_id_of(c) for c in asset.get("cases") or []}
    seen = set()
    for row in rows:
        cid = text(row.get("用例编号") or row.get("case_id"))
        if not cid:
            report["skipped"].append({"reason": "missing case_id", "row": row})
            continue
        if cid not in known:
            report["unknown"].append(cid)
            continue
        plat = text(row.get("平台") or row.get("platform"))
        key = (cid, plat, version, run_id)
        if key in seen:
            report["conflicts"].append({"case_id": cid, "reason": "duplicate import row"})
            continue
        seen.add(key)
        if platform_required and not plat and (asset.get("metadata", {}).get("platforms") or []):
            report["conflicts"].append({"case_id": cid, "reason": "platform missing"})
            continue
        result = text(row.get("执行结果") or row.get("测试结果") or row.get("result"))
        record_one(
            asset,
            {
                "case_id": cid,
                "platform": plat,
                "result": result or "未执行",
                "actual_result": text(row.get("实测信息") or row.get("actual_result")),
                "version": version,
                "run_id": run_id,
            },
            source="excel-import",
        )
        report["updated"].append(cid)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Import results, migrate Excel, or export CSV.")
    parser.add_argument("path", help="JSON asset or legacy XLSX")
    parser.add_argument("--mode", choices=["import-xlsx", "migrate-xlsx", "export-csv"], required=True)
    parser.add_argument("--xlsx")
    parser.add_argument("--output")
    parser.add_argument("--version", default="")
    parser.add_argument("--run-id", default="RUN-001")
    parser.add_argument("--expected-revision", type=int)
    args = parser.parse_args(argv)
    try:
        src = Path(args.path)
        if args.mode == "migrate-xlsx":
            asset, findings = migrate_xlsx(src)
            out = Path(args.output or src.with_suffix(".json"))
            atomic_write_json(out, asset)
            print(json.dumps({"ok": True, "output": str(out), "findings": findings}, ensure_ascii=False))
            return 0
        asset = normalize_asset(load_json_file(src))
        if args.mode == "export-csv":
            out = Path(args.output or src.with_suffix(".csv"))
            export_csv(asset, out)
            print(json.dumps({"ok": True, "output": str(out)}, ensure_ascii=False))
            return 0
        findings = []
        payload = load_xlsx(Path(args.xlsx), findings)
        if payload is None:
            raise RuntimeError(findings[0]["message"] if findings else "xlsx load failed")
        # Design drift: do not overwrite JSON design fields.
        report = import_results(asset, payload.get("cases") or [], args.version, args.run_id)
        save_asset(src, asset, args.expected_revision)
        print(json.dumps({"ok": True, "report": report}, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
