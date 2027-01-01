#!/usr/bin/env python3
"""Deterministic A-M workflow checks. AI language understanding is not covered."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from helpers import ROOT, formal_asset, has_openpyxl, run, write_json  # noqa: E402
from tcw.dispatch import dispatch_batch, start_run_session  # noqa: E402
from tcw.execution import get_pending_instances, recompute_execution_statistics, record_execution  # noqa: E402


class Workflows(unittest.TestCase):
    def test_abc_samples(self):
        for name in (
            "scenario-a-web-mall-incremental.json",
            "scenario-b-async-jobs-smoke.json",
            "scenario-c-dual-end-acceptance.json",
        ):
            proc = run(["scripts/validate_cases.py", str(ROOT / "evals/samples" / name), "--json"])
            self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_c_dual_write(self):
        asset = formal_asset()
        asset["cases"][0]["applicable_platforms"] = ["iOS", "Android"]
        asset["metadata"]["platforms"] = ["iOS", "Android"]
        asset["execution_instances"] = []
        record_execution(asset, {"case_id": "TEST-001", "platform": "iOS", "result": "通过", "operation_id": "C-IOS"})
        self.assertTrue(any(p["platform"] == "Android" for p in get_pending_instances(asset)))
        record_execution(asset, {"case_id": "TEST-001", "platform": "Android", "result": "失败", "operation_id": "C-AND"})
        self.assertEqual(recompute_execution_statistics(asset)["整体结论"], "未通过")

    def test_d_to_j(self):
        asset = formal_asset()
        start_run_session(asset)
        batch = dispatch_batch(asset, 1)
        self.assertEqual(len(batch["dispatched_instance_ids"]), 1)
        record_execution(asset, {"temp_index": 1, "batch_id": batch["batch_id"], "result": "失败", "operation_id": "D1", "platform": "Web", "actual_result": "未跳转"})
        asset["defects"] = [{"defect_id": "DEF-001", "case_ids": ["TEST-001"], "execution_ids": [asset["execution_runs"][0]["execution_id"]], "kind": "产品缺陷", "title": "未跳转"}]
        self.assertEqual(asset["defects"][0]["case_ids"], ["TEST-001"])
        path = write_json(asset)
        proc = subprocess.run([sys.executable, str(ROOT / "scripts/test_progress.py"), str(path), "--json"], capture_output=True, text=True)
        report = json.loads(proc.stdout)
        self.assertEqual(report["execution"]["失败"], 1)

    def test_h_subprocess_resume(self):
        asset = formal_asset()
        start_run_session(asset)
        dispatch_batch(asset, 1)
        path = write_json(asset)
        proc = subprocess.run([sys.executable, "-c", f"import json; d=json.load(open({str(path)!r})); print(d['session_context']['current_batch']['batch_id'])"], capture_output=True, text=True)
        self.assertTrue(proc.stdout.strip().startswith("BATCH-"))
        prog = subprocess.run([sys.executable, str(ROOT / "scripts/query_cases.py"), str(path), "--pending-only", "--json"], capture_output=True, text=True)
        self.assertEqual(json.loads(prog.stdout)["cases"][0]["result"], "未执行")

    def test_m_excel_optional(self):
        if not has_openpyxl():
            self.skipTest("openpyxl not installed")
        out = Path("/tmp/scenario-m.xlsx")
        if out.exists():
            out.unlink()
        proc = run(["scripts/export_xlsx.py", str(ROOT / "evals/samples/scenario-b-async-jobs-smoke.json"), "--output", str(out)])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        proc = run(["scripts/validate_cases.py", str(out), "--json"])
        self.assertEqual(proc.returncode, 0, proc.stdout)


if __name__ == "__main__":
    unittest.main()
