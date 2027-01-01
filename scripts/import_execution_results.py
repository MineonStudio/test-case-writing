#!/usr/bin/env python3
"""CSV export, legacy migration, and result import."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tcw.constants import MAIN_COLUMNS  # noqa: E402
from tcw.execution import record_execution  # noqa: E402
from tcw.io import atomic_write_json, load_json_file, locked_update  # noqa: E402
from tcw.model import case_id_of, normalize_case_for_export, text  # noqa: E402
from tcw.validate import validate_formal_asset  # noqa: E402
from validate_cases import load_xlsx  # noqa: E402


def export_csv(asset, output: Path):
    with output.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=MAIN_COLUMNS)
        writer.writeheader()
        for case in asset.get("cases") or []:
            row = normalize_case_for_export(case)
            writer.writerow({col: text(row.get(col)) for col in MAIN_COLUMNS})


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    parser.add_argument("--mode", choices=["import-xlsx", "migrate-xlsx", "export-csv"], required=True)
    parser.add_argument("--xlsx")
    parser.add_argument("--output")
    parser.add_argument("--expected-revision", type=int)
    parser.add_argument("--version", default="")
    parser.add_argument("--run-id", default="")
    args = parser.parse_args(argv)
    try:
        src = Path(args.path)
        if args.mode == "export-csv":
            asset = load_json_file(src)
            out = Path(args.output or src.with_suffix(".csv"))
            if out.exists():
                raise RuntimeError(f"output exists: {out}")
            export_csv(asset, out)
            print(json.dumps({"ok": True, "output": str(out)}, ensure_ascii=False))
            return 0
        if args.mode == "migrate-xlsx":
            findings = []
            payload = load_xlsx(src, findings)
            if payload is None:
                raise RuntimeError(findings[0]["message"] if findings else "xlsx load failed")
            out = Path(args.output or src.with_suffix(".json"))
            atomic_write_json(out, payload)
            print(json.dumps({"ok": True, "output": str(out)}, ensure_ascii=False))
            return 0
        findings = []
        payload = load_xlsx(Path(args.xlsx), findings)
        if payload is None:
            raise RuntimeError(findings[0]["message"] if findings else "xlsx load failed")

        def mut(asset):
            for row in payload.get("cases") or []:
                cid = text(row.get("用例编号") or row.get("case_id"))
                record_execution(
                    asset,
                    {
                        "case_id": cid,
                        "platform": text(row.get("平台") or row.get("platform")),
                        "result": text(row.get("测试结果") or row.get("执行结果") or "未执行"),
                        "operation_id": f"IMPORT-{cid}-{row.get('平台') or 'default'}",
                        "test_version": args.version or None,
                        "run_id": args.run_id or None,
                    },
                    source="excel-import",
                )
            asset["metadata"]["asset_revision"] = int(asset["metadata"]["asset_revision"]) + 1
            return asset

        saved = locked_update(src, args.expected_revision, mut, validate=validate_formal_asset)
        print(json.dumps({"ok": True, "asset_revision": saved["metadata"]["asset_revision"]}, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
