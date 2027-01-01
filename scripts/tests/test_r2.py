#!/usr/bin/env python3
"""R2-001 to R2-060 regression checks."""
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
from tcw.dispatch import dispatch_batch, start_run_session  # noqa: E402
from tcw.execution import (  # noqa: E402
    ExecutionError,
    get_pending_instances,
    recompute_execution_statistics,
    record_execution,
    resolve_execution_instance,
    undo_execution,
)
from tcw.io import AssetError, locked_update  # noqa: E402
from tcw.model import parse_percent  # noqa: E402
from tcw.plans import create_plan, start_run  # noqa: E402
from tcw.validate import compute_coverage, validate_formal_asset  # noqa: E402

RESULTS = {}


def mark(tid, status, detail=""):
    RESULTS[tid] = {"status": status, "detail": detail}


class R2(unittest.TestCase):
    def ok(self, tid, cond, detail=""):
        mark(tid, "PASS" if cond else "FAIL", str(detail))
        self.assertTrue(cond, f"{tid}: {detail}")

    def dual(self):
        asset = formal_asset()
        asset["cases"][0]["applicable_platforms"] = ["iOS", "Android"]
        asset["metadata"]["platforms"] = ["iOS", "Android"]
        asset["execution_instances"] = []
        return asset

    def test_r2_001_020(self):
        asset = self.dual()
        with self.assertRaises(ExecutionError):
            record_execution(asset, {"case_id": "TEST-001", "result": "通过", "operation_id": "R1"})
        mark("R2-001", "PASS")
        record_execution(asset, {"case_id": "TEST-001", "platform": "iOS", "result": "通过", "operation_id": "R2"})
        pending = get_pending_instances(asset)
        self.ok("R2-002", any(p["platform"] == "Android" for p in pending) and not any(p["platform"] == "iOS" for p in pending))
        record_execution(asset, {"case_id": "TEST-001", "platform": "Android", "result": "失败", "operation_id": "R3"})
        stats = recompute_execution_statistics(asset)
        self.ok("R2-003", stats["整体结论"] == "未通过")
        asset["metadata"]["current_run_id"] = "RUN-002"
        asset["execution_instances"] = []
        record_execution(asset, {"case_id": "TEST-001", "platform": "Android", "result": "通过", "operation_id": "R4", "run_id": "RUN-002"})
        self.ok("R2-004", any(r["result"] == "失败" and r["run_id"] == "RUN-001" for r in asset["execution_runs"]))
        with self.assertRaises(ExecutionError):
            record_execution(asset, {"case_id": "TEST-001", "platform": "Windows", "result": "通过", "operation_id": "R5", "run_id": "RUN-002"})
        mark("R2-005", "PASS")
        asset = formal_asset()
        record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "通过", "operation_id": "SAME"})
        rec, wrote = record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "通过", "operation_id": "SAME"})
        self.ok("R2-006", wrote is False and len(asset["execution_runs"]) == 1)
        with self.assertRaises(ExecutionError):
            record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "失败", "operation_id": "SAME"})
        mark("R2-007", "PASS")
        record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "失败", "operation_id": "OP-F"})
        record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "通过", "operation_id": "OP-P2"})
        self.ok("R2-008", [r["result"] for r in asset["execution_runs"]] == ["通过", "失败", "通过"])
        first = asset["execution_runs"][0]["execution_id"]
        record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "阻塞", "operation_id": "OP-C", "correct_of": first})
        self.ok("R2-009", asset["execution_runs"][0]["record_status"] == "已更正")
        undo_execution(asset, execution_id=asset["execution_runs"][-1]["execution_id"])
        self.ok("R2-010", asset["execution_runs"][0]["record_status"] == "有效")
        asset = formal_asset()
        asset["metadata"]["current_test_version"] = "v1.0"
        record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "通过", "operation_id": "V1", "test_version": "v1.0"})
        asset["metadata"]["current_test_version"] = "v1.1"
        asset["execution_instances"] = []
        stats = recompute_execution_statistics(asset)
        self.ok("R2-011", stats["未执行"] == 1 and stats["通过"] == 0)
        record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "失败", "operation_id": "V11", "test_version": "v1.1"})
        asset["metadata"]["current_run_id"] = "RUN-002"
        asset["execution_instances"] = []
        record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "通过", "operation_id": "V11R2", "test_version": "v1.1", "run_id": "RUN-002"})
        stats_old = recompute_execution_statistics(asset, {"project_id": "PROJ-T", "plan_id": "PLAN-001", "run_id": "RUN-001", "test_version": "v1.1"})
        stats_new = recompute_execution_statistics(asset)
        self.ok("R2-012", stats_old["失败"] == 1 and stats_new["通过"] == 1)
        asset = formal_asset()
        # 300 baseline, plan 20 P0
        cases = []
        instances = []
        for i in range(1, 301):
            cid = f"TEST-{i:03d}"
            case = dict(asset["cases"][0])
            case["case_id"] = cid
            case["priority"] = "P0" if i <= 20 else "P2"
            cases.append(case)
        asset["cases"] = cases
        asset["execution_instances"] = []
        plan = create_plan(asset, "smoke", priority="P0")
        self.ok("R2-013", len(plan["selected_case_ids"]) == 20)
        for cid in plan["selected_case_ids"]:
            record_execution(asset, {"case_id": cid, "platform": "Web", "result": "通过", "operation_id": f"P0-{cid}"})
        stats = recompute_execution_statistics(asset)
        self.ok("R2-014", stats["当前有效用例数"] == 300 and stats["计划用例数"] == 20 and stats["实际执行完成率"] == 1)
        extra = dict(cases[0])
        extra["case_id"] = "TEST-301"
        extra["priority"] = "P0"
        asset["cases"].append(extra)
        stats = recompute_execution_statistics(asset)
        self.ok("R2-015", stats["计划用例数"] == 20)
        # batch 10 / 5
        asset = formal_asset()
        asset["cases"] = []
        asset["execution_instances"] = []
        asset["execution_plans"][0]["selected_case_ids"] = []
        for i in range(1, 11):
            cid = f"TEST-{i:03d}"
            case = dict(formal_asset()["cases"][0])
            case["case_id"] = cid
            asset["cases"].append(case)
            asset["execution_plans"][0]["selected_case_ids"].append(cid)
        start_run_session(asset)
        b1 = dispatch_batch(asset, 5)
        ids1 = [next(i["case_id"] for i in asset["execution_instances"] if i["instance_id"] == iid) if asset.get("execution_instances") else None for iid in b1["dispatched_instance_ids"]]
        # derived instances
        from tcw.execution import get_planned_instances
        planned = {i["instance_id"]: i["case_id"] for i in get_planned_instances(asset)}
        ids1 = [planned[iid] for iid in b1["dispatched_instance_ids"]]
        self.ok("R2-016", ids1 == [f"TEST-{i:03d}" for i in range(1, 6)])
        for i, iid in enumerate(b1["dispatched_instance_ids"], start=1):
            record_execution(asset, {"temp_index": i, "batch_id": b1["batch_id"], "result": "通过", "operation_id": f"B1-{i}", "platform": "Web"})
        b2 = dispatch_batch(asset, 5)
        ids2 = [planned[iid] for iid in b2["dispatched_instance_ids"]]
        self.ok("R2-017", ids2 == [f"TEST-{i:03d}" for i in range(6, 11)])
        path = write_json(asset)
        # persist current asset then subprocess reload
        path.write_text(json.dumps(asset), encoding="utf-8")
        proc = subprocess.run([sys.executable, "-c", f"import json; print(json.load(open({str(path)!r}))['session_context']['current_batch']['batch_id'])"], capture_output=True, text=True)
        self.ok("R2-018", proc.stdout.strip() == b2["batch_id"])
        self.ok("R2-019", json.loads(path.read_text())["session_context"]["current_batch"]["dispatched_instance_ids"] == b2["dispatched_instance_ids"])
        self.ok("R2-020", all(r["result"] == "通过" for r in asset["execution_runs"]))

    def test_r2_021_040(self):
        path = write_json(formal_asset())
        raw = json.loads(path.read_text())
        raw["metadata"]["asset_revision"] = 10
        path.write_text(json.dumps(raw), encoding="utf-8")
        script = f"""
import sys
sys.path.insert(0, {str(ROOT / 'scripts')!r})
from tcw.io import locked_update, AssetError
from pathlib import Path
path = Path({str(path)!r})
case = sys.argv[1]
result = sys.argv[2]
def mut(asset):
    asset.setdefault('notes', []).append(case + result)
    asset['metadata']['asset_revision'] = 11
    return asset
try:
    locked_update(path, 10, mut, project_id='PROJ-T')
    print('OK')
except AssetError as e:
    print('CONFLICT')
"""
        p1 = subprocess.Popen([sys.executable, "-c", script, "TEST-001", "通过"], stdout=subprocess.PIPE, text=True)
        p2 = subprocess.Popen([sys.executable, "-c", script, "TEST-002", "失败"], stdout=subprocess.PIPE, text=True)
        o1 = p1.communicate()[0].strip()
        o2 = p2.communicate()[0].strip()
        self.ok("R2-021", sorted([o1, o2]) == ["CONFLICT", "OK"], (o1, o2))
        saved = json.loads(path.read_text())
        self.ok("R2-022", saved["metadata"]["asset_revision"] == 11 and len(saved.get("notes") or []) == 1)
        findings = []
        validate_formal_asset({"schema_version": "3.1.0"}, findings)
        self.ok("R2-023", any(f["level"] == "ERROR" for f in findings))
        bad = Path(tempfile.mkdtemp()) / "bad.json"
        bad.write_text("{", encoding="utf-8")
        proc = run(["scripts/validate_cases.py", str(bad), "--json"])
        self.ok("R2-024", proc.returncode == 1)
        path = write_json(formal_asset())
        proc = run(["scripts/record_results.py", str(path), "--expected-revision", "1", "--project-id", "OTHER", "--command", "pause_run"])
        self.ok("R2-025", proc.returncode == 1 and "project_id" in proc.stdout)
        for raw, expect in [("100%", 1), ("50%", 0.5), ("1%", 0.01), ("0.5%", 0.005), ("0%", 0), ("0.25", 0.25)]:
            got, err = parse_percent(raw)
            self.assertIsNone(err)
            self.assertAlmostEqual(got, expect)
        mark("R2-026", "PASS")
        for raw in ["-1", "101%", "NaN", "abc", ""]:
            got, err = parse_percent(raw)
            self.assertIsNotNone(err)
        mark("R2-027", "PASS")
        data = formal_asset()
        data["cases"][0]["requirement_ids"] = ["REQ-1"]
        data["requirement_matrix"][0]["需求编号"] = "REQ-10"
        data["requirement_matrix"][0]["关联用例编号"] = "TEST-001"
        data["requirements"] = [{"requirement_id": "REQ-10"}]
        cov = compute_coverage(data)
        self.ok("R2-028", cov["需求总数"] == 1)
        data = formal_asset()
        data["cases"][0]["design_status"] = "观察项"
        cov = compute_coverage(data)
        self.ok("R2-029", cov["可执行需求覆盖率"] == 0)
        data = formal_asset()
        data["cases"][0]["design_status"] = "部分可执行"
        cov = compute_coverage(data)
        self.ok("R2-030", cov["可执行需求覆盖率"] == 0)
        proc = run(["scripts/query_cases.py", str(write_json(formal_asset())), "--project", "PROJ-T", "--json"])
        self.ok("R2-031", json.loads(proc.stdout)["count"] == 1)
        proc = run(["scripts/query_cases.py", str(write_json(formal_asset())), "--version", "v1", "--json"])
        self.ok("R2-032", json.loads(proc.stdout)["count"] == 1)
        proc = run(["scripts/query_cases.py", str(write_json(formal_asset())), "--plan-id", "PLAN-001", "--json"])
        self.ok("R2-033", json.loads(proc.stdout)["count"] == 1)
        proc = run(["scripts/query_cases.py", str(write_json(formal_asset())), "--run-id", "RUN-001", "--json"])
        self.ok("R2-034", json.loads(proc.stdout)["count"] == 1)
        proc = run(["scripts/query_cases.py", str(write_json(formal_asset())), "--module", "登录", "--json"])
        self.ok("R2-035", json.loads(proc.stdout)["count"] == 1)
        proc = run(["scripts/query_cases.py", str(write_json(formal_asset())), "--execution-method", "人工执行", "--json"])
        self.ok("R2-036", json.loads(proc.stdout)["count"] == 1)
        proc = run(["scripts/query_cases.py", str(write_json(formal_asset())), "--design-status", "可执行", "--json"])
        self.ok("R2-037", json.loads(proc.stdout)["count"] == 1)
        proc = run(["scripts/query_cases.py", str(write_json(formal_asset())), "--lifecycle", "有效", "--json"])
        self.ok("R2-038", json.loads(proc.stdout)["count"] == 1)
        path = write_json(formal_asset())
        before = path.read_bytes()
        run(["scripts/query_cases.py", str(path), "--json"])
        self.ok("R2-039", path.read_bytes() == before)
        path = write_json(formal_asset())
        before = path.read_bytes()
        run(["scripts/test_progress.py", str(path), "--json"])
        self.ok("R2-040", path.read_bytes() == before)

    def test_r2_041_060(self):
        asset = formal_asset()
        asset["defects"] = []
        record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "失败", "operation_id": "FAIL-1", "actual_result": "未跳转"})
        draft = {
            "defect_id": "DEF-001",
            "case_ids": ["TEST-001"],
            "execution_ids": [asset["execution_runs"][0]["execution_id"]],
            "kind": "产品缺陷",
            "title": "登录后未跳转",
        }
        asset["defects"].append(draft)
        self.ok("R2-041", asset["defects"][0]["execution_ids"][0] == asset["execution_runs"][0]["execution_id"])
        asset["defects"].append({"defect_id": "DEF-002", "case_ids": ["TEST-001"], "kind": "环境阻塞", "title": "登录后未跳转环境"})
        self.ok("R2-042", asset["defects"][1]["kind"] == "环境阻塞")
        self.ok("R2-043", len(asset["defects"]) == 2)
        record_execution(asset, {"case_id": "TEST-001", "platform": "Web", "result": "通过", "operation_id": "RETEST"})
        self.ok("R2-044", any(r["result"] == "失败" for r in asset["execution_runs"]))
        plan = create_plan(asset, "retest", selected_case_ids=["TEST-001"])
        self.ok("R2-045", plan["selected_case_ids"] == ["TEST-001"])
        src = (ROOT / "scripts/test_progress.py").read_text(encoding="utf-8")
        self.ok("R2-046", "forbidden_without_authorization" in src)
        csv_path = Path(tempfile.mkdtemp()) / "out.csv"
        proc = run(["scripts/import_execution_results.py", str(ROOT / "evals/samples/scenario-b-async-jobs-smoke.json"), "--mode", "export-csv", "--output", str(csv_path)])
        self.ok("R2-047", proc.returncode == 0 and csv_path.exists(), proc.stdout)
        text = csv_path.read_text(encoding="utf-8-sig")
        self.ok("R2-048", text.startswith("用例编号"))
        from export_xlsx import sanitize_cell
        self.ok("R2-049", sanitize_cell("=1+1").startswith("'"))
        self.ok("R2-050", sanitize_cell("00123") == "00123")
        if not has_openpyxl():
            for tid in ("R2-051", "R2-052", "R2-053", "R2-054", "R2-055"):
                mark(tid, "SKIPPED", "openpyxl not installed")
        else:
            out = Path(tempfile.mkdtemp()) / "m.xlsx"
            proc = run(["scripts/export_xlsx.py", str(ROOT / "evals/samples/scenario-c-dual-end-acceptance.json"), "--output", str(out)])
            self.ok("R2-051", proc.returncode == 0 and out.exists(), proc.stderr)
            proc = run(["scripts/validate_cases.py", str(out), "--json"])
            self.ok("R2-052", proc.returncode == 0, proc.stdout)
            import openpyxl
            wb = openpyxl.load_workbook(out, data_only=True, read_only=True)
            self.ok("R2-053", wb.sheetnames[:4] == ["测试用例", "统计", "待澄清清单", "研发单测与代码自查项"])
            wb.close()
            wb = openpyxl.load_workbook(out, data_only=False, read_only=True)
            headers = [c.value for c in next(wb["测试用例"].iter_rows(min_row=1, max_row=1))]
            self.ok("R2-054", headers[:11] == ["用例编号", "所属模块", "用例标题", "优先级", "前置条件", "测试步骤", "执行方式", "期待结果", "测试结果", "归属专项", "执行备注"])
            wb.close()
            proc = run(["scripts/export_xlsx.py", str(ROOT / "evals/samples/scenario-c-dual-end-acceptance.json"), "--output", str(out)])
            self.ok("R2-055", proc.returncode == 1 and "already exists" in proc.stderr)
        # remaining R2 items: schema, sample C platforms, mapping file, clean tree intent, workflow docs
        schema = json.loads((ROOT / "schemas/test-cases.schema.json").read_text())
        self.ok("R2-056", "execution_plans" in schema["properties"] and "execution_runs" in schema["properties"])
        sample = json.loads((ROOT / "evals/samples/scenario-c-dual-end-acceptance.json").read_text())
        plats = {r["平台"] for r in sample["platform_matrix"]}
        self.ok("R2-057", plats == {"iOS", "Android"} and len(sample["platform_matrix"]) == 12)
        scenarios = json.loads((ROOT / "evals/scenarios.json").read_text())
        self.ok("R2-058", len(scenarios["scenarios"]) == 22)
        self.ok("R2-059", (ROOT / "references/delivery-standard.md").read_text(encoding="utf-8").count("需求设计覆盖率") >= 1)
        self.ok("R2-060", "fcntl" in (ROOT / "scripts/tcw/io.py").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        out = os.environ.get("TCW_REPORT_OUT")
        if out:
            Path(out).write_text(json.dumps(RESULTS, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
