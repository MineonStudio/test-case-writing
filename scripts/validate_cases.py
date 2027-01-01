#!/usr/bin/env python3
"""Read-only validator for JSON / CSV / XLSX test-case deliveries."""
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
    CLARIFY_COLUMNS,
    DEFAULT_SHEETS,
    DEV_COLUMNS,
    MAIN_COLUMNS,
    add,
    load_json_file,
    validate_asset,
)

# Re-export for older tests/importers.
__all__ = ["MAIN_COLUMNS", "DEFAULT_SHEETS", "validate_cases", "load_json"]


def load_json(path: Path):
    return load_json_file(path)


def _sheet_rows(ws):
    rows = []
    for row in ws.iter_rows(values_only=True):
        if row is None or all(c is None or str(c).strip() == "" for c in row):
            continue
        rows.append(["" if c is None else str(c) for c in row])
    return rows


def _table_from_rows(rows, findings, sheet_name):
    if not rows:
        add(findings, "ERROR", "EMPTY_SHEET", f"{sheet_name} sheet is empty")
        return [], []
    headers = [c.strip() for c in rows[0]]
    records = []
    for row in rows[1:]:
        item = {}
        for i, col in enumerate(headers):
            if not col:
                continue
            item[col] = row[i] if i < len(row) else ""
        if any(str(v).strip() for v in item.values()):
            records.append(item)
    return headers, records


def load_xlsx(path: Path, findings):
    try:
        import openpyxl
    except ImportError:
        add(
            findings,
            "ERROR",
            "XLSX_DEPENDENCY",
            "XLSX support requires optional dependency openpyxl, which is not installed. Install it yourself if needed; this script will not install packages.",
        )
        return None
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        missing = [name for name in DEFAULT_SHEETS if name not in wb.sheetnames]
        if missing:
            add(findings, "ERROR", "MISSING_SHEET", f"missing worksheets: {missing}")
        payload = {"cases": [], "columns": [], "stats": {}, "requirement_matrix": [], "change_relations": [], "platform_matrix": [], "clarifications": [], "dev_checks": []}
        if "测试用例" in wb.sheetnames:
            headers, records = _table_from_rows(_sheet_rows(wb["测试用例"]), findings, "测试用例")
            payload["columns"] = headers
            payload["cases"] = records
            for case in payload["cases"]:
                if str(case.get("执行方式", "")).strip() == "人工执行" and not str(case.get("execution_reason", "")).strip():
                    case["execution_reason"] = str(case.get("前置条件", "")).strip()
        if "待澄清清单" in wb.sheetnames:
            headers, records = _table_from_rows(_sheet_rows(wb["待澄清清单"]), findings, "待澄清清单")
            if headers and headers[: len(CLARIFY_COLUMNS)] != CLARIFY_COLUMNS and headers != ["（无记录）"]:
                if headers[0] != "待澄清编号" and records and records[0].get(headers[0]) != "（无记录）":
                    add(findings, "WARNING", "COLUMNS", f"待澄清清单 headers unexpected: {headers}")
            payload["clarifications"] = [r for r in records if r.get("待澄清编号") not in {"", "（无记录）"}]
        if "研发单测与代码自查项" in wb.sheetnames:
            headers, records = _table_from_rows(_sheet_rows(wb["研发单测与代码自查项"]), findings, "研发单测与代码自查项")
            payload["dev_checks"] = [r for r in records if r.get("自查编号") not in {"", "（无记录）"}]
        if "统计" in wb.sheetnames:
            rows = _sheet_rows(wb["统计"])
            section = "stats"
            headers = []
            for row in rows:
                first = row[0].strip() if row else ""
                if first in {"统计项", "需求覆盖矩阵", "变更关系", "多平台执行矩阵", "前置测试数据与环境依赖"}:
                    section = "stats" if first == "统计项" else first
                    headers = []
                    continue
                if section == "stats" and len(row) >= 2 and first and first != "统计项":
                    payload["stats"][first] = row[1]
                    continue
                if section in {"需求覆盖矩阵", "变更关系", "多平台执行矩阵"}:
                    if not headers:
                        headers = [c.strip() for c in row]
                        continue
                    item = {headers[i]: (row[i] if i < len(row) else "") for i in range(len(headers)) if headers[i]}
                    if section == "需求覆盖矩阵":
                        payload["requirement_matrix"].append(item)
                    elif section == "变更关系":
                        payload["change_relations"].append(item)
                    else:
                        payload["platform_matrix"].append(item)
        stats = payload.get("stats") or {}
        if stats.get("schema_version") and stats.get("project_id"):
            payload["schema_version"] = stats.get("schema_version")
            payload["metadata"] = {
                "project_id": stats.get("project_id"),
                "asset_revision": int(float(stats.get("asset_revision") or 1)),
                "current_test_version": stats.get("current_test_version") or "",
                "platforms": [],
            }
        if missing:
            payload["completeness"] = "PARTIAL"
        else:
            payload["completeness"] = "FULL"
        return payload
    finally:
        wb.close()


def load_csv(path: Path, findings):
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
        add(findings, "INFO", "PARTIAL", "CSV contains only the main case table; coverage matrices and other sheets were not provided")
        return {"cases": rows, "columns": reader.fieldnames or [], "completeness": "PARTIAL"}


def load_delivery(path: Path, findings):
    suffix = path.suffix.lower()
    if suffix == ".json":
        data = load_json_file(path)
        if isinstance(data, list):
            return {"cases": data, "columns": MAIN_COLUMNS, "completeness": "PARTIAL"}
        data.setdefault("completeness", "FULL")
        return data
    if suffix == ".csv":
        return load_csv(path, findings)
    if suffix in {".xlsx", ".xlsm"}:
        return load_xlsx(path, findings)
    add(findings, "ERROR", "UNSUPPORTED_FORMAT", f"unsupported format: {suffix}")
    return None


def validate_cases(data, findings):
    completeness = "FULL"
    if isinstance(data, dict):
        completeness = data.get("completeness") or "FULL"
    validate_asset(data, findings, completeness=completeness)


def build_report(path, findings, completeness="FULL"):
    errors = [f for f in findings if f["level"] == "ERROR"]
    warnings = [f for f in findings if f["level"] == "WARNING"]
    infos = [f for f in findings if f["level"] in {"INFO", "SUGGESTION"}]
    status = "FAIL" if errors else ("PARTIAL" if completeness == "PARTIAL" else "PASS")
    return {
        "ok": not errors,
        "status": status,
        "completeness": completeness,
        "errors": len(errors),
        "warnings": len(warnings),
        "infos": len(infos),
        "findings": findings,
        "path": str(path) if path else "",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate a test-case delivery file.")
    parser.add_argument("path", help="JSON, CSV, or XLSX delivery")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    findings = []
    path = Path(args.path)
    data = None
    completeness = "FULL"
    if not path.exists():
        add(findings, "ERROR", "MISSING_FILE", f"{path} not found")
    else:
        try:
            data = load_delivery(path, findings)
            if isinstance(data, dict):
                completeness = data.get("completeness") or "FULL"
        except json.JSONDecodeError as exc:
            add(findings, "ERROR", "INVALID_JSON", str(exc))
        except ValueError as exc:
            add(findings, "ERROR", "EMPTY_DATA", str(exc))
        except Exception as exc:
            add(findings, "ERROR", "READ_FAILED", str(exc))
        if data is not None:
            try:
                validate_cases(data, findings)
            except Exception as exc:
                add(findings, "ERROR", "VALIDATE_FAILED", str(exc))
    report = build_report(path, findings, completeness)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"validate_cases: {path}")
        print(f"status: {report['status']} completeness: {completeness}")
        if not findings:
            print("OK: no findings")
        for item in findings:
            kind = "deterministic" if item["deterministic"] else "semantic-review"
            print(f"{item['level']}: {item['code']}: {item['message']} [{kind}]")
        print(f"summary: errors={report['errors']} warnings={report['warnings']} infos={report['infos']}")
    if report["errors"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
