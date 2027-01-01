#!/usr/bin/env python3
"""Real XLSX backfill checks. Requires openpyxl."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from helpers import formal_asset, has_openpyxl, run, write_json  # noqa: E402


@unittest.skipUnless(has_openpyxl(), "openpyxl not installed")
class ExcelBackfill(unittest.TestCase):
    def test_single_platform_roundtrip_backfill(self):
        asset = formal_asset()
        src = write_json(asset)
        out = Path(tempfile.mkdtemp()) / "out.xlsx"
        proc = run(["scripts/export_xlsx.py", str(src), "--output", str(out)])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        import openpyxl
        wb = openpyxl.load_workbook(out)
        ws = wb["测试用例"]
        headers = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
        result_col = headers.index("测试结果") + 1
        ws.cell(row=2, column=result_col, value="通过")
        wb.save(out)
        proc = run([
            "scripts/import_execution_results.py", str(src), "--mode", "import-xlsx",
            "--xlsx", str(out), "--expected-revision", "1",
        ])
        self.assertEqual(proc.returncode, 0, proc.stdout)
        saved = json.loads(src.read_text())
        self.assertEqual(saved["metadata"]["asset_revision"], 2)
        self.assertEqual(saved["execution_runs"][0]["result"], "通过")
        self.assertEqual(saved["execution_runs"][0]["platform"], "Web")

    def test_design_diff_does_not_overwrite_json(self):
        asset = formal_asset()
        src = write_json(asset)
        out = Path(tempfile.mkdtemp()) / "diff.xlsx"
        run(["scripts/export_xlsx.py", str(src), "--output", str(out)])
        import openpyxl
        wb = openpyxl.load_workbook(out)
        ws = wb["测试用例"]
        headers = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
        ws.cell(row=2, column=headers.index("用例标题") + 1, value="被改标题")
        ws.cell(row=2, column=headers.index("测试结果") + 1, value="失败")
        wb.save(out)
        proc = run([
            "scripts/import_execution_results.py", str(src), "--mode", "import-xlsx",
            "--xlsx", str(out), "--expected-revision", "1",
        ])
        self.assertEqual(proc.returncode, 0, proc.stdout)
        payload = json.loads(proc.stdout)
        self.assertTrue(payload.get("diffs"))
        saved = json.loads(src.read_text())
        self.assertEqual(saved["cases"][0]["title"], "正确账号登录成功")


if __name__ == "__main__":
    unittest.main()
