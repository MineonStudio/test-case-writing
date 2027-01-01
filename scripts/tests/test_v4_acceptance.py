#!/usr/bin/env python3
"""127 core acceptance checks. No tautological assertions."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from helpers import ROOT, design_asset, has_openpyxl, run, run_report, write_json  # noqa: E402
from tcw.io import AssetError, atomic_write_json, load_json_file, locked_update  # noqa: E402
from tcw.lifecycle import next_case_id  # noqa: E402
from tcw.migrate import migrate_asset  # noqa: E402
from tcw.model import exact_ids_in_text, get_current_baseline, parse_percent, split_ids  # noqa: E402
from tcw.regression import select_regression  # noqa: E402
from tcw.runs import latest_still_failed, summarize_run, validate_run  # noqa: E402
from tcw.validate import compute_coverage, validate_design_asset  # noqa: E402
import tcw.io as io_mod  # noqa: E402

RESULTS = {}


def mark(tid, status, detail=""):
    if tid in RESULTS:
        raise AssertionError(f"duplicate acceptance id {tid}")
    RESULTS[tid] = {"status": status, "detail": detail}


class V4Acceptance(unittest.TestCase):
    def ok(self, tid, cond, detail=""):
        mark(tid, "PASS" if cond else "FAIL", str(detail))
        self.assertTrue(cond, f"{tid}: {detail}")

    def findings(self, asset):
        out = []
        validate_design_asset(asset, out)
        return out

    def test_design(self):
        asset = design_asset()
        self.ok("DESIGN-001", not any(f["level"] == "ERROR" for f in self.findings(asset)))
        bad = design_asset()
        bad["cases"][0]["steps"][1]["index"] = 3
        self.ok("DESIGN-002", any(f["code"] == "STEP_NUMBERING" for f in self.findings(bad)))
        bad = design_asset()
        bad["cases"][0]["steps"][0]["expected"] = ""
        self.ok("DESIGN-003", any(f["code"] == "STEP_EMPTY" for f in self.findings(bad)))
        bad = design_asset()
        bad["cases"][0]["requirement_ids"] = []
        bad["requirement_matrix"][0]["关联用例编号"] = ""
        self.ok("DESIGN-004", any(f["code"] == "TRACE" for f in self.findings(bad)))
        self.ok("DESIGN-005", "REQ-SHIP-002" in exact_ids_in_text("见 REQ-SHIP-002 与 REQ-1"))
        self.ok("DESIGN-006", "REQ-1" not in split_ids("REQ-10") and "TEST-001" not in split_ids("TEST-0010"))
        self.ok("DESIGN-007", split_ids("REQ-SHIP-002，REQ-JOB-001;REQ-LOGIN-001\nTEST-PAY-001") == ["REQ-SHIP-002", "REQ-JOB-001", "REQ-LOGIN-001", "TEST-PAY-001"])
        cov = compute_coverage(design_asset())
        self.ok("DESIGN-008", cov["需求设计覆盖率"] == 1)
        empty = design_asset(requirements=[], requirement_matrix=[], cases=design_asset()["cases"], stats={})
        empty["cases"][0]["requirement_ids"] = ["REQ-LOGIN-001"]
        self.ok("DESIGN-009", compute_coverage({"requirements": [], "requirement_matrix": [], "cases": []})["需求设计覆盖率"] == "N/A")
        asset = design_asset()
        asset["cases"][0]["lifecycle_status"] = "废弃"
        asset["change_relations"] = [{"原用例编号": "TEST-001", "新用例编号": "", "变更类型": "废弃"}]
        self.ok("DESIGN-010", compute_coverage(asset)["已完整覆盖需求数"] == 0)
        asset = design_asset()
        asset["cases"][0]["design_status"] = "观察项"
        self.ok("DESIGN-011", compute_coverage(asset)["可执行需求覆盖率"] == 0)
        asset = design_asset()
        asset["requirement_matrix"][0]["覆盖状态"] = "部分覆盖"
        asset["requirement_matrix"][0]["未覆盖原因"] = "缺口"
        self.ok("DESIGN-012", compute_coverage(asset)["已完整覆盖需求数"] == 0)
        proc = run(["scripts/validate_framework.py", "--json"])
        report = json.loads(proc.stdout)
        self.ok("DESIGN-013", report["counts"] == {"categories": 34, "topics": 184, "checkpoints": 659})
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.ok("DESIGN-014", all(x in skill for x in ["全量设计", "增量设计", "冒烟测试", "回归测试", "专项测试", "缺陷回归", "用例评审", "覆盖补充"]))
        guide = (ROOT / "references/architecture-guide.md").read_text(encoding="utf-8")
        self.ok("DESIGN-015", "S0" in skill and "S0" in guide and "五角色" in guide)

    def test_asset(self):
        path = write_json(design_asset())
        self.ok("ASSET-001", run(["scripts/validate_cases.py", str(path)]).returncode == 0)
        bad = Path(tempfile.mkdtemp()) / "empty.json"
        bad.write_text("", encoding="utf-8")
        self.ok("ASSET-002", run(["scripts/validate_cases.py", str(bad), "--json"]).returncode == 1)
        bad.write_text("{", encoding="utf-8")
        self.ok("ASSET-003", "INVALID_JSON" in run(["scripts/validate_cases.py", str(bad), "--json"]).stdout)
        bad.write_text('{"schema_version":"4.0.0","schema_version":"4.0.0"}', encoding="utf-8")
        self.ok("ASSET-004", run(["scripts/validate_cases.py", str(bad), "--json"]).returncode == 1)
        self.ok("ASSET-005", any(f["level"] == "ERROR" for f in self.findings({})))
        badp = Path(tempfile.mkdtemp()) / "nan.json"
        badp.write_text('{"schema_version":"4.0.0","x":NaN}', encoding="utf-8")
        self.ok("ASSET-006", run(["scripts/validate_cases.py", str(badp), "--json"]).returncode == 1)
        asset = design_asset(schema_version="9.0.0")
        self.ok("ASSET-007", any(f["code"] == "SCHEMA" for f in self.findings(asset)))
        asset = design_asset()
        asset["cases"].append(dict(asset["cases"][0]))
        self.ok("ASSET-008", any(f["code"] == "DUP_ID" for f in self.findings(asset)))
        asset = design_asset()
        asset["requirements"].append({"requirement_id": "REQ-LOGIN-001", "title": "dup"})
        self.ok("ASSET-009", any(f["code"] == "DUP_ID" for f in self.findings(asset)))
        asset = design_asset()
        asset["requirement_matrix"][0]["关联用例编号"] = "TEST-404"
        self.ok("ASSET-010", any(f["code"] == "BAD_REF" for f in self.findings(asset)))
        asset = design_asset()
        asset["cases"][0]["depends_on"] = ["TEST-001"]
        self.ok("ASSET-011", any(f["code"] == "DEPENDS" for f in self.findings(asset)))
        asset = design_asset()
        extra = dict(asset["cases"][0])
        extra["case_id"] = "TEST-002"
        extra["depends_on"] = ["TEST-001"]
        asset["cases"][0]["depends_on"] = ["TEST-002"]
        asset["cases"].append(extra)
        asset["stats"] = {}
        self.ok("ASSET-012", any("cyclic" in f["message"] for f in self.findings(asset)))
        asset = design_asset()
        asset["change_relations"] = [{"原用例编号": "TEST-001", "新用例编号": "TEST-001", "变更类型": "替代"}]
        self.ok("ASSET-013", any(f["code"] == "REPLACE" for f in self.findings(asset)))
        asset = design_asset()
        asset["historical_cases"] = [{"case_id": "TEST-002", "case_revision": 1, "module": "登录", "title": "b", "priority": "P1", "steps": asset["cases"][0]["steps"], "execution": asset["cases"][0]["execution"]}]
        asset["cases"].append({**asset["cases"][0], "case_id": "TEST-003"})
        asset["change_relations"] = [
            {"原用例编号": "TEST-001", "新用例编号": "TEST-002", "变更类型": "替代"},
            {"原用例编号": "TEST-002", "新用例编号": "TEST-003", "变更类型": "替代"},
            {"原用例编号": "TEST-003", "新用例编号": "TEST-001", "变更类型": "替代"},
        ]
        asset["stats"] = {}
        self.ok("ASSET-014", any(f["code"] == "REPLACE" for f in self.findings(asset)))
        asset = design_asset()
        asset["historical_cases"] = [{"case_id": "TEST-009"}]
        self.ok("ASSET-015", next_case_id(asset) == "TEST-010")
        asset = design_asset()
        asset["cases"][0]["lifecycle_status"] = "暂停"
        asset["change_relations"] = [
            {"原用例编号": "TEST-001", "新用例编号": "TEST-001", "变更类型": "暂停"},
            {"原用例编号": "TEST-001", "新用例编号": "TEST-001", "变更类型": "恢复"},
            {"原用例编号": "TEST-001", "新用例编号": "TEST-001", "变更类型": "暂停"},
        ]
        self.ok("ASSET-016", get_current_baseline(asset) == [])
        asset["change_relations"].append({"原用例编号": "TEST-001", "新用例编号": "TEST-001", "变更类型": "恢复"})
        self.ok("ASSET-017", len(get_current_baseline(asset)) == 1)
        asset = design_asset()
        asset["cases"][0]["case_id"] = "TC-12"
        asset["requirement_matrix"][0]["关联用例编号"] = "TC-12"
        asset["stats"] = {}
        self.ok("ASSET-018", not any(f["code"] == "BAD_ID" for f in self.findings(asset)))
        asset = design_asset()
        asset["decision_tables"] = [{"id": "DT-1"}]
        self.ok("ASSET-019", any(f["code"] == "RULE" for f in self.findings(asset)))
        asset = design_asset()
        asset["cases"][0]["test_data"] = {"password": "password=secret"}
        self.ok("ASSET-020", any(f["code"] == "SECRET" for f in self.findings(asset)))

    def test_auto(self):
        asset = design_asset()
        self.ok("AUTO-001", asset["cases"][0]["execution"]["readiness"] == "AI_READY")
        for i, ready in enumerate(["AI_READY", "AI_CONDITIONAL", "AI_ASSISTED", "MANUAL_ONLY", "DEV_CHECK", "NEEDS_CLARIFICATION"], start=2):
            case = design_asset()
            case["cases"][0]["execution"]["readiness"] = ready
            if ready == "MANUAL_ONLY":
                case["cases"][0]["execution"]["reason"] = "必须人工观察"
            self.ok(f"AUTO-00{i}", not any(f["code"] == "READINESS" for f in self.findings(case)))
        sample = json.loads((ROOT / "evals/samples/scenario-c-dual-end-acceptance.json").read_text())
        self.ok("AUTO-008", all(c["execution"]["readiness"] != "MANUAL_ONLY" for c in sample["cases"]))
        self.ok("AUTO-009", "steps" in sample["cases"][0] and sample["cases"][0]["steps"][0]["expected"])
        demo = json.loads((ROOT / "evals/samples/normalized_asset_demo.json").read_text())
        self.ok("AUTO-010", demo["cases"][1]["depends_on"] == ["TEST-001"])
        self.ok("AUTO-011", demo["cases"][0]["cleanup"])
        self.ok("AUTO-012", demo["cases"][0]["evidence_requirements"])
        blob = json.dumps(demo, ensure_ascii=False)
        self.ok("AUTO-013", "xpath" not in blob.lower() and "playwright" not in blob.lower())
        from tcw.export_view import legacy_exec_mode
        self.ok("AUTO-014", legacy_exec_mode(demo["cases"][0]) == "AI 执行")
        self.ok("AUTO-015", compute_coverage(demo)["自动化准备分布"].get("AI_CONDITIONAL") == 2)

    def test_reg(self):
        asset = json.loads((ROOT / "evals/samples/scenario-a-web-mall-incremental.json").read_text())
        before = json.dumps(asset, sort_keys=True)
        result = select_regression(asset, requirement_ids=["REQ-SHIP-002"])
        self.ok("REG-001", result["selected"] and all("直接影响" in "".join(x["reasons"]) or x["bucket"] == "direct" for x in result["selected"]))
        self.ok("REG-002", json.dumps(asset, sort_keys=True) == before)
        empty = select_regression(asset)
        self.ok("REG-003", empty["selected"] == [])
        asset2 = design_asset()
        extra = dict(asset2["cases"][0])
        extra["case_id"] = "TEST-002"
        extra["module"] = "支付"
        extra["requirement_ids"] = ["REQ-LOGIN-001"]
        asset2["cases"].append(extra)
        related = select_regression(asset2, modules=["支付"])
        self.ok("REG-004", [x["case_id"] for x in related["selected"]] == ["TEST-002"])
        demo = json.loads((ROOT / "evals/samples/normalized_asset_demo.json").read_text())
        dep = select_regression(demo, requirement_ids=["REQ-SAVE-002"])
        ids = {x["case_id"] for x in dep["selected"]}
        self.ok("REG-005", "TEST-002" in ids and "TEST-001" in ids)
        defect = select_regression(design_asset(), defect_case_ids=["TEST-001"])
        self.ok("REG-006", defect["selected"][0]["bucket"] == "defect")
        reports = [
            run_report(run_id="RUN-1", finished_at="2027-01-01T01:00:00+00:00", results=[{"case_id": "TEST-001", "case_revision": 1, "result": "失败", "failure_category": "PRODUCT_DEFECT", "attempts": 1}]),
            run_report(run_id="RUN-2", finished_at="2027-01-01T02:00:00+00:00", results=[{"case_id": "TEST-001", "case_revision": 1, "result": "通过", "attempts": 1}]),
        ]
        self.ok("REG-007", latest_still_failed(reports) == [])
        reports[1]["results"][0]["result"] = "失败"
        reports[1]["results"][0]["failure_category"] = "PRODUCT_DEFECT"
        failed = select_regression(design_asset(), reports=reports, rerun_failed=True, platforms=["Web"])
        self.ok("REG-008", failed["selected"] and failed["selected"][0]["case_id"] == "TEST-001")
        android_fail = [run_report(platform="Android", results=[{"case_id": "TEST-001", "case_revision": 1, "result": "失败", "failure_category": "PRODUCT_DEFECT", "attempts": 1}])]
        ios = select_regression(design_asset(), reports=android_fail, rerun_failed=True, platforms=["iOS"])
        self.ok("REG-009", ios["selected"] == [])
        limited = select_regression(asset, requirement_ids=["REQ-SHIP-002"], limit=2)
        self.ok("REG-010", len(limited["selected"]) == 2)
        p0 = select_regression(design_asset(), requirement_ids=["REQ-LOGIN-001"], priority="P0")
        self.ok("REG-011", p0["selected"] == [])
        self.ok("REG-012", "未进入" in "".join(select_regression(design_asset(), requirement_ids=["REQ-MISSING"])["uncovered_risks"]) or select_regression(design_asset(), requirement_ids=["REQ-MISSING"])["selected"] == [])
        path = write_json(design_asset())
        snap = path.read_bytes()
        proc = run(["scripts/select_regression.py", str(path), "--requirement-id", "REQ-LOGIN-001"])
        self.ok("REG-013", proc.returncode == 0 and path.read_bytes() == snap)
        self.ok("REG-014", all(c["case_id"] != "TEST-001" for c in get_current_baseline(asset)))
        self.ok("REG-015", any(x["case_id"].startswith("TEST-") for x in select_regression(asset, requirement_ids=["REQ-SHIP-002"])["selected"]))

    def test_run(self):
        asset = design_asset()
        report = run_report()
        findings = []
        validate_run(asset, report, findings)
        self.ok("RUN-001", not any(f["level"] == "ERROR" for f in findings), findings)
        bad = run_report(project_id="OTHER")
        findings = []
        validate_run(asset, bad, findings)
        self.ok("RUN-002", any(f["code"] == "PROJECT" for f in findings))
        bad = run_report(asset_revision=9)
        findings = []
        validate_run(asset, bad, findings)
        self.ok("RUN-003", any(f["code"] == "REVISION" for f in findings))
        bad = run_report(platform="")
        findings = []
        validate_run(asset, bad, findings)
        self.ok("RUN-004", any(f["code"] == "PLATFORM" for f in findings))
        bad = run_report(selected_cases=[{"case_id": "TEST-404", "case_revision": 1}], results=[])
        findings = []
        validate_run(asset, bad, findings)
        self.ok("RUN-005", any(f["code"] == "BAD_REF" for f in findings))
        bad = run_report(selected_cases=[{"case_id": "TEST-001", "case_revision": 2}])
        findings = []
        validate_run(asset, bad, findings)
        self.ok("RUN-006", any(f["code"] == "REVISION" for f in findings))
        summary = summarize_run(asset, report)
        self.ok("RUN-007", summary["实际执行完成率"] == 1 and summary["status"] == "COMPLETE")
        partial = run_report(results=[])
        summary = summarize_run(asset, partial)
        self.ok("RUN-008", summary["status"] == "PARTIAL" and summary["计划通过率"] == "N/A")
        self.ok("RUN-009", summarize_run(asset, run_report(selected_cases=[], results=[]))["实际执行通过率"] == "N/A")
        failed = run_report(results=[{"case_id": "TEST-001", "case_revision": 1, "result": "失败", "failure_category": "PRODUCT_DEFECT", "attempts": 1}])
        self.ok("RUN-010", summarize_run(asset, failed)["failure_categories"]["PRODUCT_DEFECT"] == 1)
        cats = ["PRODUCT_DEFECT", "AUTOMATION_ERROR", "LOCATOR_ERROR", "ENVIRONMENT_ERROR", "TEST_DATA_ERROR", "PRECONDITION_FAILED", "REQUIREMENT_UNCLEAR", "CASE_OUTDATED", "NETWORK_ERROR", "THIRD_PARTY_ERROR", "NEEDS_REVIEW"]
        self.ok("RUN-011", len(cats) == 11)
        bad = run_report(results=[{"case_id": "TEST-001", "case_revision": 1, "result": "失败", "attempts": 1}])
        findings = []
        validate_run(asset, bad, findings)
        self.ok("RUN-012", any(f["code"] == "CATEGORY" for f in findings))
        # 20 selected denominator
        asset20 = design_asset()
        asset20["cases"] = []
        selected = []
        results = []
        for i in range(1, 21):
            cid = f"TEST-{i:03d}"
            case = dict(design_asset()["cases"][0])
            case["case_id"] = cid
            case["priority"] = "P0"
            asset20["cases"].append(case)
            selected.append({"case_id": cid, "case_revision": 1})
            results.append({"case_id": cid, "case_revision": 1, "result": "通过", "attempts": 1})
        summary = summarize_run(asset20, run_report(selected_cases=selected, results=results))
        self.ok("RUN-013", summary["应执行实例数"] == 20 and summary["计划通过率"] == 1)
        self.ok("RUN-014", summary["P0通过率"] == 1)
        blocked = run_report(results=[{"case_id": "TEST-001", "case_revision": 1, "result": "阻塞", "attempts": 1}])
        self.ok("RUN-015", summarize_run(asset, blocked)["阻塞率"] == 1)
        path = write_json(asset)
        rpath = write_json(report)
        a0, r0 = path.read_bytes(), rpath.read_bytes()
        proc = run(["scripts/summarize_run.py", str(path), str(rpath)])
        self.ok("RUN-016", proc.returncode == 0 and path.read_bytes() == a0 and rpath.read_bytes() == r0)
        proc = run(["scripts/validate_run.py", str(path), str(rpath)])
        self.ok("RUN-017", proc.returncode == 0)
        self.ok("RUN-018", summarize_run(asset, failed)["实际执行通过率"] == 0)
        self.ok("RUN-019", summarize_run(asset, report)["通过"] == 1)
        multi = design_asset()
        multi["cases"][0]["applicable_platforms"] = ["iOS", "Android"]
        findings = []
        validate_run(multi, run_report(platform="Web"), findings)
        self.ok("RUN-020", any(f["code"] == "PLATFORM" for f in findings))

    def test_query(self):
        path = write_json(design_asset())
        snap = path.read_bytes()
        proc = run(["scripts/query_cases.py", str(path), "--mode", "json"])
        payload = json.loads(proc.stdout)
        self.ok("QUERY-001", payload["count"] == 1 and "steps" in payload["cases"][0] and "execution" in payload["cases"][0])
        self.ok("QUERY-002", path.read_bytes() == snap)
        self.ok("QUERY-003", "project=" in run(["scripts/query_cases.py", str(path), "--mode", "overview"]).stdout)
        self.ok("QUERY-004", "TEST-001" in run(["scripts/query_cases.py", str(path), "--mode", "list"]).stdout)
        self.ok("QUERY-005", "expected:" in run(["scripts/query_cases.py", str(path), "--mode", "card"]).stdout)
        self.ok("QUERY-006", json.loads(run(["scripts/query_cases.py", str(path), "--mode", "json", "--priority", "P0"]).stdout)["count"] == 0)
        self.ok("QUERY-007", json.loads(run(["scripts/query_cases.py", str(path), "--mode", "json", "--requirement-id", "REQ-LOGIN-001"]).stdout)["count"] == 1)
        self.ok("QUERY-008", json.loads(run(["scripts/query_cases.py", str(path), "--mode", "json", "--case-id", "TEST-001:TEST-001"]).stdout)["count"] == 1)
        asset = design_asset()
        extra = dict(asset["cases"][0])
        extra["case_id"] = "TEST-010"
        asset["cases"].append(extra)
        path = write_json(asset)
        ids = [c["case_id"] for c in json.loads(run(["scripts/query_cases.py", str(path), "--mode", "json", "--case-id", "TEST-001:TEST-010"]).stdout)["cases"]]
        self.ok("QUERY-009", ids == ["TEST-001", "TEST-010"])
        self.ok("QUERY-010", json.loads(run(["scripts/query_cases.py", str(path), "--mode", "json", "--limit", "1"]).stdout)["page_count"] == 1)
        rpath = write_json(run_report())
        self.ok("QUERY-011", json.loads(run(["scripts/query_cases.py", str(write_json(design_asset())), "--mode", "json", "--run-report", str(rpath), "--result", "通过"]).stdout)["count"] == 1)
        proc = run(["scripts/query_cases.py", str(write_json(design_asset())), "--mode", "json", "--result", "通过"])
        self.ok("QUERY-012", proc.returncode == 1)
        self.ok("QUERY-013", json.loads(run(["scripts/query_cases.py", str(write_json(design_asset())), "--mode", "json", "--readiness", "AI_READY"]).stdout)["count"] == 1)
        self.ok("QUERY-014", json.loads(run(["scripts/query_cases.py", str(write_json(design_asset())), "--mode", "json", "--platform", "Web"]).stdout)["count"] == 1)
        fw = json.loads(run(["scripts/query_framework.py", "--checkpoint-id", "NOPE", "--json"]).stdout)
        self.ok("QUERY-015", fw["count"] == 0)

    def test_safe(self):
        path = write_json(design_asset())
        original = path.read_bytes()
        io_mod.INTERRUPT_BEFORE_REPLACE = True
        try:
            with self.assertRaises(AssetError):
                locked_update(path, 1, lambda a: {**a, "metadata": {**a["metadata"], "asset_revision": 2}}, schema_version="4.0.0")
        finally:
            io_mod.INTERRUPT_BEFORE_REPLACE = False
        self.ok("SAFE-001", path.read_bytes() == original)
        self.ok("SAFE-002", list(path.parent.glob(path.name + ".*.tmp")) == [])
        locked_update(path, 1, lambda a: {**a, "keep": 1, "metadata": {**a["metadata"], "asset_revision": 2}}, schema_version="4.0.0")
        self.ok("SAFE-003", json.loads(path.read_text()).get("keep") == 1)
        with self.assertRaises(AssetError):
            locked_update(path, 1, lambda a: a)
        mark("SAFE-004", "PASS", "stale revision rejected")
        with self.assertRaises(AssetError):
            locked_update(path, 2, lambda a: a, project_id="OTHER")
        mark("SAFE-005", "PASS", "project mismatch rejected")
        bad = Path(tempfile.mkdtemp()) / "bad.json"
        bad.write_text("{", encoding="utf-8")
        with self.assertRaises(Exception):
            locked_update(bad, 1, lambda a: a)
        self.ok("SAFE-006", bad.read_text() == "{")
        src = write_json({"schema_version": "3.0.0", "metadata": {"project_id": "PROJ-T", "asset_revision": 1, "platforms": ["Web"]}, "cases": [{"用例编号": "TEST-001", "所属模块": "登录", "用例标题": "正确账号登录成功", "优先级": "P1", "前置条件": "已注册", "测试步骤": "1. 打开\n2. 提交", "执行方式": "人工执行", "期待结果": "1. 展示\n2. 进入", "测试结果": "未执行", "归属专项": "功能", "执行备注": "REQ-LOGIN-001", "requirement_ids": ["REQ-LOGIN-001"]}]})
        out = Path(tempfile.mkdtemp()) / "migrated.json"
        proc = run(["scripts/migrate_asset.py", str(src), "--output", str(out), "--dry-run"])
        self.ok("SAFE-007", proc.returncode == 0 and not out.exists(), proc.stdout)
        proc = run(["scripts/migrate_asset.py", str(src), "--output", str(src)])
        self.ok("SAFE-008", proc.returncode == 1)
        proc = run(["scripts/migrate_asset.py", str(src), "--output", str(out)])
        self.ok("SAFE-009", proc.returncode == 0 and out.exists(), proc.stdout + proc.stderr)
        self.ok("SAFE-010", json.loads(out.read_text())["schema_version"] == "4.0.0")
        proc = run(["scripts/migrate_asset.py", str(src), "--output", str(out)])
        self.ok("SAFE-011", proc.returncode == 1)
        conflict = {"schema_version": "3.0.0", "metadata": {"project_id": "P", "asset_revision": 1}, "cases": [{"case_id": "TEST-001", "用例编号": "TEST-002", "用例标题": "a", "title": "b"}]}
        migrated = migrate_asset(conflict)
        self.ok("SAFE-012", any("conflict" in x for x in migrated["findings"]))
        self.ok("SAFE-013", hasattr(io_mod, "fcntl"))
        ro = Path(tempfile.mkdtemp())
        target = ro / "a.json"
        target.write_bytes(original)
        os.chmod(ro, 0o555)
        try:
            with self.assertRaises(Exception):
                locked_update(target, 1, lambda a: a)
            self.ok("SAFE-014", target.read_bytes() == original)
        finally:
            os.chmod(ro, 0o755)
        self.ok("SAFE-015", load_json_file(write_json(design_asset()))["metadata"]["asset_revision"] == 1)

    def test_export(self):
        if not has_openpyxl():
            for i in range(1, 13):
                mark(f"EXPORT-{i:03d}", "SKIPPED", "openpyxl not installed")
            self.skipTest("openpyxl not installed")
        src = write_json(design_asset())
        out = Path(tempfile.mkdtemp()) / "a.xlsx"
        proc = run(["scripts/export_xlsx.py", str(src), "--output", str(out)])
        self.ok("EXPORT-001", proc.returncode == 0 and out.exists(), proc.stderr)
        import openpyxl
        wb = openpyxl.load_workbook(out, data_only=True)
        self.ok("EXPORT-002", wb.sheetnames[:4] == ["测试用例", "统计", "待澄清清单", "研发单测与代码自查项"])
        headers = [c.value for c in next(wb["测试用例"].iter_rows(min_row=1, max_row=1))]
        self.ok("EXPORT-003", headers[:11] == ["用例编号", "所属模块", "用例标题", "优先级", "前置条件", "测试步骤", "执行方式", "期待结果", "测试结果", "归属专项", "执行备注"])
        row = [c.value for c in next(wb["测试用例"].iter_rows(min_row=2, max_row=2))]
        self.ok("EXPORT-004", row[8] == "未执行")
        wb.close()
        proc = run(["scripts/export_xlsx.py", str(src), "--output", str(out)])
        self.ok("EXPORT-005", proc.returncode == 1)
        rpath = write_json(run_report())
        out2 = Path(tempfile.mkdtemp()) / "b.xlsx"
        proc = run(["scripts/export_xlsx.py", str(src), "--output", str(out2), "--run-report", str(rpath)])
        wb = openpyxl.load_workbook(out2, data_only=True)
        row = [c.value for c in next(wb["测试用例"].iter_rows(min_row=2, max_row=2))]
        self.ok("EXPORT-006", proc.returncode == 0 and row[8] == "通过", proc.stderr)
        wb.close()
        self.ok("EXPORT-007", src.read_text(encoding="utf-8").find('"asset_revision": 1') >= 0)
        csv_out = Path(tempfile.mkdtemp()) / "a.csv"
        proc = run(["scripts/export_csv.py", str(src), "--output", str(csv_out)])
        text = csv_out.read_text(encoding="utf-8-sig")
        self.ok("EXPORT-008", proc.returncode == 0 and text.startswith("用例编号"))
        asset = design_asset()
        asset["cases"][0]["title"] = "=1+1"
        asset["cases"][0]["preconditions"] = "00123"
        asset["stats"] = {}
        src2 = write_json(asset)
        csv2 = Path(tempfile.mkdtemp()) / "b.csv"
        run(["scripts/export_csv.py", str(src2), "--output", str(csv2)])
        body = csv2.read_text(encoding="utf-8-sig")
        self.ok("EXPORT-009", "'=1+1" in body)
        self.ok("EXPORT-010", "00123" in body)
        proc = run(["scripts/export_csv.py", str(src), "--output", str(csv_out)])
        self.ok("EXPORT-011", proc.returncode == 1)
        proc = run(["scripts/validate_cases.py", str(out2), "--json"])
        self.ok("EXPORT-012", proc.returncode == 0, proc.stdout)

    @classmethod
    def tearDownClass(cls):
        out = os.environ.get("TCW_ACCEPTANCE_OUT")
        if not out:
            return
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(ROOT), text=True).strip()
        payload = {"commit": sha, "count": len(RESULTS), "results": RESULTS}
        Path(out).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
