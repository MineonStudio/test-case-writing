#!/usr/bin/env python3
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "export_xlsx.py"
sys.path.insert(0, str(ROOT / "scripts"))

import export_xlsx  # noqa: E402
from validate_cases import MAIN_COLUMNS  # noqa: E402


def sample_delivery():
    return {
        "cases": [
            {
                "用例编号": "TEST-001",
                "所属模块": "登录",
                "用例标题": "正确账号登录成功",
                "优先级": "P1",
                "前置条件": "已注册账号",
                "测试步骤": "1. 打开登录页\n2. 提交正确账号密码",
                "执行方式": "人工执行",
                "execution_reason": "需人工核对",
                "期待结果": "1. 登录页展示账号和密码输入框\n2. 进入登录后首页，并显示该账号标识",
                "测试结果": "未执行",
                "归属专项": "功能",
                "执行备注": "=CMD|'/c calc'!A0",
            }
        ],
        "schema_version": "3.1.0",
        "metadata": {"project_id": "PROJ-T", "asset_revision": 1, "current_test_version": "v1"},
        "stats": {"用例总数": 1, "P0条数": 0, "剩余风险": "+1 day"},
        "requirement_matrix": [
            {
                "需求编号": "REQ-LOGIN-001",
                "需求来源": "PRD",
                "所属模块": "登录",
                "独立需求点": "正确账号可登录",
                "测试对象": "登录",
                "风险等级": "中",
                "适用测试专项": "功能",
                "关联用例编号": "TEST-001",
                "覆盖状态": "已覆盖",
                "未覆盖原因": "",
                "待澄清项编号": "",
            }
        ],
        "clarifications": [
            {
                "待澄清编号": "Q-001",
                "所属模块": "登录",
                "问题描述": "@提及是否允许",
                "缺失或冲突类型": "规则缺失",
                "影响范围": "登录页文案",
                "关联需求编号": "REQ-LOGIN-001",
                "关联用例编号": "TEST-001",
                "当前处理方式": "先按现有文案验收",
                "建议确认方": "需求方",
                "状态": "待确认",
            }
        ],
        "dev_checks": [],
    }


class ExportXlsxTests(unittest.TestCase):
    def write_json(self, payload):
        tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump(payload, tmp, ensure_ascii=False)
        tmp.close()
        self.addCleanup(lambda: Path(tmp.name).unlink(missing_ok=True))
        return Path(tmp.name)

    def test_sanitize_formula_prefixes(self):
        self.assertEqual(export_xlsx.sanitize_cell("=1+1"), "'=1+1")
        self.assertEqual(export_xlsx.sanitize_cell("+cmd"), "'+cmd")
        self.assertEqual(export_xlsx.sanitize_cell("-2+3"), "'-2+3")
        self.assertEqual(export_xlsx.sanitize_cell("@SUM(A1)"), "'@SUM(A1)")
        self.assertEqual(export_xlsx.sanitize_cell("  =1+1"), "'  =1+1")
        self.assertEqual(export_xlsx.sanitize_cell("正常文本"), "正常文本")
        self.assertEqual(export_xlsx.sanitize_cell("TEST-001"), "TEST-001")

    def test_main_sheet_keeps_11_column_order(self):
        model = export_xlsx.build_workbook_model(sample_delivery())
        self.assertEqual(model["测试用例"]["headers"], MAIN_COLUMNS)
        self.assertEqual(model["测试用例"]["rows"][0], MAIN_COLUMNS)
        self.assertEqual(len(model["测试用例"]["rows"][1]), 11)
        self.assertEqual(model["测试用例"]["rows"][1][0], "TEST-001")
        self.assertEqual(model["测试用例"]["rows"][1][10], "'=CMD|'/c calc'!A0")

    def test_four_sheet_mapping(self):
        model = export_xlsx.build_workbook_model(sample_delivery())
        self.assertEqual(list(model), ["测试用例", "统计", "待澄清清单", "研发单测与代码自查项"])
        stats_flat = [cell for row in model["统计"]["rows"] for cell in row]
        self.assertIn("用例总数", stats_flat)
        self.assertIn("需求覆盖矩阵", stats_flat)
        self.assertIn("REQ-LOGIN-001", stats_flat)
        self.assertEqual(model["待澄清清单"]["rows"][1][0], "Q-001")
        self.assertEqual(model["待澄清清单"]["rows"][1][2], "'@提及是否允许")
        self.assertEqual(model["研发单测与代码自查项"]["rows"][1][0], "（无记录）")

    def test_refuse_overwrite_without_flag(self):
        src = self.write_json(sample_delivery())
        out = Path(tempfile.mkdtemp()) / "out.xlsx"
        out.write_text("existing", encoding="utf-8")
        self.addCleanup(lambda: out.unlink(missing_ok=True))
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), str(src), "--output", str(out), "--skip-validate"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("already exists", proc.stderr)
        self.assertEqual(out.read_text(encoding="utf-8"), "existing")
        self.assertTrue(src.exists())

    def test_missing_openpyxl_friendly_error(self):
        src = self.write_json(sample_delivery())
        out = Path(tempfile.mkdtemp()) / "missing-dep.xlsx"
        with mock.patch.object(export_xlsx, "require_openpyxl", side_effect=RuntimeError(export_xlsx.OPENPYXL_HINT)):
            code = export_xlsx.main([str(src), "--output", str(out), "--skip-validate"])
        self.assertEqual(code, 1)
        self.assertFalse(out.exists())

        # Also exercise the real environment path when openpyxl is absent.
        try:
            import openpyxl  # noqa: F401
        except ImportError:
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), str(src), "--output", str(out), "--skip-validate"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("openpyxl", proc.stderr)
            self.assertIn("will not install", proc.stderr)
            self.assertFalse(out.exists())

    def test_source_json_not_modified(self):
        src = self.write_json(sample_delivery())
        before = src.read_text(encoding="utf-8")
        export_xlsx.build_workbook_model(json.loads(before))
        self.assertEqual(src.read_text(encoding="utf-8"), before)

    def test_real_xlsx_roundtrip_if_openpyxl_installed(self):
        try:
            import openpyxl
        except ImportError:
            self.skipTest("openpyxl not installed; real .xlsx write/read not verified")
        src = self.write_json(sample_delivery())
        out = Path(tempfile.mkdtemp()) / "roundtrip.xlsx"
        code = export_xlsx.main([str(src), "--output", str(out)])
        self.assertEqual(code, 0)
        self.addCleanup(lambda: out.unlink(missing_ok=True))
        wb = openpyxl.load_workbook(out, data_only=True, read_only=True)
        try:
            self.assertEqual(wb.sheetnames[:4], ["测试用例", "统计", "待澄清清单", "研发单测与代码自查项"])
            headers = [cell.value for cell in next(wb["测试用例"].iter_rows(min_row=1, max_row=1))]
            self.assertEqual(headers, MAIN_COLUMNS)
            note = [cell.value for cell in next(wb["测试用例"].iter_rows(min_row=2, max_row=2))][10]
            self.assertTrue(str(note).startswith("'="))
        finally:
            wb.close()


if __name__ == "__main__":
    unittest.main()
