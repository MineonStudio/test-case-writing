#!/usr/bin/env python3
"""End-to-end scenarios A-K."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from helpers import ROOT, design_asset, has_openpyxl, run, run_report, write_json  # noqa: E402

RESULTS = {}


def mark(tid, status, detail=""):
    RESULTS[tid] = {"status": status, "detail": detail}


class Workflows(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        out = __import__("os").environ.get("TCW_WORKFLOW_OUT")
        if out:
            Path(out).write_text(json.dumps({"results": RESULTS, "count": len(RESULTS)}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def test_abc(self):
        for key, name in {
            "A": "scenario-a-web-mall-incremental.json",
            "B": "scenario-b-async-jobs-smoke.json",
            "C": "scenario-c-dual-end-acceptance.json",
        }.items():
            proc = run(["scripts/validate_cases.py", str(ROOT / "evals/samples" / name), "--json"])
            mark(key, "PASS" if proc.returncode == 0 else "FAIL", proc.stdout)
            self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_d_handoff(self):
        path = ROOT / "evals/samples/normalized_asset_demo.json"
        proc = run(["scripts/query_cases.py", str(path), "--mode", "json", "--readiness", "AI_CONDITIONAL"])
        payload = json.loads(proc.stdout)
        mark("D", "PASS" if payload["count"] == 2 and payload["cases"][0]["steps"] else "FAIL")
        self.assertEqual(payload["count"], 2)
        self.assertTrue(payload["cases"][0]["execution"]["required_environment"])

    def test_e_independent_platforms(self):
        asset = write_json(json.loads((ROOT / "evals/samples/scenario-c-dual-end-acceptance.json").read_text()))
        data = json.loads(asset.read_text())
        android = run_report(project_id=data["metadata"]["project_id"], platform="Android", selected_cases=[{"case_id": data["cases"][0]["case_id"], "case_revision": 1}], results=[{"case_id": data["cases"][0]["case_id"], "case_revision": 1, "result": "通过", "attempts": 1}])
        ios = run_report(project_id=data["metadata"]["project_id"], platform="iOS", selected_cases=[{"case_id": data["cases"][0]["case_id"], "case_revision": 1}], results=[{"case_id": data["cases"][0]["case_id"], "case_revision": 1, "result": "失败", "failure_category": "PRODUCT_DEFECT", "attempts": 1}])
        ap, ip = write_json(android), write_json(ios)
        a = json.loads(run(["scripts/summarize_run.py", str(asset), str(ap)]).stdout)
        i = json.loads(run(["scripts/summarize_run.py", str(asset), str(ip)]).stdout)
        mark("E", "PASS" if a["通过"] == 1 and i["失败"] == 1 else "FAIL")
        self.assertEqual(a["通过"], 1)
        self.assertEqual(i["失败"], 1)

    def test_f_retest(self):
        asset = write_json(design_asset())
        old = write_json(run_report(run_id="RUN-1", finished_at="2027-01-01T01:00:00+00:00", results=[{"case_id": "TEST-001", "case_revision": 1, "result": "失败", "failure_category": "PRODUCT_DEFECT", "attempts": 1}]))
        new = write_json(run_report(run_id="RUN-2", finished_at="2027-01-01T02:00:00+00:00", results=[{"case_id": "TEST-001", "case_revision": 1, "result": "通过", "attempts": 1}]))
        proc = run(["scripts/select_regression.py", str(asset), "--rerun-failed", "--run-report", str(old), "--run-report", str(new), "--platform", "Web"])
        selected = json.loads(proc.stdout)["selected"]
        mark("F", "PASS" if selected == [] else "FAIL", proc.stdout)
        self.assertEqual(selected, [])

    def test_g_regression_limit(self):
        asset = design_asset()
        asset["cases"] = []
        asset["requirements"] = [{"requirement_id": "REQ-CHG-001", "title": "变更"}]
        asset["requirement_matrix"] = []
        asset["stats"] = {}
        for i in range(1, 301):
            case = dict(design_asset()["cases"][0])
            case["case_id"] = f"TEST-{i:03d}"
            case["requirement_ids"] = ["REQ-CHG-001"] if i <= 20 else ["REQ-OTHER-001"]
            asset["cases"].append(case)
        path = write_json(asset)
        proc = run(["scripts/select_regression.py", str(path), "--requirement-id", "REQ-CHG-001", "--limit", "20"])
        selected = json.loads(proc.stdout)["selected"]
        mark("G", "PASS" if len(selected) == 20 else "FAIL", str(len(selected)))
        self.assertEqual(len(selected), 20)

    def test_h_cleanup_fields(self):
        demo = json.loads((ROOT / "evals/samples/normalized_asset_demo.json").read_text())
        mark("H", "PASS" if demo["cases"][0].get("cleanup") and demo["cases"][0].get("test_data") is not None else "FAIL")
        self.assertTrue(demo["cases"][0]["cleanup"])

    def test_i_failure_categories(self):
        asset = write_json(design_asset())
        report = write_json(run_report(results=[{"case_id": "TEST-001", "case_revision": 1, "result": "失败", "failure_category": "LOCATOR_ERROR", "attempts": 1}]))
        summary = json.loads(run(["scripts/summarize_run.py", str(asset), str(report)]).stdout)
        mark("I", "PASS" if summary["failure_categories"].get("LOCATOR_ERROR") == 1 else "FAIL")
        self.assertEqual(summary["failure_categories"]["LOCATOR_ERROR"], 1)

    def test_j_migrate(self):
        legacy = {
            "schema_version": "3.0.0",
            "metadata": {"project_id": "PROJ-T", "asset_revision": 1, "platforms": ["Web"], "current_test_version": "v1"},
            "cases": [{
                "用例编号": "TEST-001", "所属模块": "登录", "用例标题": "正确账号登录成功", "优先级": "P1",
                "前置条件": "已注册账号", "测试步骤": "1. 打开登录页\n2. 提交正确账号密码", "执行方式": "人工执行",
                "期待结果": "1. 登录页展示账号和密码输入框\n2. 进入登录后首页并显示该账号标识", "测试结果": "未执行",
                "归属专项": "功能", "执行备注": "REQ-LOGIN-001", "requirement_ids": ["REQ-LOGIN-001"], "case_revision": 1,
            }],
            "requirement_matrix": [{
                "需求编号": "REQ-LOGIN-001", "需求来源": "PRD", "所属模块": "登录", "独立需求点": "正确账号可登录",
                "测试对象": "登录", "风险等级": "中", "适用测试专项": "功能", "关联用例编号": "TEST-001",
                "覆盖状态": "已覆盖", "未覆盖原因": "", "待澄清项编号": "",
            }],
            "execution_runs": [{"case_id": "TEST-001", "result": "失败", "platform": "Web", "run_id": "RUN-OLD", "test_version": "v1", "actual_result": "未跳转"}],
        }
        src = write_json(legacy)
        out = Path(tempfile.mkdtemp()) / "v4.json"
        runs = Path(tempfile.mkdtemp())
        proc = run(["scripts/migrate_asset.py", str(src), "--output", str(out), "--runs-dir", str(runs)])
        ok = proc.returncode == 0 and out.exists() and any(runs.glob("*.json"))
        mark("J", "PASS" if ok else "FAIL", proc.stdout)
        self.assertTrue(ok, proc.stdout)

    def test_k_excel(self):
        if not has_openpyxl():
            mark("K", "SKIPPED", "openpyxl not installed")
            self.skipTest("openpyxl not installed")
        src = ROOT / "evals/samples/scenario-b-async-jobs-smoke.json"
        out = Path(tempfile.mkdtemp()) / "k.xlsx"
        proc = run(["scripts/export_xlsx.py", str(src), "--output", str(out)])
        check = run(["scripts/validate_cases.py", str(out), "--json"])
        mark("K", "PASS" if proc.returncode == 0 and check.returncode == 0 else "FAIL", proc.stderr + check.stdout)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(check.returncode, 0, check.stdout)


if __name__ == "__main__":
    unittest.main()
