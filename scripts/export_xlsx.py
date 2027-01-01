#!/usr/bin/env python3
"""Export a Skill delivery JSON to a styled 4-sheet XLSX workbook.

JSON remains the source of truth. This script never modifies the input file.
XLSX writing requires optional dependency openpyxl; it is never auto-installed.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tcw.export_view import prepare_export_asset  # noqa: E402
from tcw.io import load_json_file  # noqa: E402
from tcw.model import steps_to_columns  # noqa: E402
from validate_cases import (  # noqa: E402
    DEFAULT_SHEETS,
    MAIN_COLUMNS,
    load_json,
    validate_cases,
)

CLARIFY_COLUMNS = [
    "待澄清编号",
    "所属模块",
    "问题描述",
    "缺失或冲突类型",
    "影响范围",
    "关联需求编号",
    "关联用例编号",
    "当前处理方式",
    "建议确认方",
    "状态",
]
DEV_COLUMNS = [
    "自查编号",
    "所属模块",
    "自查项",
    "不能黑盒执行的原因",
    "建议验证方式",
    "关联需求编号",
    "关联用例编号",
    "风险等级",
    "所需权限或环境",
    "备注",
]
MATRIX_COLUMNS = [
    "需求编号",
    "需求来源",
    "所属模块",
    "独立需求点",
    "测试对象",
    "风险等级",
    "适用测试专项",
    "关联用例编号",
    "覆盖状态",
    "未覆盖原因",
    "待澄清项编号",
]
CHANGE_COLUMNS = [
    "原用例编号",
    "新用例编号",
    "变更类型",
    "变更原因",
    "生效版本",
    "失效版本",
    "当前是否参与执行",
]
PLATFORM_COLUMNS = [
    "用例编号",
    "平台",
    "系统版本",
    "设备型号",
    "应用版本",
    "执行结果",
    "实测信息",
    "缺陷编号",
    "证据位置",
]
FORMULA_PREFIXES = ("=", "+", "-", "@")
OPENPYXL_HINT = (
    "XLSX export requires optional dependency openpyxl, which is not installed. "
    "Install it yourself if needed, for example: python3 -m pip install openpyxl. "
    "This script will not install packages."
)

CASE_WIDTHS = {
    "用例编号": 14,
    "所属模块": 16,
    "用例标题": 36,
    "优先级": 10,
    "前置条件": 32,
    "测试步骤": 42,
    "执行方式": 12,
    "期待结果": 42,
    "测试结果": 12,
    "归属专项": 14,
    "执行备注": 36,
}


def cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def sanitize_cell(value) -> str:
    """Force text and neutralize spreadsheet formula injection prefixes."""
    if value is None:
        return ""
    text = cell_text(value).replace("\r\n", "\n")
    stripped = text.lstrip()
    if stripped.startswith(FORMULA_PREFIXES):
        return "'" + text
    # Keep leading zeros as text; number_format is also set to '@' on write.
    return text


def row_from_record(record, columns):
    record = record or {}
    return [sanitize_cell(record.get(col, "")) for col in columns]


def table_rows(records, columns):
    rows = [list(columns)]
    for record in records or []:
        rows.append(row_from_record(record, columns))
    if len(rows) == 1:
        rows.append([sanitize_cell("（无记录）")] + [""] * (len(columns) - 1))
    return rows


def stats_rows(data):
    rows = [["统计项", "值"]]
    stats = dict(data.get("stats") or {})
    meta = data.get("metadata") or {}
    stats.setdefault("schema_version", data.get("schema_version") or "3.1.0")
    stats.setdefault("project_id", meta.get("project_id") or "PROJ-EXPORT")
    stats.setdefault("asset_revision", meta.get("asset_revision") or 1)
    stats.setdefault("current_test_version", meta.get("current_test_version") or "")
    if stats:
        for key, value in stats.items():
            rows.append([sanitize_cell(key), sanitize_cell(value)])
    else:
        rows.append([sanitize_cell("说明"), sanitize_cell("交付 JSON 未提供 stats，统计需按主表实算后补齐")])

    def append_section(title, columns, records):
        rows.append([])
        rows.append([sanitize_cell(title)])
        rows.append([sanitize_cell(col) for col in columns])
        if records:
            for record in records:
                rows.append(row_from_record(record, columns))
        else:
            rows.append([sanitize_cell("（无记录）")] + [""] * (len(columns) - 1))

    append_section("需求覆盖矩阵", MATRIX_COLUMNS, data.get("requirement_matrix") or [])
    if data.get("change_relations"):
        append_section("变更关系", CHANGE_COLUMNS, data.get("change_relations") or [])
    if data.get("platform_matrix"):
        append_section("多平台执行矩阵", PLATFORM_COLUMNS, data.get("platform_matrix") or [])
    env = data.get("env_dependencies") or data.get("environment_dependencies")
    if env:
        rows.append([])
        rows.append([sanitize_cell("前置测试数据与环境依赖")])
        if isinstance(env, list):
            for item in env:
                rows.append([sanitize_cell(item)])
        else:
            rows.append([sanitize_cell(env)])
    return rows


def build_workbook_model(data, report=None):
    """Return a pure-Python workbook model that tests can inspect without openpyxl."""
    asset = prepare_export_asset(data, report) if isinstance(data, dict) else {"cases": data}
    cases = list(asset.get("cases") or [])
    data = dict(asset)
    data["cases"] = cases
    case_rows = [list(MAIN_COLUMNS)]
    for case in cases:
        case_rows.append(row_from_record(case, MAIN_COLUMNS))
    return {
        "测试用例": {
            "headers": list(MAIN_COLUMNS),
            "rows": case_rows,
            "freeze": True,
            "auto_filter": True,
            "widths": [CASE_WIDTHS[col] for col in MAIN_COLUMNS],
        },
        "统计": {
            "headers": ["统计项", "值"],
            "rows": stats_rows(data),
            "freeze": True,
            "auto_filter": True,
            "widths": [28, 64],
        },
        "待澄清清单": {
            "headers": list(CLARIFY_COLUMNS),
            "rows": table_rows(data.get("clarifications") or [], CLARIFY_COLUMNS),
            "freeze": True,
            "auto_filter": True,
            "widths": [14, 16, 36, 16, 20, 16, 18, 28, 14, 12],
        },
        "研发单测与代码自查项": {
            "headers": list(DEV_COLUMNS),
            "rows": table_rows(data.get("dev_checks") or [], DEV_COLUMNS),
            "freeze": True,
            "auto_filter": True,
            "widths": [12, 16, 32, 36, 28, 16, 16, 12, 22, 24],
        },
    }


def validate_delivery(data):
    findings = []
    validate_cases(data, findings)
    errors = [item for item in findings if item["level"] == "ERROR"]
    warnings = [item for item in findings if item["level"] == "WARNING"]
    return {
        "ok": not errors,
        "errors": len(errors),
        "warnings": len(warnings),
        "findings": findings,
    }


def require_openpyxl():
    try:
        import openpyxl  # optional dependency
    except ImportError as exc:
        raise RuntimeError(OPENPYXL_HINT) from exc
    return openpyxl


def write_xlsx(model, output_path: Path):
    openpyxl = require_openpyxl()
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    # Drop the default sheet after creating named sheets in required order.
    default = wb.active
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="1F4E79")
    section_font = Font(bold=True, color="1F4E79")
    wrap = Alignment(wrap_text=True, vertical="top")
    thin = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )

    for index, sheet_name in enumerate(DEFAULT_SHEETS):
        sheet_model = model[sheet_name]
        ws = wb.create_sheet(sheet_name, index)
        rows = sheet_model["rows"]
        for r_idx, row in enumerate(rows, start=1):
            for c_idx, value in enumerate(row, start=1):
                text = "" if value is None else str(value)
                cell = ws.cell(row=r_idx, column=c_idx, value=text)
                cell.alignment = wrap
                cell.border = thin
                cell.number_format = "@"
                cell.data_type = "s"
            if r_idx == 1:
                for c_idx in range(1, len(row) + 1):
                    cell = ws.cell(row=r_idx, column=c_idx)
                    cell.font = header_font
                    cell.fill = header_fill
            elif sheet_name == "统计" and row and str(row[0]) in {
                "需求覆盖矩阵",
                "变更关系",
                "多平台执行矩阵",
                "前置测试数据与环境依赖",
            }:
                ws.cell(row=r_idx, column=1).font = section_font
        widths = sheet_model.get("widths") or []
        max_cols = max((len(row) for row in rows), default=1)
        for c_idx in range(1, max_cols + 1):
            width = widths[c_idx - 1] if c_idx - 1 < len(widths) else 18
            ws.column_dimensions[get_column_letter(c_idx)].width = width
        if sheet_model.get("freeze"):
            ws.freeze_panes = "A2"
        if sheet_model.get("auto_filter") and rows:
            last_col = get_column_letter(max(len(rows[0]), 1))
            ws.auto_filter.ref = f"A1:{last_col}{max(len(rows), 1)}"
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.oddHeader.left.text = sheet_name
        # No macros, no external links, no formulas.

    if default.title not in DEFAULT_SHEETS:
        wb.remove(default)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)


def default_output_path(input_path: Path) -> Path:
    return input_path.with_suffix(".xlsx")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Export delivery JSON to a styled 4-sheet XLSX.")
    parser.add_argument("path", help="Delivery JSON path")
    parser.add_argument("--output", help="Output .xlsx path")
    parser.add_argument("--overwrite", action="store_true", help="Allow replacing an existing output file")
    parser.add_argument("--skip-validate", action="store_true", help="Skip validate_cases checks before export")
    parser.add_argument("--validate-only", action="store_true", help="Validate and print status without writing XLSX")
    parser.add_argument("--run-report", help="Optional independent run report used only to fill exported results")
    args = parser.parse_args(argv)

    input_path = Path(args.path)
    if not input_path.exists():
        print(f"ERROR: input file not found: {input_path}", file=sys.stderr)
        return 1
    if input_path.suffix.lower() != ".json":
        print("ERROR: export_xlsx.py accepts a delivery JSON file as the source of truth.", file=sys.stderr)
        return 1

    try:
        data = load_json(input_path)
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON: {exc}", file=sys.stderr)
        return 1

    if not args.skip_validate:
        report = validate_delivery(data)
        print(
            f"validate_cases: errors={report['errors']} warnings={report['warnings']} "
            f"status={'PASS' if report['ok'] else 'FAIL'}"
        )
        for item in report["findings"]:
            print(f"{item['level']}: {item['code']}: {item['message']}")
        if not report["ok"]:
            print("ERROR: validation failed; XLSX was not written.", file=sys.stderr)
            return 1
    else:
        print("validate_cases: skipped by --skip-validate")

    if args.validate_only:
        return 0

    output_path = Path(args.output) if args.output else default_output_path(input_path)
    if output_path.exists() and not args.overwrite:
        print(
            f"ERROR: output file already exists: {output_path}. "
            "Refusing to overwrite. Pass --overwrite to replace it.",
            file=sys.stderr,
        )
        return 1
    if output_path.resolve() == input_path.resolve():
        print("ERROR: output path must not overwrite the source JSON.", file=sys.stderr)
        return 1
    if args.run_report and output_path.resolve() == Path(args.run_report).resolve():
        print("ERROR: output path must not overwrite the run report.", file=sys.stderr)
        return 1
    if args.run_report:
        from tcw.runs import validate_run
        findings = []
        validate_run(data, load_json_file(Path(args.run_report)), findings)
        if any(f["level"] == "ERROR" for f in findings):
            print("ERROR: run report failed identity validation", file=sys.stderr)
            return 1

    try:
        require_openpyxl()
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    report = load_json_file(Path(args.run_report)) if args.run_report else None
    model = build_workbook_model(data, report)
    write_xlsx(model, output_path)
    print(f"exported: {output_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
