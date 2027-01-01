#!/usr/bin/env python3
"""Read-only validator for design assets. Legacy 3.x files must be migrated first."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tcw.constants import CLARIFY_COLUMNS, DEFAULT_SHEETS, DEV_COLUMNS, LEGACY_SCHEMA, MAIN_COLUMNS  # noqa: E402
from tcw.io import AssetError, load_json_file  # noqa: E402
from tcw.validate import add, validate_design_asset  # noqa: E402

__all__ = ["MAIN_COLUMNS", "DEFAULT_SHEETS", "validate_cases", "load_json"]


def load_json(path: Path):
    return load_json_file(path)


def _sheet_rows(ws):
    rows = []
    for row in ws.iter_rows(values_only=True):
        rows.append(["" if c is None else str(c) for c in row])
    return rows


def _table_from_rows(rows, findings, sheet):
    if not rows:
        add(findings, "ERROR", "EMPTY_SHEET", f"{sheet} is empty")
        return [], []
    headers = [h.strip() for h in rows[0]]
    records = []
    for raw in rows[1:]:
        if not any(str(c).strip() for c in raw):
            continue
        records.append({headers[i]: (raw[i] if i < len(raw) else "") for i in range(len(headers)) if headers[i]})
    return headers, records


def load_xlsx(path: Path, findings):
    try:
        import openpyxl
    except ImportError:
        add(findings, "ERROR", "XLSX_DEPENDENCY", "XLSX validation requires optional dependency openpyxl")
        return None
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        missing = [name for name in DEFAULT_SHEETS if name not in wb.sheetnames]
        if missing:
            add(findings, "ERROR", "MISSING_SHEET", f"missing worksheets: {missing}")
        payload = {"cases": [], "columns": [], "stats": {}, "requirement_matrix": [], "clarifications": [], "dev_checks": [], "completeness": "PARTIAL"}
        if "测试用例" in wb.sheetnames:
            headers, records = _table_from_rows(_sheet_rows(wb["测试用例"]), findings, "测试用例")
            payload["columns"] = headers
            payload["cases"] = records
        if "待澄清清单" in wb.sheetnames:
            _, records = _table_from_rows(_sheet_rows(wb["待澄清清单"]), findings, "待澄清清单")
            payload["clarifications"] = [r for r in records if r.get("待澄清编号") not in {"", "（无记录）"}]
        if "研发单测与代码自查项" in wb.sheetnames:
            _, records = _table_from_rows(_sheet_rows(wb["研发单测与代码自查项"]), findings, "研发单测与代码自查项")
            payload["dev_checks"] = [r for r in records if r.get("自查编号") not in {"", "（无记录）"}]
        payload["completeness"] = "PARTIAL"
        add(findings, "INFO", "PARTIAL", "XLSX is an export view; formal design validation uses JSON assets")
        return payload
    finally:
        wb.close()


def load_csv(path: Path, findings):
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
        add(findings, "INFO", "PARTIAL", "CSV contains only the main case table")
        return {"cases": rows, "columns": reader.fieldnames or [], "completeness": "PARTIAL"}


def load_delivery(path: Path, findings):
    suffix = path.suffix.lower()
    if suffix == ".json":
        data = load_json_file(path)
        if not isinstance(data, dict):
            add(findings, "ERROR", "SCHEMA", "formal JSON root must be an object")
            return None
        if "completeness" in data and data.get("completeness") not in {None, "FULL"}:
            add(findings, "ERROR", "INVALID_COMPLETENESS", "formal JSON cannot lower validation via completeness")
        data = dict(data)
        data["completeness"] = "FULL"
        return data
    if suffix == ".csv":
        return load_csv(path, findings)
    if suffix in {".xlsx", ".xlsm"}:
        return load_xlsx(path, findings)
    add(findings, "ERROR", "UNSUPPORTED_FORMAT", f"unsupported format: {suffix}")
    return None


def validate_cases(data, findings):
    if not isinstance(data, dict):
        add(findings, "ERROR", "SCHEMA", "formal JSON root must be an object")
        return
    completeness = data.get("completeness") or "FULL"
    if completeness not in {"FULL", "PARTIAL"}:
        add(findings, "ERROR", "INVALID_COMPLETENESS", f"unsupported completeness: {completeness}")
        return
    version = str(data.get("schema_version") or "")
    if completeness == "FULL" and version in LEGACY_SCHEMA:
        add(findings, "ERROR", "LEGACY_SCHEMA", "3.x assets must be migrated with scripts/migrate_asset.py before formal validation")
        return
    if completeness == "PARTIAL":
        if data.get("columns") and data.get("columns") != MAIN_COLUMNS:
            add(findings, "ERROR", "COLUMNS", "main columns/order mismatch")
        return
    validate_design_asset(data, findings, completeness="FULL")


def build_report(path, findings, completeness="FULL"):
    errors = [f for f in findings if f["level"] == "ERROR"]
    status = "FAIL" if errors else ("PARTIAL" if completeness == "PARTIAL" else "PASS")
    return {
        "ok": not errors,
        "status": status,
        "completeness": completeness,
        "errors": len(errors),
        "warnings": len([f for f in findings if f["level"] == "WARNING"]),
        "infos": len([f for f in findings if f["level"] in {"INFO", "SUGGESTION"}]),
        "findings": findings,
        "path": str(path),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate a design asset.")
    parser.add_argument("path")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    path = Path(args.path)
    findings = []
    if not path.exists():
        add(findings, "ERROR", "NOT_FOUND", f"file not found: {path}")
        report = build_report(path, findings)
    else:
        try:
            data = load_delivery(path, findings)
        except (AssetError, json.JSONDecodeError, ValueError) as exc:
            add(findings, "ERROR", "INVALID_JSON", str(exc))
            data = None
        if data is not None:
            validate_cases(data, findings)
        completeness = data.get("completeness", "FULL") if isinstance(data, dict) else "FULL"
        report = build_report(path, findings, completeness)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"validate_cases: {path}")
        print(f"status: {report['status']} completeness: {report['completeness']}")
        if report["ok"] and not report["findings"]:
            print("OK: no findings")
        for item in report["findings"]:
            print(f"{item['level']}: {item['code']}: {item['message']}")
        print(f"summary: errors={report['errors']} warnings={report['warnings']} infos={report['infos']}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
