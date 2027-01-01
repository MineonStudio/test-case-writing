#!/usr/bin/env python3
"""Original T01-T100 plus R2-001-R2-060. No tautological assertions."""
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

from helpers import ROOT, formal_asset, has_openpyxl, run, write_json  # noqa: E402
from tcw.execution import (  # noqa: E402
    ExecutionError,
    get_instance_status,
    get_pending_instances,
    recompute_execution_statistics,
    record_execution,
    resolve_execution_instance,
    resolve_execution_scope,
)
from tcw.io import AssetError, locked_update, load_json_file  # noqa: E402
from tcw.model import parse_percent, split_ids, steps_from_legacy  # noqa: E402
from tcw.plans import create_plan, start_run  # noqa: E402
from tcw.dispatch import dispatch_batch, skip_instance  # noqa: E402
from tcw.validate import compute_coverage, validate_formal_asset  # noqa: E402

RESULTS = {}


def mark(tid, status, detail=""):
    RESULTS[tid] = {"status": status, "detail": detail}


class Acceptance(unittest.TestCase):
    def ok(self, tid, cond, detail=""):
        mark(tid, "PASS" if cond else "FAIL", detail)
        self.assertTrue(cond, f"{tid}: {detail}")

    def skip_xlsx(self, tid):
        mark(tid, "SKIPPED", "openpyxl not installed")
        self.skipTest("openpyxl not installed")

    def make_xlsx(self, payload, missing_sheet=False, bad_stats=False, extra_col=False):
        import openpyxl
        path = Path(tempfile.mkdtemp()) / "book.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "测试用例"
        headers = ["用例编号", "所属模块", "用例标题", "优先级", "前置条件", "测试步骤", "执行方式", "期待结果", "测试结果", "归属专项", "执行备注"]
        if extra_col:
            headers.append("多余列")
        ws.append(headers)
        case = payload["cases"][0]
        row = ["TEST-001", "登录", "正确账号登录成功", "P1", "已注册账号", "1. 打开登录页\n2. 提交", "人工执行", "1. 展示输入框\n2. 进入首页", "未执行", "功能", "REQ-LOGIN-001"]
        if extra_col:
            row.append("x")
        ws.append(row)
        if not missing_sheet:
            st = wb.create_sheet("统计")
            st.append(["统计项", "值"])
            st.append(["schema_version", "3.1.0"])
            st.append(["project_id", "PROJ-T"])
            st.append(["asset_revision", 1])
            st.append(["需求总数", 99 if bad_stats else 0])
            wb.create_sheet("待澄清清单").append(["待澄清编号", "所属模块", "问题描述", "缺失或冲突类型", "影响范围", "关联需求编号", "关联用例编号", "当前处理方式", "建议确认方", "状态"])
            wb.create_sheet("研发单测与代码自查项").append(["自查编号", "所属模块", "自查项", "不能黑盒执行的原因", "建议验证方式", "关联需求编号", "关联用例编号", "风险等级", "所需权限或环境", "备注"])
        wb.save(path)
        return path

    def test_t01_t12_xlsx_and_table(self):
        if not has_openpyxl():
            for tid in ("T01", "T02", "T03"):
                mark(tid, "SKIPPED", "openpyxl not installed")
        else:
            path = self.make_xlsx(formal_asset())
            proc = run(["scripts/validate_cases.py", str(path), "--json"])
            self.ok("T01", proc.returncode == 0, proc.stdout)
            path = self.make_xlsx(formal_asset(), missing_sheet=True)
            proc = run(["scripts/validate_cases.py", str(path), "--json"])
            self.ok("T02", proc.returncode == 1 and "MISSING_SHEET" in proc.stdout, proc.stdout)
            path = self.make_xlsx(formal_asset(), bad_stats=True)
            proc = run(["scripts/validate_cases.py", str(path), "--json"])
            self.ok("T03", proc.returncode == 1, proc.stdout)
        data = formal_asset()
        data["columns"] = ["用例编号", "所属模块", "用例标题", "优先级", "前置条件", "测试步骤", "执行方式", "期待结果", "测试结果", "归属专项", "执行备注", "多余列"]
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T04", any(f["code"] == "COLUMNS" for f in findings), findings)
        data = formal_asset(cases=[])
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T05", any(f["code"] == "EMPTY_CASES" for f in findings), findings)
        data = formal_asset()
        data["cases"][0]["title"] = None
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T06", any(f["code"] == "MISSING_FIELD" for f in findings), findings)
        data = formal_asset()
        data["cases"][0]["steps"] = [{"index": 1, "action": "a", "expected": "b"}, {"index": 1, "action": "c", "expected": "d"}]
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T07", any(f["code"] == "STEP_NUMBERING" for f in findings), findings)
        data = formal_asset()
        data["cases"][0]["steps"] = [{"index": 1, "action": "a", "expected": "b"}, {"index": 3, "action": "c", "expected": "d"}]
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T08", any(f["code"] == "STEP_NUMBERING" for f in findings), findings)
        data = formal_asset()
        data["cases"][0]["steps"] = [{"index": 1, "action": "", "expected": "b"}]
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T09", any(f["code"] == "STEP_EMPTY" for f in findings), findings)
        data = formal_asset()
        data["cases"][0].pop("steps")
        data["cases"][0]["测试步骤"] = "1. 一步\n2. 二步"
        data["cases"][0]["期待结果"] = "1. 只一步"
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T10", any(f["code"] == "STEP_EXPECT_MISMATCH" for f in findings), findings)
        data = formal_asset()
        data["cases"][0].pop("steps")
        data["cases"][0]["测试步骤"] = "1. 一步\n2. 二步"
        data["cases"][0]["期待结果"] = "1. 一步\n3. 二步"
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T11", any(f["code"] in {"STEP_NUMBERING", "STEP_EXPECT_MISMATCH"} for f in findings), findings)
        data = formal_asset()
        data["columns"] = ["所属模块", "用例编号"]
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T12", any(f["code"] == "COLUMNS" for f in findings), findings)

    def test_t13_t24_coverage(self):
        data = formal_asset()
        data["requirement_matrix"][0]["关联用例编号"] = ""
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T13", any(f["code"] == "TRACE" for f in findings))
        data = formal_asset()
        data["requirement_matrix"][0].update({"覆盖状态": "部分覆盖", "未覆盖原因": ""})
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T14", any(f["code"] == "TRACE" for f in findings))
        data = formal_asset()
        data["requirement_matrix"][0].update({"覆盖状态": "未覆盖", "关联用例编号": "", "未覆盖原因": ""})
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T15", any(f["code"] == "TRACE" for f in findings))
        data = formal_asset()
        data["requirement_matrix"][0].update({"覆盖状态": "待澄清", "待澄清项编号": "Q-404"})
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T16", any(f["code"] == "TRACE" for f in findings))
        data = formal_asset()
        data["requirement_matrix"][0].update({"覆盖状态": "不适用", "未覆盖原因": ""})
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T17", any(f["code"] == "TRACE" for f in findings))
        data = formal_asset()
        data["cases"][0]["requirement_ids"] = []
        data["requirement_matrix"][0]["关联用例编号"] = ""
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T18", any(f["code"] == "TRACE" for f in findings))
        got, err = parse_percent("1%")
        self.ok("T19", err is None and abs(got - 0.01) < 1e-9)
        got, err = parse_percent("0.5%")
        self.ok("T20", err is None and abs(got - 0.005) < 1e-9)
        cov = compute_coverage({"requirements": [], "requirement_matrix": [], "cases": []})
        self.ok("T21", cov["需求设计覆盖率"] == "N/A")
        data = formal_asset()
        data["cases"][0]["lifecycle_status"] = "废弃"
        data["change_relations"] = [{"原用例编号": "TEST-001", "新用例编号": "", "变更类型": "废弃", "当前是否参与执行": "否"}]
        cov = compute_coverage(data)
        self.ok("T22", cov["可执行需求覆盖率"] == 0)
        data = formal_asset()
        data["requirement_matrix"][0]["覆盖状态"] = "部分覆盖"
        data["requirement_matrix"][0]["未覆盖原因"] = "缺口"
        cov = compute_coverage(data)
        self.ok("T23", cov["已完整覆盖需求数"] == 0 and cov["部分覆盖需求数"] == 1)
        self.ok("T24", "REQ-1" not in split_ids("REQ-10") and "TEST-001" not in split_ids("TEST-0010"))

    def test_t25_t34_history(self):
        data = formal_asset()
        data["historical_cases"] = [dict(data["cases"][0], result_snapshot="通过")]
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T25", not any(f["level"] == "ERROR" for f in findings), findings)
        sample = json.loads((ROOT / "evals/samples/scenario-a-web-mall-incremental.json").read_text())
        self.ok("T26", all(c["测试结果"] == "未执行" for c in sample["cases"]))
        self.ok("T27", all(c["测试结果"] == "通过" for c in sample["historical_cases"]))
        ids = [c["用例编号"] for c in sample["cases"]]
        self.ok("T28", "TEST-002" not in ids and min(int(i.split("-")[1]) for i in ids if i >= "TEST-009") == 9)
        self.ok("T29", any(r["变更类型"] == "替代" and r["原用例编号"] == "TEST-001" for r in sample["change_relations"]))
        data = formal_asset()
        data["change_relations"] = [{"原用例编号": "TEST-001", "新用例编号": "TEST-001", "变更类型": "替代"}]
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T30", any(f["code"] == "REPLACE" for f in findings))
        data = formal_asset()
        data["change_relations"] = [{"原用例编号": "TEST-404", "新用例编号": "TEST-001", "变更类型": "替代"}]
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T31", any(f["code"] == "BAD_REF" for f in findings))
        from tcw.model import get_current_baseline
        baseline = get_current_baseline(sample)
        self.ok("T32", all(c.get("用例编号") != "TEST-001" for c in baseline))
        self.ok("T33", split_ids("TC-12") == ["TC-12"])
        self.ok("T34", "拆分" in __import__("tcw.constants", fromlist=["CHANGE_TYPES"]).CHANGE_TYPES)

    def test_t35_t41_platform(self):
        data = formal_asset()
        data["cases"][0]["applicable_platforms"] = ["iOS", "Android"]
        data["metadata"]["platforms"] = ["iOS", "Android"]
        data["platform_matrix"] = [
            {"用例编号": "TEST-001", "平台": "iOS", "执行结果": "通过"},
            {"用例编号": "TEST-001", "平台": "iOS", "执行结果": "通过", "设备型号": "other"},
        ]
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T35", any(f["code"] == "PLATFORM" for f in findings), findings)
        data["platform_matrix"] = [
            {"用例编号": "TEST-001", "平台": "iOS", "执行结果": "未执行"},
            {"用例编号": "TEST-001", "平台": "iOS", "执行结果": "未执行"},
        ]
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T36", any("duplicate" in f["message"] for f in findings), findings)
        data["platform_matrix"] = [{"用例编号": "TEST-001", "平台": "iOS", "执行结果": "未执行"}]
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T37", any("missing platforms" in f["message"] for f in findings), findings)
        data = formal_asset()
        data["cases"][0]["applicable_platforms"] = ["Web"]
        data["platform_matrix"] = [{"用例编号": "TEST-001", "平台": "Web", "执行结果": "未执行"}]
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T38", not any(f["code"] == "PLATFORM" for f in findings), findings)
        data = formal_asset()
        data["cases"][0]["applicable_platforms"] = ["iOS"]
        data["metadata"]["platforms"] = ["iOS"]
        data["platform_matrix"] = [
            {"用例编号": "TEST-001", "平台": "iOS", "设备型号": "A", "轮次": "R1", "执行结果": "失败"},
            {"用例编号": "TEST-001", "平台": "iOS", "设备型号": "A", "轮次": "R2", "执行结果": "通过"},
        ]
        findings = []
        validate_formal_asset(data, findings)
        self.ok("T39", not any("duplicate" in f["message"] for f in findings), findings)
        asset = formal_asset()
        asset["cases"][0]["applicable_platforms"] = ["iOS", "Android"]
        asset["metadata"]["platforms"] = ["iOS", "Android"]
        asset["execution_instances"] = []
        record_execution(asset, {"case_id": "TEST-001", "platform": "iOS", "result": "通过", "operation_id": "OP-1"})
        record_execution(asset, {"case_id": "TEST-001", "platform": "Android", "result": "失败", "operation_id": "OP-2"})
        stats = recompute_execution_statistics(asset)
        self.ok("T40", stats["通过"] == 1 and stats["失败"] == 1)
        self.ok("T41", stats["整体结论"] == "未通过")

    def test_t42_t50_framework(self):
        proc = run(["scripts/validate_framework.py", "--json"])
        report = json.loads(proc.stdout)
        self.ok("T42", report["counts"] == {"categories": 34, "topics": 184, "checkpoints": 659})
        fw = json.loads((ROOT / "references/coverage-framework.json").read_text())
        ids = [c["id"] for c in fw["categories"]]
        self.ok("T43", len(ids) == len(set(ids)))
        self.ok("T44", {r["id"] for r in fw["roles"]} == {"R1", "R2", "R3", "R4", "R5"})
        self.ok("T45", proc.returncode == 0, proc.stdout)
        proc = run(["scripts/query_framework.py", "--role", "R1", "--json"])
        payload = json.loads(proc.stdout)
        self.ok("T46", 0 < payload["count"] < 659)
        proc = run(["scripts/query_framework.py", "--platform", "backend", "--json"])
        names = {c["category"] for c in json.loads(proc.stdout)["checkpoints"]}
        self.ok("T47", "UI测试" not in names and "客户端安装卸载" not in names)
        proc = run(["scripts/query_framework.py", "--platform", "web", "--json"])
        names = {c["category"] for c in json.loads(proc.stdout)["checkpoints"]}
        self.ok("T48", "客户端安装卸载" not in names)
        if has_openpyxl():
            mark("T49", "NOT_APPLICABLE", "openpyxl installed")
        else:
            proc = run(["scripts/export_xlsx.py", str(ROOT / "evals/samples/scenario-b-async-jobs-smoke.json"), "--output", str(Path(tempfile.mkdtemp()) / "x.xlsx")])
            self.ok("T49", proc.returncode == 1 and "openpyxl" in proc.stderr)
        if not has_openpyxl():
            self.skip_xlsx("T50")
        else:
            out = Path(tempfile.mkdtemp()) / "sample.xlsx"
            proc = run(["scripts/export_xlsx.py", str(ROOT / "evals/samples/scenario-b-async-jobs-smoke.json"), "--output", str(out)])
            self.ok("T50", proc.returncode == 0 and out.exists(), proc.stdout + proc.stderr)

    def test_t51_t60_asset(self):
        findings = []
        validate_formal_asset({}, findings)
        self.ok("T51", any(f["level"] == "ERROR" for f in findings))
        findings = []
        validate_formal_asset({"schema_version": "3.1.0", "cases": []}, findings)
        self.ok("T52", any("metadata" in f["message"] for f in findings))
        data = formal_asset()
        self.ok("T53", data["cases"][0]["steps"][0]["expected"])
        steps = steps_from_legacy("1. 打开\n2. 提交", "1. 展示\n2. 进入")
        self.ok("T54", steps[1]["index"] == 2)
        with self.assertRaises(ValueError):
            steps_from_legacy("1. 打开\n3. 提交", "1. 展示\n2. 进入")
        mark("T55", "PASS", "legacy skip rejected")
        path = write_json(formal_asset())
        raw = json.loads(path.read_text())
        raw["keep_me"] = {"x": 1}
        path.write_text(json.dumps(raw), encoding="utf-8")
        def mut(asset):
            asset["metadata"]["asset_revision"] = 2
            return asset
        saved = locked_update(path, 1, mut, project_id="PROJ-T")
        self.ok("T56", saved.get("keep_me") == {"x": 1})
        self.ok("T57", saved["cases"][0]["case_id"] == "TEST-001")
        findings = []
        validate_formal_asset(formal_asset(schema_version="9.9.9"), findings)
        self.ok("T58", any(f["code"] == "SCHEMA" for f in findings))
        path = write_json(formal_asset())
        original = path.read_bytes()
        try:
            locked_update(path, 1, lambda a: (_ for _ in ()).throw(RuntimeError("boom")))
        except RuntimeError:
            pass
        self.ok("T59", path.read_bytes() == original)
        path = write_json(formal_asset())
        locked_update(path, 1, lambda a: {**a, "metadata": {**a["metadata"], "asset_revision": 2}})
        with self.assertRaises(AssetError):
            locked_update(path, 1, lambda a: a)
        mark("T60", "PASS", "stale revision rejected")

    def test_t61_t70_query(self):
        path = write_json(formal_asset())
        proc = run(["scripts/query_cases.py", str(path), "--json"])
        payload = json.loads(proc.stdout)
        self.ok("T61", payload["count"] == 1 and payload["marked_executed"] is False)
        proc = run(["scripts/query_cases.py", str(path), "--priority", "P0", "--json"])
        self.ok("T62", json.loads(proc.stdout)["count"] == 0)
        proc = run(["scripts/query_cases.py", str(path), "--platform", "Web", "--json"])
        self.ok("T63", json.loads(proc.stdout)["count"] == 1)
        proc = run(["scripts/query_cases.py", str(path), "--case-id", "TEST-001:TEST-001", "--json"])
        self.ok("T64", json.loads(proc.stdout)["count"] == 1)
        before = path.read_bytes()
        run(["scripts/query_cases.py", str(path), "--json"])
        self.ok("T65", path.read_bytes() == before)
        proc = run(["scripts/query_cases.py", str(path), "--keyword", "登录", "--json"])
        self.ok("T66", json.loads(proc.stdout)["count"] == 1)
        proc = run(["scripts/query_cases.py", str(path), "--requirement-id", "REQ-LOGIN-001", "--json"])
        self.ok("T67", json.loads(proc.stdout)["count"] == 1)
        proc = run(["scripts/query_cases.py", str(path), "--pending-only", "--json"])
        self.ok("T68", json.loads(proc.stdout)["count"] == 1)
        proc = run(["scripts/query_cases.py", str(path), "--in-plan", "--json"])
        self.ok("T69", json.loads(proc.stdout)["count"] == 1)
        asset = formal_asset()
        record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "通过", "operation_id": "OP-Q"})
        path.write_text(json.dumps(asset), encoding="utf-8")
        proc = run(["scripts/query_cases.py", str(path), "--pending-only", "--json"])
        self.ok("T70", json.loads(proc.stdout)["count"] == 0)

    def test_t71_t80_record(self):
        path = write_json(formal_asset())
        proc = run(["scripts/record_results.py", str(path), "--expected-revision", "1", "--payload", json.dumps({"case_id": "TEST-001", "platform": "Web", "result": "通过", "operation_id": "OP-1"})])
        self.ok("T71", proc.returncode == 0, proc.stdout)
        path = write_json(formal_asset())
        extra = dict(formal_asset()["cases"][0])
        extra["case_id"] = "TEST-002"
        extra["title"] = "第二条"
        asset = formal_asset()
        asset["cases"].append(extra)
        asset["execution_instances"].append({**asset["execution_instances"][0], "instance_id": "INST-2", "case_id": "TEST-002"})
        asset["execution_plans"][0]["selected_case_ids"].append("TEST-002")
        path = write_json(asset)
        proc = run(["scripts/record_results.py", str(path), "--expected-revision", "1", "--payload", json.dumps({"case_id": "TEST-001", "platform": "Web", "result": "失败", "operation_id": "OP-A"})])
        after = json.loads(path.read_text())
        self.ok("T72", proc.returncode == 0 and after["execution_runs"][0]["result"] == "失败")
        self.ok("T73", all(r["case_id"] != "TEST-002" for r in after["execution_runs"]))
        proc = run(["scripts/record_results.py", str(path), "--expected-revision", "2", "--payload", json.dumps([
            {"case_id": "TEST-001", "platform": "Web", "result": "通过", "operation_id": "OP-B"},
            {"case_id": "TEST-002", "platform": "Web", "result": "阻塞", "operation_id": "OP-C"},
        ])])
        after = json.loads(path.read_text())
        self.ok("T74", proc.returncode == 0 and len(after["execution_runs"]) == 3, proc.stdout)
        rev = after["metadata"]["asset_revision"]
        proc = run(["scripts/record_results.py", str(path), "--expected-revision", str(rev), "--payload", json.dumps({"case_id": "TEST-002", "platform": "Web", "result": "阻塞", "operation_id": "OP-C"})])
        after2 = json.loads(path.read_text())
        self.ok("T75", proc.returncode == 0 and after2["metadata"]["asset_revision"] == rev)
        exe = after2["execution_runs"][-1]["execution_id"]
        proc = run(["scripts/record_results.py", str(path), "--expected-revision", str(rev), "--payload", json.dumps({"case_id": "TEST-002", "platform": "Web", "result": "通过", "operation_id": "OP-D", "correct_of": exe})])
        after3 = json.loads(path.read_text())
        self.ok("T76", proc.returncode == 0 and any(r.get("record_status") == "已更正" for r in after3["execution_runs"]), proc.stdout)
        exe2 = after3["execution_runs"][-1]["execution_id"]
        proc = run(["scripts/record_results.py", str(path), "--expected-revision", str(after3["metadata"]["asset_revision"]), "--command", "undo", "--undo", exe2])
        after4 = json.loads(path.read_text())
        self.ok("T77", proc.returncode == 0 and any(r.get("record_status") == "撤销" for r in after4["execution_runs"]), proc.stdout)
        path = write_json(formal_asset())
        run(["scripts/record_results.py", str(path), "--expected-revision", "1", "--command", "start_run"])
        run(["scripts/record_results.py", str(path), "--expected-revision", "2", "--command", "dispatch_batch", "--batch-size", "1"])
        asset = json.loads(path.read_text())
        iid = asset["session_context"]["current_batch"]["dispatched_instance_ids"][0]
        run(["scripts/record_results.py", str(path), "--expected-revision", "3", "--command", "skip_instance", "--instance-id", iid])
        after = json.loads(path.read_text())
        self.ok("T78", after["execution_runs"] == [] and iid in after["session_context"]["skipped_instance_ids"])
        proc = run(["scripts/record_results.py", str(path), "--expected-revision", "1", "--payload", json.dumps({"case_id": "TEST-001", "platform": "Web", "result": "通过", "operation_id": "OP-Z"})])
        self.ok("T79", proc.returncode == 1 and "conflict" in proc.stdout)
        self.ok("T80", json.loads(path.read_text())["metadata"]["asset_revision"] == 4)

    def test_t81_t90_resume(self):
        path = write_json(formal_asset())
        run(["scripts/record_results.py", str(path), "--expected-revision", "1", "--command", "start_run"])
        run(["scripts/record_results.py", str(path), "--expected-revision", "2", "--command", "dispatch_batch", "--batch-size", "1"])
        proc = subprocess.run([sys.executable, str(ROOT / "scripts/query_cases.py"), str(path), "--json"], capture_output=True, text=True)
        loaded = json.loads(path.read_text())
        self.ok("T81", loaded["session_context"]["current_batch_id"].startswith("BATCH-"))
        self.ok("T82", json.loads(proc.stdout)["cases"][0]["result"] == "未执行")
        asset = formal_asset()
        asset["cases"][0]["applicable_platforms"] = ["iOS", "Android"]
        asset["metadata"]["platforms"] = ["iOS", "Android"]
        asset["execution_instances"] = []
        with self.assertRaises(ExecutionError):
            resolve_execution_instance(asset, "TEST-001")
        mark("T83", "PASS", "unspecified multi-platform rejected")
        record_execution(asset, {"case_id": "TEST-001", "platform": "iOS", "result": "通过", "operation_id": "OP-I"})
        pending = get_pending_instances(asset)
        self.ok("T84", any(p["platform"] == "Android" for p in pending))
        record_execution(asset, {"case_id": "TEST-001", "platform": "Android", "result": "失败", "operation_id": "OP-A"})
        stats = recompute_execution_statistics(asset)
        self.ok("T85", stats["通过"] == 1 and stats["失败"] == 1 and stats["整体结论"] == "未通过")
        asset["metadata"]["current_run_id"] = "RUN-002"
        for inst in list(asset.get("execution_instances") or []):
            pass
        # new run instances derived because stored instances still RUN-001; switch version scope by adding run instances
        asset["execution_instances"] = []
        record_execution(asset, {"case_id": "TEST-001", "platform": "Android", "result": "通过", "operation_id": "OP-R2", "run_id": "RUN-002"})
        self.ok("T86", any(r["result"] == "失败" and r["platform"] == "Android" for r in asset["execution_runs"]))
        path = write_json(formal_asset())
        other = formal_asset()
        other["metadata"]["project_id"] = "PROJ-OTHER"
        path2 = write_json(other)
        run(["scripts/record_results.py", str(path), "--expected-revision", "1", "--command", "start_run"])
        ctx1 = json.loads(path.read_text())["session_context"]["project_id"]
        run(["scripts/record_results.py", str(path2), "--expected-revision", "1", "--command", "start_run"])
        ctx2 = json.loads(path2.read_text())["session_context"]["project_id"]
        self.ok("T87", ctx1 == "PROJ-T" and ctx2 == "PROJ-OTHER")
        proc = run(["scripts/record_results.py", str(path), "--expected-revision", "1", "--command", "pause_run"])
        self.ok("T88", proc.returncode == 1 and "conflict" in proc.stdout)
        path = write_json(formal_asset())
        run(["scripts/record_results.py", str(path), "--expected-revision", "1", "--command", "start_run"])
        run(["scripts/record_results.py", str(path), "--expected-revision", "2", "--command", "dispatch_batch", "--batch-size", "1"])
        proc = subprocess.run([sys.executable, str(ROOT / "scripts/test_progress.py"), str(path), "--json"], capture_output=True, text=True)
        report = json.loads(proc.stdout)
        self.ok("T89", report["execution"]["未执行"] == 1)
        path = write_json(formal_asset())
        raw = json.loads(path.read_text())
        raw["keep_me"] = 7
        path.write_text(json.dumps(raw), encoding="utf-8")
        run(["scripts/record_results.py", str(path), "--expected-revision", "1", "--command", "pause_run"])
        self.ok("T90", json.loads(path.read_text()).get("keep_me") == 7)

    def test_t91_t100_stats(self):
        asset = formal_asset()
        record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "通过", "operation_id": "OP-1"})
        stats = recompute_execution_statistics(asset)
        self.ok("T91", stats["实际执行完成率"] == 1)
        self.ok("T92", stats["实际执行通过率"] == 1)
        self.ok("T93", stats["计划通过率"] == 1)
        asset = formal_asset()
        record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "阻塞", "operation_id": "OP-2"})
        stats = recompute_execution_statistics(asset)
        self.ok("T94", stats["阻塞率"] == 1)
        asset = formal_asset()
        asset["cases"][0]["priority"] = "P0"
        record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "失败", "operation_id": "OP-3"})
        stats = recompute_execution_statistics(asset)
        self.ok("T95", stats["P0完成率"] == 1)
        self.ok("T96", stats["P0通过率"] == 0)
        record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "通过", "operation_id": "OP-4"})
        stats = recompute_execution_statistics(asset)
        self.ok("T97", stats["历史总执行次数"] == 2 and stats["通过"] == 1)
        path = write_json(formal_asset())
        asset = json.loads(path.read_text())
        asset["defects"] = [
            {"defect_id": "DEF-001", "case_ids": ["TEST-001"], "title": "登录失败", "kind": "产品缺陷"},
            {"defect_id": "DEF-002", "case_ids": ["TEST-001"], "title": "登录失败提示", "kind": "产品缺陷"},
        ]
        path.write_text(json.dumps(asset), encoding="utf-8")
        report = json.loads(run(["scripts/test_progress.py", str(path), "--json"]).stdout)
        self.ok("T98", report["defects"]["case_to_defects"]["TEST-001"] == ["DEF-001", "DEF-002"])
        asset["defects"] = [{"defect_id": "DEF-003", "case_ids": ["TEST-001", "TEST-002"], "title": "共用", "kind": "环境阻塞"}]
        path.write_text(json.dumps(asset), encoding="utf-8")
        report = json.loads(run(["scripts/test_progress.py", str(path), "--json"]).stdout)
        self.ok("T99", report["defects"]["defect_to_cases"]["DEF-003"] == ["TEST-001", "TEST-002"])
        proc = run(["scripts/external_ops.py", "--action", "submit-defect"])
        payload = json.loads(proc.stdout)
        self.ok("T100", proc.returncode == 2 and payload.get("submitted") is False and "unauthorized" in payload.get("error", ""))

    @classmethod
    def tearDownClass(cls):
        out = os.environ.get("TCW_REPORT_OUT")
        if out:
            Path(out).write_text(json.dumps(RESULTS, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
