#!/usr/bin/env python3
"""Closeout tests for remaining FIX items."""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from helpers import ROOT, formal_asset, run, write_json  # noqa: E402
from tcw.backfill import BackfillError, backfill_results  # noqa: E402
from tcw.defects import create_retest_plan_from_defect, draft_defect_from_failure  # noqa: E402
from tcw.dispatch import dispatch_batch, skip_instance, start_run_session  # noqa: E402
from tcw.execution import get_instance_status, get_pending_instances, recompute_execution_statistics, record_execution, undo_execution  # noqa: E402
from tcw.guard import EXTERNAL_CALLS, UnauthorizedError, reset_external_calls, submit_external_operation  # noqa: E402
from tcw.io import AssetError, atomic_write_json, locked_update  # noqa: E402
from tcw.lifecycle import next_case_id, restore_to_baseline  # noqa: E402
from tcw.model import get_current_baseline, parse_percent  # noqa: E402
from tcw.schema import validate_schema  # noqa: E402
from tcw.validate import compute_coverage, validate_formal_asset  # noqa: E402
import tcw.io as io_mod  # noqa: E402


def ten_case_asset():
    asset = formal_asset()
    asset["cases"] = []
    asset["execution_instances"] = []
    asset["execution_plans"][0]["selected_case_ids"] = []
    asset["requirements"] = []
    asset["requirement_matrix"] = []
    asset["stats"] = {}
    for i in range(1, 11):
        cid = f"TEST-{i:03d}"
        case = dict(formal_asset()["cases"][0])
        case["case_id"] = cid
        case["requirement_ids"] = [f"REQ-LOGIN-{i:03d}"]
        asset["cases"].append(case)
        asset["execution_plans"][0]["selected_case_ids"].append(cid)
        asset["requirements"].append({"requirement_id": f"REQ-LOGIN-{i:03d}", "title": cid})
        asset["requirement_matrix"].append({
            "需求编号": f"REQ-LOGIN-{i:03d}", "需求来源": "PRD", "所属模块": "登录", "独立需求点": cid,
            "测试对象": "登录", "风险等级": "中", "适用测试专项": "功能", "关联用例编号": cid,
            "覆盖状态": "已覆盖", "未覆盖原因": "", "待澄清项编号": "",
        })
    return asset


class Closeout(unittest.TestCase):
    def test_query_params_readonly(self):
        asset = formal_asset()
        asset["cases"][0]["risk_level"] = "高"
        asset["cases"][0]["applicable_platforms"] = ["Web"]
        asset["execution_instances"][0]["device"] = "Pixel"
        asset["execution_instances"][0]["environment"] = "lab"
        asset["change_relations"] = [{"原用例编号": "TEST-001", "新用例编号": "TEST-001", "变更类型": "修改", "当前是否参与执行": "是"}]
        asset["defects"] = [{"defect_id": "DEF-001", "case_ids": ["TEST-001"], "title": "x", "kind": "产品缺陷"}]
        path = write_json(asset)
        before = path.read_bytes()
        params = [
            ["--project", "PROJ-T"], ["--version", "v1"], ["--plan-id", "PLAN-001"], ["--run-id", "RUN-001"],
            ["--module", "登录"], ["--case-id", "TEST-001"], ["--requirement-id", "REQ-LOGIN-001"],
            ["--priority", "P1"], ["--specialty", "功能"], ["--risk", "高"], ["--platform", "Web"],
            ["--device", "Pixel"], ["--environment", "lab"], ["--execution-method", "人工执行"],
            ["--result", "未执行"], ["--design-status", "可执行"], ["--lifecycle", "有效"],
            ["--change-type", "修改"], ["--defect-id", "DEF-001"], ["--in-plan"], ["--keyword", "登录"],
            ["--baseline-only"], ["--pending-only"], ["--history"],
        ]
        for extra in params:
            proc = run(["scripts/query_cases.py", str(path), "--json", *extra])
            self.assertEqual(proc.returncode, 0, extra + [proc.stdout])
            self.assertGreaterEqual(json.loads(proc.stdout)["count"], 1, extra)
        proc = run(["scripts/query_cases.py", str(path), "--json", "--include-inactive"])
        self.assertEqual(proc.returncode, 0)
        run(["scripts/record_results.py", str(path), "--expected-revision", "1", "--command", "start_run"])
        run(["scripts/record_results.py", str(path), "--expected-revision", "2", "--command", "dispatch_batch", "--batch-size", "1"])
        proc = run(["scripts/query_cases.py", str(path), "--json", "--flow-status", "已下发"])
        self.assertEqual(json.loads(proc.stdout)["count"], 1, proc.stdout)
        self.assertNotEqual(path.read_bytes(), before)  # writes above changed file
        snap = path.read_bytes()
        run(["scripts/query_cases.py", str(path), "--json", "--priority", "P1"])
        self.assertEqual(path.read_bytes(), snap)

    def test_history_and_plan_cli(self):
        asset = formal_asset()
        record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "通过", "operation_id": "H1"})
        asset["metadata"]["current_test_version"] = "v2"
        asset["metadata"]["current_run_id"] = "RUN-002"
        asset["execution_instances"] = []
        path = write_json(asset)
        proc = run(["scripts/query_cases.py", str(path), "--json", "--history", "--version", "v1", "--run-id", "RUN-001", "--result", "通过"])
        self.assertEqual(json.loads(proc.stdout)["count"], 1, proc.stdout)
        proc = run(["scripts/query_cases.py", str(path), "--json", "--version", "v2", "--run-id", "RUN-002", "--pending-only"])
        self.assertEqual(json.loads(proc.stdout)["count"], 1, proc.stdout)
        path = write_json(formal_asset())
        proc = run(["scripts/plan_cases.py", str(path), "--command", "list", "--json"])
        self.assertEqual(len(json.loads(proc.stdout)["plans"]), 1)
        proc = run(["scripts/plan_cases.py", str(path), "--command", "create", "--expected-revision", "1", "--plan-name", "p0", "--priority", "P1"])
        self.assertEqual(proc.returncode, 0, proc.stdout)
        after = json.loads(path.read_text())
        new_id = after["metadata"]["current_plan_id"]
        proc = run(["scripts/plan_cases.py", str(path), "--command", "show", "--plan-id", new_id])
        self.assertIn(new_id, proc.stdout)
        proc = run(["scripts/plan_cases.py", str(path), "--command", "switch", "--plan-id", "PLAN-001", "--expected-revision", "2"])
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(json.loads(path.read_text())["metadata"]["current_plan_id"], "PLAN-001")

    def test_batch_resume_subprocess(self):
        asset = ten_case_asset()
        path = write_json(asset)
        run(["scripts/record_results.py", str(path), "--expected-revision", "1", "--command", "start_run"])
        run(["scripts/record_results.py", str(path), "--expected-revision", "2", "--command", "dispatch_batch", "--batch-size", "5"])
        batch1 = json.loads(path.read_text())["session_context"]["current_batch"]
        payload = [{"temp_index": i, "batch_id": batch1["batch_id"], "result": "通过", "operation_id": f"B1-{i}", "platform": "Web"} for i in range(1, 6)]
        run(["scripts/record_results.py", str(path), "--expected-revision", "3", "--payload", json.dumps(payload)])
        run(["scripts/record_results.py", str(path), "--expected-revision", "4", "--command", "dispatch_batch", "--batch-size", "5"])
        loaded = json.loads(path.read_text())
        batch2 = loaded["session_context"]["current_batch"]
        planned = {i["instance_id"]: i["case_id"] for i in loaded["execution_instances"]}
        # derived instances may be stored after start; if empty, resolve via query
        ids = []
        for iid in batch2["dispatched_instance_ids"]:
            ids.append(planned.get(iid) or iid)
        # record mixed feedback
        mapping = batch2["temp_index_map"]
        run(["scripts/record_results.py", str(path), "--expected-revision", "5", "--payload", json.dumps({"temp_index": 1, "batch_id": batch2["batch_id"], "result": "通过", "operation_id": "B2-1", "platform": "Web"})])
        run(["scripts/record_results.py", str(path), "--expected-revision", "6", "--payload", json.dumps({"temp_index": 2, "batch_id": batch2["batch_id"], "result": "失败", "operation_id": "B2-2", "platform": "Web"})])
        iid3 = mapping["3"]
        run(["scripts/record_results.py", str(path), "--expected-revision", "7", "--command", "skip_instance", "--instance-id", iid3])
        # independent process restore
        script = f"""
import json, sys
sys.path.insert(0, {str(ROOT / 'scripts')!r})
from tcw.io import load_json_file
from tcw.execution import get_instance_status, resolve_execution_scope, get_planned_instances
asset = load_json_file({str(path)!r})
scope = resolve_execution_scope(asset)
batch = asset['session_context']['current_batch']
out = []
for idx in ['1','2','3','4','5']:
    iid = batch['temp_index_map'][idx]
    inst = next(i for i in get_planned_instances(asset, scope) if i['instance_id']==iid)
    status = get_instance_status(asset, inst, scope)
    skipped = iid in (asset['session_context'].get('skipped_instance_ids') or [])
    out.append([idx, inst['case_id'], status, skipped])
print(json.dumps(out, ensure_ascii=False))
"""
        proc = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
        rows = json.loads(proc.stdout)
        self.assertEqual(rows[0][2], "通过")
        self.assertEqual(rows[1][2], "失败")
        self.assertTrue(rows[2][3])
        self.assertEqual(rows[2][2], "未执行")
        self.assertEqual(rows[3][2], "未执行")
        self.assertEqual(rows[4][2], "未执行")
        self.assertEqual([r[1] for r in rows], [f"TEST-{i:03d}" for i in range(6, 11)])
        # reclaim skip without infinite loop
        asset2 = json.loads(path.read_text())
        before = list(asset2["session_context"].get("undispatched_instance_ids") or [])
        from tcw.dispatch import dispatch_batch as db
        b3 = db(asset2, 5)
        self.assertTrue(b3["dispatched_instance_ids"])
        b4 = db(asset2, 5)
        self.assertIsInstance(b4["dispatched_instance_ids"], list)

    def test_undo_operation_batch(self):
        asset = formal_asset()
        extra = dict(asset["cases"][0])
        extra["case_id"] = "TEST-002"
        extra["title"] = "第二条"
        extra["requirement_ids"] = ["REQ-LOGIN-001"]
        asset["cases"].append(extra)
        asset["execution_instances"].append({**asset["execution_instances"][0], "instance_id": "INST-2", "case_id": "TEST-002"})
        asset["execution_plans"][0]["selected_case_ids"].append("TEST-002")
        record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "通过", "operation_id": "BATCH-OP"})
        # second record needs unique operation id; simulate same batch by two ops then undo one? 
        # Use two records with distinct ids then undo by a shared operation is the requirement.
        # Record two items under one operation by calling undo after writing two records with same operation_id is invalid (idempotency).
        # Write two records then set both operation_id to BATCH-OP for undo test of the undo function.
        record_execution(asset, {"case_id": "TEST-002", "platform": "Web", "result": "失败", "operation_id": "BATCH-OP-2"})
        asset["execution_runs"][0]["operation_id"] = "BATCH-OP"
        asset["execution_runs"][1]["operation_id"] = "BATCH-OP"
        undo_execution(asset, operation_id="BATCH-OP")
        self.assertTrue(all(r["record_status"] == "撤销" for r in asset["execution_runs"]))
        stats = recompute_execution_statistics(asset)
        self.assertEqual(stats["未执行"], 2)
        self.assertEqual(asset["session_context"]["completed_instance_ids"], [])
        self.assertEqual(len(get_pending_instances(asset)), 2)
        self.assertEqual(len(asset["execution_runs"]), 2)

    def test_write_failures(self):
        path = write_json(formal_asset())
        original = path.read_bytes()
        io_mod.INTERRUPT_BEFORE_REPLACE = True
        try:
            with self.assertRaises(AssetError):
                locked_update(path, 1, lambda a: {**a, "metadata": {**a["metadata"], "asset_revision": 2}})
        finally:
            io_mod.INTERRUPT_BEFORE_REPLACE = False
        self.assertEqual(path.read_bytes(), original)
        leftovers = list(path.parent.glob(path.name + ".*.tmp"))
        self.assertEqual(leftovers, [])
        bad = Path(tempfile.mkdtemp()) / "bad.json"
        bad.write_text("{", encoding="utf-8")
        with self.assertRaises(Exception):
            locked_update(bad, 1, lambda a: a)
        self.assertEqual(bad.read_text(encoding="utf-8"), "{")
        ro_dir = Path(tempfile.mkdtemp())
        ro = ro_dir / "asset.json"
        ro.write_bytes(original)
        os.chmod(ro_dir, 0o555)
        try:
            with self.assertRaises(Exception):
                locked_update(ro, 1, lambda a: {**a, "metadata": {**a["metadata"], "asset_revision": 2}})
            self.assertEqual(ro.read_bytes(), original)
        finally:
            os.chmod(ro_dir, 0o755)

    def test_guard_and_schema_and_demo(self):
        reset_external_calls()
        with self.assertRaises(UnauthorizedError):
            submit_external_operation("submit-defect")
        self.assertEqual(EXTERNAL_CALLS, [])
        proc = run(["scripts/external_ops.py", "--action", "submit-defect"])
        self.assertEqual(proc.returncode, 2)
        demo = json.loads((ROOT / "evals/samples/normalized_asset_demo.json").read_text())
        self.assertEqual(validate_schema(demo), [])
        findings = []
        validate_formal_asset(demo, findings)
        self.assertFalse(any(f["level"] == "ERROR" for f in findings), findings)
        bad = formal_asset()
        bad["metadata"]["asset_revision"] = 0
        self.assertTrue(validate_schema(bad))

    def test_trace_percent_change_lists_capability(self):
        asset = formal_asset()
        asset["requirements"] = [{"requirement_id": f"REQ-{i}", "title": str(i)} for i in range(1, 101)]
        asset["requirement_matrix"] = []
        for i in range(1, 81):
            asset["requirement_matrix"].append({
                "需求编号": f"REQ-{i}", "需求来源": "PRD", "所属模块": "登录", "独立需求点": str(i),
                "测试对象": "登录", "风险等级": "中", "适用测试专项": "功能", "关联用例编号": "TEST-001",
                "覆盖状态": "已覆盖", "未覆盖原因": "", "待澄清项编号": "",
            })
        asset["stats"] = {"需求设计覆盖率": "100%", "需求总数": 100}
        findings = []
        validate_formal_asset(asset, findings)
        self.assertTrue(any(f["code"] == "TRACE" for f in findings))
        cov = compute_coverage(asset)
        self.assertNotEqual(cov["需求设计覆盖率"], 1)
        samples = ["0%", "0.5%", "1%", "50%", "99.99%", "100%", 0, 0.005, 0.01, 0.5, 1, "N/A"]
        for raw in samples:
            got, err = parse_percent(raw)
            if raw == "N/A":
                self.assertEqual(err, "na")
            else:
                self.assertIsNone(err, raw)
        for raw in [-1, "101%", "abc", float("nan"), float("inf")]:
            got, err = parse_percent(raw)
            self.assertIsNotNone(err, raw)
        asset = formal_asset()
        asset["historical_cases"] = [{"case_id": "TEST-009", "title": "old"}]
        self.assertEqual(next_case_id(asset), "TEST-010")
        asset["cases"][0]["lifecycle_status"] = "暂停"
        asset["change_relations"] = [{"原用例编号": "TEST-001", "新用例编号": "TEST-001", "变更类型": "暂停", "当前是否参与执行": "否"}]
        self.assertEqual(get_current_baseline(asset), [])
        restore_to_baseline(asset, "TEST-001")
        self.assertEqual(len(get_current_baseline(asset)), 1)
        for ctype in ["新增", "修改", "复用", "替代", "废弃", "暂停", "恢复", "缺陷回归", "拆分", "合并"]:
            self.assertIn(ctype, __import__("tcw.constants", fromlist=["CHANGE_TYPES"]).CHANGE_TYPES)
        asset = formal_asset()
        asset["clarifications"] = [{"待澄清编号": "Q-001", "问题描述": "缺规则"}]
        findings = []
        validate_formal_asset(asset, findings)
        self.assertTrue(any(f["code"] == "MISSING_FIELD" for f in findings))
        asset = formal_asset()
        asset["cases"][0].pop("required_tools")
        findings = []
        validate_formal_asset(asset, findings)
        self.assertTrue(any(f["code"] == "AI_CAPABILITY" for f in findings))
        asset = formal_asset()
        asset["decision_tables"] = [{"name": "no-id"}]
        findings = []
        validate_formal_asset(asset, findings)
        self.assertTrue(any(f["code"] == "SCHEMA" for f in findings))

    def test_defect_loop_and_backfill(self):
        asset = formal_asset()
        rec, _ = record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "失败", "operation_id": "F1", "actual_result": "未跳转"})
        draft = draft_defect_from_failure(asset, rec["execution_id"], kind="产品缺陷")
        self.assertEqual(draft["actual"], "未跳转")
        self.assertEqual(draft["case_ids"], ["TEST-001"])
        self.assertTrue(draft["reproduce_steps"])
        draft["status"] = "已修复"
        plan = create_retest_plan_from_defect(asset, draft["defect_id"])
        self.assertEqual(plan["selected_case_ids"], ["TEST-001"])
        asset = formal_asset()
        result = backfill_results(asset, {"cases": [{"用例编号": "TEST-001", "测试结果": "通过", "用例标题": "正确账号登录成功"}]})
        self.assertEqual(result["wrote"], 1)
        self.assertEqual(asset["execution_runs"][0]["platform"], "Web")
        asset = formal_asset()
        asset["cases"][0]["applicable_platforms"] = ["iOS", "Android"]
        asset["metadata"]["platforms"] = ["iOS", "Android"]
        asset["execution_instances"] = []
        result = backfill_results(asset, {
            "cases": [{"用例编号": "TEST-001", "测试结果": "失败"}],
            "platform_matrix": [
                {"用例编号": "TEST-001", "平台": "iOS", "执行结果": "通过"},
                {"用例编号": "TEST-001", "平台": "Android", "执行结果": "失败"},
            ],
        })
        self.assertEqual(result["wrote"], 2)
        asset = formal_asset()
        before = json.dumps(asset, sort_keys=True)
        rev = asset["metadata"]["asset_revision"]
        with self.assertRaises(BackfillError):
            backfill_results(asset, {"cases": [{"用例编号": "TEST-404", "测试结果": "通过"}]})
        self.assertEqual(asset["metadata"]["asset_revision"], rev)
        asset = formal_asset()
        result = backfill_results(asset, {"cases": [{"用例编号": "TEST-001", "测试结果": "通过", "用例标题": "被改过的标题"}]})
        self.assertTrue(result["diffs"])
        self.assertEqual(asset["cases"][0]["title"], "正确账号登录成功")


if __name__ == "__main__":
    unittest.main()
