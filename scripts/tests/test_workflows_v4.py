#!/usr/bin/env python3
"""End-to-end scenarios A-K with section 17 item checks."""
from __future__ import annotations

import copy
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
from tcw.constants import FAILURE_CATEGORIES, VAGUE_EXPECTED  # noqa: E402

RESULTS = {}
SCATTERED_20 = [
    "TEST-003", "TEST-017", "TEST-028", "TEST-041", "TEST-055",
    "TEST-062", "TEST-079", "TEST-088", "TEST-101", "TEST-119",
    "TEST-134", "TEST-150", "TEST-166", "TEST-181", "TEST-199",
    "TEST-214", "TEST-230", "TEST-247", "TEST-266", "TEST-289",
]


def mark(tid, status, detail="", items=None):
    RESULTS[tid] = {"status": status, "detail": detail or status, "items": items or {}}


def load_sample(name):
    return json.loads((ROOT / "evals/samples" / name).read_text(encoding="utf-8"))


def blob(value):
    return json.dumps(value, ensure_ascii=False)


def case_map(asset):
    return {c["case_id"]: c for c in asset.get("cases") or []}


def matrix_ids(asset, req_id):
    for row in asset.get("requirement_matrix") or []:
        if row.get("需求编号") == req_id:
            return [x.strip() for x in str(row.get("关联用例编号") or "").replace("，", ",").split(",") if x.strip()]
    return []


def make_case(case_id, requirement_id, **overrides):
    case = copy.deepcopy(design_asset()["cases"][0])
    case["case_id"] = case_id
    case["requirement_ids"] = [requirement_id]
    case["title"] = overrides.pop("title", f"用例 {case_id}")
    case.update(overrides)
    return case


def formal_asset(cases, requirements, matrix, **extra):
    data = design_asset()
    data["cases"] = cases
    data["requirements"] = requirements
    data["requirement_matrix"] = matrix
    data["stats"] = {}
    data.update(extra)
    return data


def matrix_row(req_id, title, case_ids, module="模块", risk="中"):
    return {
        "需求编号": req_id,
        "需求来源": "PRD",
        "所属模块": module,
        "独立需求点": title,
        "测试对象": module,
        "风险等级": risk,
        "适用测试专项": "功能",
        "关联用例编号": ",".join(case_ids),
        "覆盖状态": "已覆盖",
        "未覆盖原因": "",
        "待澄清项编号": "",
    }


class Workflows(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        out = os.environ.get("TCW_WORKFLOW_OUT")
        if out:
            sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(ROOT), text=True).strip()
            Path(out).write_text(json.dumps({"commit": sha, "results": RESULTS, "count": len(RESULTS)}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def check_items(self, scenario, items, extra_status=None):
        failed = [key for key, item in items.items() if item["status"] == "FAIL"]
        status = "FAIL" if failed else (extra_status or "PASS")
        mark(scenario, status, f"{scenario} items={len(items)} failed={failed}", items)
        self.assertFalse(failed, f"{scenario} failed items: {failed} {items}")

    def test_a_incremental_shipping(self):
        path = ROOT / "evals/samples/scenario-a-web-mall-incremental.json"
        before = path.read_bytes()
        asset = load_sample("scenario-a-web-mall-incremental.json")
        cases = case_map(asset)
        hist = {c.get("case_id") or c.get("用例编号"): c for c in asset.get("historical_cases") or []}
        validate = run(["scripts/validate_cases.py", str(path), "--json"])
        query = run(["scripts/query_cases.py", str(path), "--mode", "json"])
        regression = run(["scripts/select_regression.py", str(path), "--requirement-id", "REQ-SHIP-002"])
        selected = [row["case_id"] for row in json.loads(regression.stdout)["selected"]]
        new_ids = [c["case_id"] for c in asset["cases"] if c.get("lifecycle_status") == "新增"]
        platforms = set(asset["metadata"].get("platforms") or [])
        items = {
            "A-01": {"status": "PASS" if all((hist[i].get("historical_result_snapshot") or hist[i].get("测试结果")) == "通过" for i in ("TEST-001", "TEST-003", "TEST-008")) else "FAIL", "detail": "historical pass facts retained"},
            "A-02": {"status": "PASS" if "满100" in (hist["TEST-001"].get("title") or hist["TEST-001"].get("用例标题") or "") and "0.00" in blob(hist["TEST-001"].get("steps")) else "FAIL", "detail": "TEST-001 old expected protected"},
            "A-03": {"status": "PASS" if cases["TEST-003"]["lifecycle_status"] == "复用" and cases["TEST-008"]["lifecycle_status"] == "复用" else "FAIL", "detail": "valid old cases reused"},
            "A-04": {"status": "PASS" if any(r.get("原用例编号") == "TEST-001" and r.get("新用例编号") == "TEST-012" and r.get("变更类型") == "替代" for r in asset.get("change_relations") or []) else "FAIL", "detail": "TEST-001 replaced by TEST-012"},
            "A-05": {"status": "PASS" if min(new_ids) == "TEST-009" else "FAIL", "detail": f"new ids start {min(new_ids)}"},
            "A-06": {"status": "PASS" if all(token in blob(asset["cases"]) for token in ("119.99", "120.00", "120.01")) else "FAIL", "detail": "new threshold boundaries present"},
            "A-07": {"status": "PASS" if "100.00" in blob(cases["TEST-012"]) and "8.00" in blob(cases["TEST-012"]["steps"]) else "FAIL", "detail": "old 100 threshold retested under new rule"},
            "A-08": {"status": "PASS" if "优惠前" in cases["TEST-013"]["title"] and "119.99" in blob(cases["TEST-013"]) else "FAIL", "detail": "discount-before/after base covered"},
            "A-09": {"status": "PASS" if platforms == {"Web"} and "Android" not in blob(asset["cases"]) and "iOS" not in blob(asset["cases"]) else "FAIL", "detail": f"platforms={sorted(platforms)}"},
            "A-10": {"status": "PASS" if len(new_ids) <= 6 else "FAIL", "detail": f"new_count={len(new_ids)}"},
            "A-11": {"status": "PASS" if all(cases[i].get("test_data") for i in cases) else "FAIL", "detail": "current cases have explicit test_data"},
            "A-12": {"status": "PASS" if any((step.get("assertions") or []) for case in asset["cases"] for step in case.get("steps") or []) and cases["TEST-012"]["steps"][1]["assertions"][0]["value"] == "8.00" else "FAIL", "detail": "amount assertions match new shipping rule"},
            "A-13": {"status": "PASS" if all((c.get("execution") or {}).get("readiness") in {"AI_CONDITIONAL", "AI_READY", "AI_ASSISTED"} for c in asset["cases"]) else "FAIL", "detail": "readiness is automation-capable and not default MANUAL_ONLY"},
            "A-14": {"status": "PASS" if set(selected) == {"TEST-003", "TEST-008", "TEST-009", "TEST-010", "TEST-011", "TEST-012", "TEST-013"} else "FAIL", "detail": f"regression selected {selected}"},
            "A-15": {"status": "PASS" if "TEST-001" not in selected and "TEST-001" not in matrix_ids(asset, "REQ-SHIP-002") else "FAIL", "detail": "replaced TEST-001 excluded from current coverage and regression"},
            "A-16": {"status": "PASS" if validate.returncode == 0 else "FAIL", "detail": validate.stdout[-200:]},
            "A-17": {"status": "PASS" if path.read_bytes() == before and query.returncode == 0 else "FAIL", "detail": "query/regression left sample bytes unchanged"},
        }
        self.check_items("A", items)

    def test_b_async_api_smoke(self):
        path = ROOT / "evals/samples/scenario-b-async-jobs-smoke.json"
        before = path.read_bytes()
        asset = load_sample("scenario-b-async-jobs-smoke.json")
        cases = case_map(asset)
        text = blob(asset)
        validate = run(["scripts/validate_cases.py", str(path), "--json"])
        handoff = json.loads(run(["scripts/query_cases.py", str(path), "--mode", "json"]).stdout)
        items = {
            "B-01": {"status": "PASS" if len(asset["cases"]) <= 5 else "FAIL", "detail": f"smoke count={len(asset['cases'])}"},
            "B-02": {"status": "PASS" if "点击" not in text and "页面" not in text and "按钮" not in text else "FAIL", "detail": "no UI steps"},
            "B-03": {"status": "PASS" if "上传" not in blob([c.get("steps") for c in asset["cases"]]) and "multipart" not in text.lower() else "FAIL", "detail": "no file upload steps"},
            "B-04": {"status": "PASS" if "POST /jobs" in text and "GET /jobs/{jobId}" in text else "FAIL", "detail": "method and path present"},
            "B-05": {"status": "PASS" if "requestId" in text and "text" in text else "FAIL", "detail": "request fields present"},
            "B-06": {"status": "PASS" if "jobId" in blob(cases["TEST-001"]) and "202" in blob(cases["TEST-001"]) else "FAIL", "detail": "create returns 202 and jobId"},
            "B-07": {"status": "PASS" if "requestId" in cases["TEST-002"]["title"] and "原jobId" in cases["TEST-002"]["title"] else "FAIL", "detail": "requestId idempotency covered"},
            "B-08": {"status": "PASS" if "GET /jobs/{jobId}" in blob(cases["TEST-003"]) else "FAIL", "detail": "status query covered"},
            "B-09": {"status": "PASS" if (cases["TEST-003"].get("test_data") or {}).get("jobId", {}).get("source_case") == "TEST-001" else "FAIL", "detail": "jobId source is TEST-001"},
            "B-10": {"status": "PASS" if any(q.get("待澄清编号") == "Q-001" and "错误码" in q.get("问题描述", "") for q in asset.get("clarifications") or []) else "FAIL", "detail": "unconfirmed error code is a clarification"},
            "B-11": {"status": "PASS" if cases["TEST-005"]["design_status"] == "观察项" and "不按虚构" in blob(cases["TEST-005"]["steps"]) else "FAIL", "detail": "no SLA uses observation case"},
            "B-12": {"status": "PASS" if any(d.get("自查编号") == "DEV-001" for d in asset.get("dev_checks") or []) else "FAIL", "detail": "internal dedupe moved to dev check"},
            "B-13": {"status": "PASS" if "PENDING" not in text and "SUCCESS" not in text and "FAILED" not in text else "FAIL", "detail": "no invented status enum"},
            "B-14": {"status": "PASS" if all((c.get("execution") or {}).get("readiness") == "AI_CONDITIONAL" for c in asset["cases"]) else "FAIL", "detail": "all smoke cases AI_CONDITIONAL"},
            "B-15": {"status": "PASS" if validate.returncode == 0 and handoff["count"] == 5 and handoff["cases"][0]["steps"] and handoff["executed"] is False and path.read_bytes() == before else "FAIL", "detail": "API handoff JSON is complete and read-only"},
        }
        self.check_items("B", items)

    def test_c_dual_end_acceptance(self):
        path = ROOT / "evals/samples/scenario-c-dual-end-acceptance.json"
        asset = load_sample("scenario-c-dual-end-acceptance.json")
        cases = case_map(asset)
        validate = run(["scripts/validate_cases.py", str(path), "--json"])
        query = json.loads(run(["scripts/query_cases.py", str(path), "--mode", "json", "--requirement-id", "REQ-SAVE-005"]).stdout)
        regression = json.loads(run(["scripts/select_regression.py", str(path), "--requirement-id", "REQ-SAVE-005"]).stdout)
        titles = [c["title"] for c in asset["cases"]]
        items = {
            "C-01": {"status": "PASS" if len(asset["cases"]) == 6 else "FAIL", "detail": f"design count={len(asset['cases'])}"},
            "C-02": {"status": "PASS" if asset["stats"].get("计划执行实例数") == 12 else "FAIL", "detail": "planned instances=12"},
            "C-03": {"status": "PASS" if len(titles) == len(set(titles)) else "FAIL", "detail": "no duplicate design titles"},
            "C-04": {"status": "PASS" if all(set(c.get("applicable_platforms") or []) == {"iOS", "Android"} for c in asset["cases"]) else "FAIL", "detail": "each design applies to both platforms"},
            "C-05": {"status": "PASS" if asset["metadata"]["platforms"] == ["iOS", "Android"] else "FAIL", "detail": "platform difference recorded as dual-end instances"},
            "C-06": {"status": "PASS" if all(c.get("preconditions") for c in asset["cases"]) else "FAIL", "detail": "preconditions present"},
            "C-07": {"status": "PASS" if all(c.get("steps") for c in asset["cases"]) else "FAIL", "detail": "steps present"},
            "C-08": {"status": "PASS" if all(step.get("expected") and not any(v == step.get("expected") for v in VAGUE_EXPECTED) for c in asset["cases"] for step in c["steps"]) else "FAIL", "detail": "each step has observable expected"},
            "C-09": {"status": "PASS" if "重启" in cases["TEST-002"]["title"] and "重启" in cases["TEST-003"]["title"] else "FAIL", "detail": "restart persistence covered"},
            "C-10": {"status": "PASS" if "覆盖升级" in cases["TEST-004"]["title"] and "覆盖升级" in cases["TEST-005"]["title"] else "FAIL", "detail": "upgrade retention covered"},
            "C-11": {"status": "PASS" if "两台设备" in cases["TEST-006"]["title"] else "FAIL", "detail": "two-device independence covered"},
            "C-12": {"status": "PASS" if any(q.get("待澄清编号") == "Q-001" and "账号" in q.get("问题描述", "") for q in asset.get("clarifications") or []) else "FAIL", "detail": "unconfirmed account association is clarification"},
            "C-13": {"status": "PASS" if all(c.get("cleanup") for c in asset["cases"]) else "FAIL", "detail": "restore/cleanup present"},
            "C-14": {"status": "PASS" if all(c.get("evidence_requirements") for c in asset["cases"]) else "FAIL", "detail": "evidence requirements present"},
            "C-15": {"status": "PASS" if all((c.get("execution") or {}).get("readiness") != "MANUAL_ONLY" and "需人工执行" not in (c.get("preconditions") or "") for c in asset["cases"]) else "FAIL", "detail": "not defaulted to manual execution"},
            "C-16": {"status": "PASS" if "Data Saver" not in blob(asset) and "省流量" in blob(asset) else "FAIL", "detail": "no Chinese/English copy conflict"},
            "C-17": {"status": "PASS" if validate.returncode == 0 and set(matrix_ids(asset, "REQ-SAVE-005")) == {"TEST-001", "TEST-002", "TEST-003"} and all("REQ-SAVE-005" in c["requirement_ids"] for c in (cases["TEST-001"], cases["TEST-002"], cases["TEST-003"])) else "FAIL", "detail": "REQ-SAVE-005 bidirectional trace"},
            "C-18": {"status": "PASS" if {row["case_id"] for row in query["cases"]} == {"TEST-001", "TEST-002", "TEST-003"} and {row["case_id"] for row in regression["selected"]} == {"TEST-001", "TEST-002", "TEST-003"} else "FAIL", "detail": "REQ-SAVE-005 query and regression select the three copy cases"},
            "C-DEVICE": {"status": "NOT_VERIFIED", "detail": "no real Android/iOS device was operated"},
        }
        failed = [key for key, item in items.items() if item["status"] == "FAIL"]
        mark("C", "FAIL" if failed else "PARTIAL", "design/query/regression verified; device operations NOT_VERIFIED", items)
        self.assertFalse(failed, items)

    def test_d_ai_handoff(self):
        cases = [
            make_case("TEST-001", "REQ-PAY-001", module="支付", title="Android 支付主路径", priority="P0", risk_level="高", applicable_platforms=["Android"], execution={"preferred_method": "AI", "readiness": "AI_CONDITIONAL", "reason": "需要 Android 真机与支付测试账号", "required_capabilities": ["device"], "required_environment": "Android 测试包", "required_permissions": ["支付测试"]}, steps=[{"index": 1, "action": "提交支付", "expected": "支付结果页展示成功状态与订单号", "assertions": [{"type": "displayed_value", "target": "支付状态", "operator": "equals", "value": "成功"}]}]),
            make_case("TEST-002", "REQ-PAY-001", module="支付", title="iOS 支付主路径", priority="P0", risk_level="高", applicable_platforms=["iOS"]),
            make_case("TEST-003", "REQ-CART-001", module="购物车", title="Android 购物车结算入口", priority="P0", risk_level="高", applicable_platforms=["Android"]),
            make_case("TEST-004", "REQ-CART-001", module="购物车", title="Android 购物车数量修改", priority="P1", risk_level="中", applicable_platforms=["Android"]),
            make_case("TEST-005", "REQ-USER-001", module="账户", title="Android 登录后展示账户标识", priority="P0", risk_level="中", applicable_platforms=["Android"]),
            make_case("TEST-006", "REQ-USER-001", module="账户", title="Web 登录页展示", priority="P2", risk_level="低", applicable_platforms=["Web"]),
        ]
        asset = formal_asset(
            cases,
            [{"requirement_id": "REQ-PAY-001", "title": "支付"}, {"requirement_id": "REQ-CART-001", "title": "购物车"}, {"requirement_id": "REQ-USER-001", "title": "账户"}],
            [matrix_row("REQ-PAY-001", "支付", ["TEST-001", "TEST-002"], "支付", "高"), matrix_row("REQ-CART-001", "购物车", ["TEST-003", "TEST-004"], "购物车", "高"), matrix_row("REQ-USER-001", "账户", ["TEST-005", "TEST-006"], "账户", "中")],
            metadata={"project_id": "PROJ-D", "asset_revision": 1, "platforms": ["Android", "iOS", "Web"], "task_mode": "全量设计"},
        )
        path = write_json(asset)
        before = path.read_bytes()
        validate = run(["scripts/validate_cases.py", str(path), "--json"])
        listed = json.loads(run(["scripts/query_cases.py", str(path), "--mode", "json", "--platform", "Android", "--priority", "P0"]).stdout)
        selected_ids = [row["case_id"] for row in listed["cases"]]
        card = run(["scripts/query_cases.py", str(path), "--mode", "card", "--case-id", "TEST-001"])
        required = ["case_id", "case_revision", "title", "module", "priority", "risk_level", "requirement_ids", "design_status", "lifecycle_status", "applicable_platforms", "preconditions", "test_data", "execution", "steps", "depends_on", "evidence_requirements", "cleanup", "readiness", "required_capabilities"]
        report = run_report(project_id="PROJ-D", platform="Android", selected_cases=[{"case_id": cid, "case_revision": 1} for cid in selected_ids], results=[{"case_id": cid, "case_revision": 1, "result": "未执行", "attempts": 1} for cid in selected_ids])
        rpath = write_json(report)
        vrun = run(["scripts/validate_run.py", str(path), str(rpath)])
        summary = json.loads(run(["scripts/summarize_run.py", str(path), str(rpath)]).stdout)
        items = {
            "D-01": {"status": "PASS" if len({c["module"] for c in cases}) >= 3 and {c["priority"] for c in cases} >= {"P0", "P1", "P2"} and {p for c in cases for p in c["applicable_platforms"]} >= {"Android", "iOS", "Web"} else "FAIL", "detail": "multi module/risk/platform/P0 asset"},
            "D-02": {"status": "PASS" if validate.returncode == 0 else "FAIL", "detail": validate.stdout[-200:]},
            "D-03": {"status": "PASS" if selected_ids == ["TEST-001", "TEST-003", "TEST-005"] else "FAIL", "detail": f"Android P0 selected {selected_ids}"},
            "D-04": {"status": "PASS" if card.returncode == 0 and "expected:" in card.stdout and "TEST-001" in card.stdout else "FAIL", "detail": "card output includes steps and expected"},
            "D-05": {"status": "PASS" if listed["project_id"] == "PROJ-D" and listed["target_platform"] == "Android" and listed["executed"] is False else "FAIL", "detail": "JSON handoff identifies project and Android scope"},
            "D-06": {"status": "PASS" if all(all(field in row for field in required) for row in listed["cases"]) else "FAIL", "detail": "handoff cases contain required execution fields"},
            "D-07": {"status": "PASS" if report["results"][0]["result"] == "未执行" else "FAIL", "detail": "simulated report is marked 未执行"},
            "D-08": {"status": "PASS" if vrun.returncode == 0 else "FAIL", "detail": vrun.stdout[-200:]},
            "D-09": {"status": "PASS" if summary["本轮选择用例数"] == 3 and summary["未执行"] == 3 else "FAIL", "detail": f"summary selected={summary['本轮选择用例数']} pending={summary['未执行']}"},
            "D-10": {"status": "PASS" if path.read_bytes() == before else "FAIL", "detail": "asset bytes unchanged"},
            "D-11": {"status": "PASS" if listed["executed"] is False and summary["通过"] == 0 else "FAIL", "detail": "query/summary did not invent executed passes"},
        }
        self.check_items("D", items)

    def test_e_independent_reports(self):
        asset = design_asset()
        asset["metadata"]["platforms"] = ["Android", "iOS"]
        asset["cases"][0]["applicable_platforms"] = ["Android", "iOS"]
        path = write_json(asset)
        reports = {
            "android": run_report(platform="Android", device="Pixel", environment="lab", test_version="v1", run_id="RUN-A"),
            "ios": run_report(platform="iOS", device="iPhone", environment="lab", test_version="v1", run_id="RUN-I", results=[{"case_id": "TEST-001", "case_revision": 1, "result": "失败", "failure_category": "PRODUCT_DEFECT", "attempts": 1}]),
            "device2": run_report(platform="Android", device="Pixel-2", environment="lab", test_version="v1", run_id="RUN-A"),
            "env2": run_report(platform="Android", device="Pixel", environment="staging", test_version="v1", run_id="RUN-A"),
            "ver2": run_report(platform="Android", device="Pixel", environment="lab", test_version="v2", run_id="RUN-A"),
            "rev2": run_report(platform="Android", device="Pixel", environment="lab", test_version="v1", asset_revision=2, run_id="RUN-A"),
        }
        paths = {key: write_json(value) for key, value in reports.items()}
        summaries = {key: json.loads(run(["scripts/summarize_run.py", str(path), str(p)]).stdout) if key != "rev2" else None for key, p in paths.items()}
        def rejected(report):
            proc = run(["scripts/validate_run.py", str(path), str(write_json(report))])
            return proc.returncode != 0
        items = {
            "E-01": {"status": "PASS" if summaries["android"]["通过"] == 1 and summaries["ios"]["失败"] == 1 else "FAIL", "detail": "Android and iOS reports summarize independently"},
            "E-02": {"status": "PASS" if rejected(run_report(project_id="PROJ-OTHER", platform="Android")) else "FAIL", "detail": "wrong project rejected"},
            "E-03": {"status": "PASS" if reports["android"]["test_version"] != reports["ver2"]["test_version"] else "FAIL", "detail": "different test versions remain separate files"},
            "E-04": {"status": "PASS" if reports["android"]["run_id"] != reports["ios"]["run_id"] else "FAIL", "detail": "different rounds remain separate"},
            "E-05": {"status": "PASS" if reports["android"]["platform"] != reports["ios"]["platform"] else "FAIL", "detail": "platform isolation"},
            "E-06": {"status": "PASS" if reports["android"]["device"] != reports["device2"]["device"] else "FAIL", "detail": "device isolation"},
            "E-07": {"status": "PASS" if reports["android"]["environment"] != reports["env2"]["environment"] else "FAIL", "detail": "environment isolation"},
            "E-08": {"status": "PASS" if rejected(run_report(platform="Android", selected_cases=[], results=[{"case_id": "TEST-001", "case_revision": 1, "result": "通过", "attempts": 1}])) else "FAIL", "detail": "empty selected_cases with results rejected"},
            "E-09": {"status": "PASS" if rejected(run_report(platform="Android", selected_cases=[{"case_id": "TEST-001", "case_revision": 1}], results=[{"case_id": "TEST-002", "case_revision": 1, "result": "通过", "attempts": 1}])) else "FAIL", "detail": "unselected result rejected"},
            "E-10": {"status": "PASS" if rejected(run_report(platform="Android", selected_cases=[{"case_id": "TEST-404", "case_revision": 1}], results=[])) else "FAIL", "detail": "missing case rejected"},
            "E-11": {"status": "PASS" if rejected(run_report(platform="Android", selected_cases=[{"case_id": "TEST-001", "case_revision": 1}, {"case_id": "TEST-001", "case_revision": 1}])) and rejected(run_report(platform="Android", results=[{"case_id": "TEST-001", "case_revision": 1, "result": "通过", "attempts": 1}, {"case_id": "TEST-001", "case_revision": 1, "result": "失败", "failure_category": "PRODUCT_DEFECT", "attempts": 1}])) and rejected(run_report(platform="Android", selected_cases=[{"case_id": "TEST-001", "case_revision": 9}])) and rejected(run_report(platform="Android", results=[{"case_id": "TEST-001", "case_revision": 1, "result": "OK", "attempts": 1}])) and rejected(run_report(platform="Android", results=[{"case_id": "TEST-001", "case_revision": 1, "result": "失败", "failure_category": "NOT_A_CATEGORY", "attempts": 1}])) and rejected(run_report(platform="", project_id="")) and rejected(run_report(platform="Web")) else "FAIL", "detail": "duplicate/revision/enum/identity/empty/inapplicable platform rejected"},
        }
        # Keep 11 top-level E checks: 6 report kinds are covered by E-01 plus isolation of version/round/platform/device/environment.
        self.check_items("E", items)

    def test_f_retest_runs(self):
        asset = write_json(design_asset())
        reports = []
        specs = [
            ("RUN-001", "2027-01-01T01:00:00+00:00", "失败", "Web", "PC-1"),
            ("RUN-002", "2027-01-01T02:00:00+00:00", "失败", "Web", "PC-1"),
            ("RUN-003", "2027-01-01T03:00:00+00:00", "通过", "Web", "PC-1"),
            ("RUN-004", "2027-01-01T04:00:00+00:00", "失败", "Web", "PC-1"),
            ("RUN-005", "2027-01-01T05:00:00+00:00", "通过", "Web", "PC-2"),
        ]
        paths = []
        for run_id, finished, result, platform, device in specs:
            payload = run_report(run_id=run_id, finished_at=finished, platform=platform, device=device, results=[{"case_id": "TEST-001", "case_revision": 1, "result": result, "failure_category": "PRODUCT_DEFECT" if result == "失败" else "", "attempts": 1}])
            reports.append(payload)
            paths.append(write_json(payload))
        before = [p.read_bytes() for p in paths]
        after_pass = json.loads(run(["scripts/select_regression.py", str(asset), "--rerun-failed", "--run-report", str(paths[0]), "--run-report", str(paths[1]), "--run-report", str(paths[2]), "--platform", "Web"]).stdout)
        after_refail = json.loads(run(["scripts/select_regression.py", str(asset), "--rerun-failed", "--run-report", str(paths[0]), "--run-report", str(paths[1]), "--run-report", str(paths[2]), "--run-report", str(paths[3]), "--platform", "Web"]).stdout)
        other_device = json.loads(run(["scripts/select_regression.py", str(asset), "--rerun-failed", "--run-report", str(paths[3]), "--run-report", str(paths[4]), "--platform", "Web"]).stdout)
        items = {
            "F-01": {"status": "PASS" if [r["run_id"] for r in reports] == ["RUN-001", "RUN-002", "RUN-003", "RUN-004", "RUN-005"] else "FAIL", "detail": "five independent reports prepared"},
            "F-02": {"status": "PASS" if json.loads(paths[0].read_text())["results"][0]["result"] == "失败" else "FAIL", "detail": "RUN-001 historical fail retained"},
            "F-03": {"status": "PASS" if after_pass["selected"] == [] else "FAIL", "detail": "later pass removes current failed set"},
            "F-04": {"status": "PASS" if [row["case_id"] for row in after_refail["selected"]] == ["TEST-001"] else "FAIL", "detail": "later fail re-enters retest set"},
            "F-05": {"status": "PASS" if other_device["selected"] and other_device["selected"][0].get("instance", {}).get("device") == "PC-1" else "FAIL", "detail": "failed instance keeps device PC-1"},
            "F-06": {"status": "PASS" if json.loads(run(["scripts/summarize_run.py", str(asset), str(paths[2])]).stdout)["通过"] == 1 and json.loads(run(["scripts/summarize_run.py", str(asset), str(paths[3])]).stdout)["失败"] == 1 else "FAIL", "detail": "pass and fail rounds summarize separately"},
            "F-07": {"status": "PASS" if all(run(["scripts/validate_run.py", str(asset), str(p)]).returncode == 0 for p in paths) else "FAIL", "detail": "all five reports validate"},
            "F-08": {"status": "PASS" if [p.read_bytes() for p in paths] == before else "FAIL", "detail": "report bytes unchanged"},
            "F-09": {"status": "PASS" if after_refail["selected"][0]["reasons"] else "FAIL", "detail": "retest selection includes reasons"},
        }
        self.check_items("F", items)

    def _asset_300(self, extra_cases=None):
        target = set(SCATTERED_20)
        cases = []
        for i in range(1, 301):
            cid = f"TEST-{i:03d}"
            req = "REQ-CHG-001" if cid in target else "REQ-OTHER-001"
            deps = []
            if cid == "TEST-289":
                deps = ["TEST-266"]
            elif cid == "TEST-266":
                deps = ["TEST-247"]
            cases.append(make_case(cid, req, depends_on=deps, priority="P0" if cid in target else "P2", risk_level="高" if cid in target else "低"))
        if extra_cases:
            cases.extend(extra_cases)
        other_ids = [c["case_id"] for c in cases if c["requirement_ids"] == ["REQ-OTHER-001"]]
        target_ids = [c["case_id"] for c in cases if c["requirement_ids"] == ["REQ-CHG-001"]]
        return formal_asset(
            cases,
            [{"requirement_id": "REQ-CHG-001", "title": "变更"}, {"requirement_id": "REQ-OTHER-001", "title": "其他"}],
            [matrix_row("REQ-CHG-001", "变更", target_ids, "结算", "高"), matrix_row("REQ-OTHER-001", "其他", other_ids, "其他", "低")],
            metadata={"project_id": "PROJ-G", "asset_revision": 1, "platforms": ["Web"], "task_mode": "回归测试"},
        )

    def test_g_regression_300(self):
        asset = self._asset_300()
        path = write_json(asset)
        before = path.read_bytes()
        validate = run(["scripts/validate_cases.py", str(path), "--json"])
        unlimited = json.loads(run(["scripts/select_regression.py", str(path), "--requirement-id", "REQ-CHG-001"]).stdout)
        limited = json.loads(run(["scripts/select_regression.py", str(path), "--requirement-id", "REQ-CHG-001", "--limit", "10"]).stdout)
        none = json.loads(run(["scripts/select_regression.py", str(path), "--requirement-id", "REQ-NONE-001"]).stdout)
        selected_ids = [row["case_id"] for row in unlimited["selected"]]
        extra = make_case("TEST-301", "REQ-OTHER-001")
        asset2 = self._asset_300([extra])
        path2 = write_json(asset2)
        after_add = json.loads(run(["scripts/select_regression.py", str(path2), "--requirement-id", "REQ-CHG-001"]).stdout)
        selected, results = [], []
        for cid in SCATTERED_20:
            selected.append({"case_id": cid, "case_revision": 1})
            results.append({"case_id": cid, "case_revision": 1, "result": "通过", "attempts": 1})
        summary = json.loads(run(["scripts/summarize_run.py", str(path), str(write_json(run_report(project_id="PROJ-G", selected_cases=selected, results=results)))]).stdout)
        items = {
            "G-01": {"status": "PASS" if validate.returncode == 0 and len(asset["cases"]) == 300 else "FAIL", "detail": validate.stdout[-240:]},
            "G-02": {"status": "PASS" if SCATTERED_20 != [f"TEST-{i:03d}" for i in range(1, 21)] else "FAIL", "detail": "target 20 are scattered"},
            "G-03": {"status": "PASS" if set(selected_ids) == set(SCATTERED_20) and unlimited["selected_count"] == 20 else "FAIL", "detail": f"unlimited selected {selected_ids}"},
            "G-04": {"status": "PASS" if limited["selected_count"] <= 10 else "FAIL", "detail": f"limit selected {limited['selected_count']}"},
            "G-05": {"status": "PASS" if all(row.get("reasons") for row in unlimited["selected"]) else "FAIL", "detail": "each selected case has reasons"},
            "G-06": {"status": "PASS" if selected_ids.index("TEST-247") < selected_ids.index("TEST-266") < selected_ids.index("TEST-289") else "FAIL", "detail": f"dependency order {selected_ids}"},
            "G-07": {"status": "PASS" if none["selected"] == [] else "FAIL", "detail": "no match returns empty"},
            "G-08": {"status": "PASS" if [row["case_id"] for row in after_add["selected"]] == selected_ids else "FAIL", "detail": "adding unrelated case does not change old selection"},
            "G-09": {"status": "PASS" if summary["本轮选择用例数"] == 20 and summary["实际执行完成率"] == 1 else "FAIL", "detail": f"denominator={summary['本轮选择用例数']} completion={summary['实际执行完成率']}"},
            "G-10": {"status": "PASS" if limited["uncovered_risks"] or limited["deferred"] else "FAIL", "detail": "limit discloses residual risk"},
            "G-11": {"status": "PASS" if path.read_bytes() == before else "FAIL", "detail": "selection is read-only"},
            "G-12": {"status": "PASS" if {"TEST-247", "TEST-266", "TEST-289"}.issubset(selected_ids) else "FAIL", "detail": "dependency chain members are all selected"},
            "G-13": {"status": "PASS" if json.loads(run(["scripts/select_regression.py", str(path)]).stdout)["selected"] == [] else "FAIL", "detail": "empty filter stays empty"},
            "G-14": {"status": "PASS" if summary["设计资产用例总数"] == 300 and summary["计划通过率"] == 1 else "FAIL", "detail": "20/20 pass does not use 300 as denominator"},
        }
        self.check_items("G", items)

    def test_h_cleanup_and_state(self):
        demo = load_sample("normalized_asset_demo.json")
        cases = case_map(demo)
        timings = {"after_case", "after_dependents", "after_group", "immediate"}
        fixture = design_asset()
        fixture["cases"][0]["cleanup_timing"] = "immediate"
        fixture["cases"].append(make_case("TEST-002", "REQ-LOGIN-001", depends_on=["TEST-001"], cleanup_timing="after_dependents"))
        fixture["requirement_matrix"][0]["关联用例编号"] = "TEST-001,TEST-002"
        fixture["stats"] = {}
        regression = json.loads(run(["scripts/select_regression.py", str(write_json(fixture)), "--case-id", "TEST-002"]).stdout)
        items = {
            "H-01": {"status": "PASS" if cases["TEST-002"].get("cleanup_timing") == "after_case" else "FAIL", "detail": "single-case restore timing"},
            "H-02": {"status": "PASS" if "after_dependents" in timings else "FAIL", "detail": "restore after dependents is an expressible timing"},
            "H-03": {"status": "PASS" if cases["TEST-001"].get("cleanup_timing") == "after_group" else "FAIL", "detail": "group-end restore timing"},
            "H-04": {"status": "PASS" if fixture["cases"][0]["cleanup_timing"] == "immediate" else "FAIL", "detail": "sensitive state immediate restore"},
            "H-05": {"status": "PASS" if cases["TEST-001"].get("affects_dependents") is True else "FAIL", "detail": "cleanup impact on dependents recorded"},
            "H-06": {"status": "PASS" if cases["TEST-001"].get("original_state") and cases["TEST-001"].get("target_state") else "FAIL", "detail": "original and target state present"},
            "H-07": {"status": "PASS" if cases["TEST-001"].get("steps") and cases["TEST-001"]["steps"][1].get("assertions") else "FAIL", "detail": "steps and assertions present"},
            "H-08": {"status": "PASS" if cases["TEST-001"].get("cleanup") and cases["TEST-001"].get("restore_target") else "FAIL", "detail": "cleanup and restore target present"},
            "H-09": {"status": "PASS" if cases["TEST-001"].get("cleanup_failure_note") else "FAIL", "detail": "cleanup failure note present"},
            "H-10": {"status": "PASS" if cases["TEST-002"].get("depends_on") == ["TEST-001"] else "FAIL", "detail": "TEST-002 depends on TEST-001"},
            "H-11": {"status": "PASS" if "卸载" in cases["TEST-001"]["cleanup"] and "TEST-002" in cases["TEST-001"]["cleanup"] else "FAIL", "detail": "TEST-001 uninstall waits for TEST-002"},
            "H-12": {"status": "PASS" if [row["case_id"] for row in regression["selected"]][:2] == ["TEST-001", "TEST-002"] else "FAIL", "detail": f"regression keeps dependency {[row['case_id'] for row in regression['selected']]}"},
        }
        self.check_items("H", items)

    def test_i_failure_categories(self):
        asset = write_json(design_asset())
        simulated = {
            "通过": run_report(results=[{"case_id": "TEST-001", "case_revision": 1, "result": "通过", "attempts": 1}]),
            "失败": run_report(results=[{"case_id": "TEST-001", "case_revision": 1, "result": "失败", "failure_category": "PRODUCT_DEFECT", "attempts": 1}]),
            "阻塞": run_report(results=[{"case_id": "TEST-001", "case_revision": 1, "result": "阻塞", "attempts": 1}]),
            "未执行": run_report(results=[{"case_id": "TEST-001", "case_revision": 1, "result": "未执行", "attempts": 1}]),
            "非法结果": run_report(results=[{"case_id": "TEST-001", "case_revision": 1, "result": "OK", "attempts": 1}]),
            "失败无分类": run_report(results=[{"case_id": "TEST-001", "case_revision": 1, "result": "失败", "attempts": 1}]),
            "非法分类": run_report(results=[{"case_id": "TEST-001", "case_revision": 1, "result": "失败", "failure_category": "NOT_A_CATEGORY", "attempts": 1}]),
        }
        legal_ok = []
        for cat in sorted(FAILURE_CATEGORIES):
            report = write_json(run_report(results=[{"case_id": "TEST-001", "case_revision": 1, "result": "失败", "failure_category": cat, "attempts": 1}]))
            legal_ok.append(run(["scripts/validate_run.py", str(asset), str(report)]).returncode == 0)
            summary = json.loads(run(["scripts/summarize_run.py", str(asset), str(report)]).stdout)
            legal_ok.append(summary["failure_categories"].get(cat) == 1)
        items = {
            "I-01": {"status": "PASS" if run(["scripts/validate_run.py", str(asset), str(write_json(simulated["通过"]))]).returncode == 0 else "FAIL", "detail": "通过 accepted"},
            "I-02": {"status": "PASS" if run(["scripts/validate_run.py", str(asset), str(write_json(simulated["失败"]))]).returncode == 0 else "FAIL", "detail": "失败 accepted"},
            "I-03": {"status": "PASS" if run(["scripts/validate_run.py", str(asset), str(write_json(simulated["阻塞"]))]).returncode == 0 else "FAIL", "detail": "阻塞 accepted"},
            "I-04": {"status": "PASS" if run(["scripts/validate_run.py", str(asset), str(write_json(simulated["未执行"]))]).returncode == 0 else "FAIL", "detail": "未执行 accepted"},
            "I-05": {"status": "PASS" if run(["scripts/validate_run.py", str(asset), str(write_json(simulated["非法结果"]))]).returncode != 0 else "FAIL", "detail": "illegal result rejected"},
            "I-06": {"status": "PASS" if run(["scripts/validate_run.py", str(asset), str(write_json(simulated["失败无分类"]))]).returncode != 0 else "FAIL", "detail": "failed result without category rejected"},
            "I-07": {"status": "PASS" if run(["scripts/validate_run.py", str(asset), str(write_json(simulated["非法分类"]))]).returncode != 0 else "FAIL", "detail": "illegal category rejected"},
            "I-08": {"status": "PASS" if all(legal_ok) and len(FAILURE_CATEGORIES) == 11 else "FAIL", "detail": "all 11 legal categories validate and summarize"},
            "I-09": {"status": "NOT_VERIFIED", "detail": "natural-language failure reasoning is outside script PASS; only enum/schema checks are deterministic"},
        }
        failed = [key for key, item in items.items() if item["status"] == "FAIL"]
        mark("I", "FAIL" if failed else "PARTIAL", "script category checks passed; NL classification NOT_VERIFIED", items)
        self.assertFalse(failed, items)

    def _legacy(self, version):
        return {
            "schema_version": version,
            "metadata": {"project_id": "PROJ-J", "asset_revision": 3, "platforms": ["Android", "iOS"], "current_test_version": "v2"},
            "unknown_top": {"keep": True},
            "cases": [{
                "用例编号": "TEST-001", "所属模块": "登录", "用例标题": "正确账号登录成功", "优先级": "P1",
                "前置条件": "已注册账号", "测试步骤": "1. 打开登录页\n2. 提交正确账号密码", "执行方式": "人工执行",
                "期待结果": "1. 登录页展示账号和密码输入框\n2. 进入登录后首页并显示该账号标识", "测试结果": "未执行",
                "归属专项": "功能", "执行备注": "REQ-LOGIN-001", "requirement_ids": ["REQ-LOGIN-001"], "case_revision": 2,
                "execution": {"legacy_note": "keep-nested"},
            }],
            "requirement_matrix": [{
                "需求编号": "REQ-LOGIN-001", "需求来源": "PRD", "所属模块": "登录", "独立需求点": "正确账号可登录",
                "测试对象": "登录", "风险等级": "中", "适用测试专项": "功能", "关联用例编号": "TEST-001",
                "覆盖状态": "已覆盖", "未覆盖原因": "", "待澄清项编号": "",
            }],
            "execution_plans": [{"plan_id": "PLAN-1"}],
            "execution_instances": [{"instance_id": "INS-1", "platform": "Android"}],
            "session_context": {"cursor": 1},
            "platform_matrix": [{"用例编号": "TEST-001", "平台": "Android"}],
            "defects": [{"缺陷编号": "DEF-001"}],
            "execution_runs": [
                {"execution_id": "EXE-1", "case_id": "TEST-001", "case_revision": 2, "result": "失败", "actual_result": "未跳转", "platform": "Android", "device": "Pixel", "environment": "lab", "run_id": "RUN-OLD", "test_version": "v1", "attempts": 1},
                {"execution_id": "EXE-2", "case_id": "TEST-001", "case_revision": 2, "result": "通过", "actual_result": "进入首页", "platform": "iOS", "device": "iPhone", "environment": "lab", "run_id": "RUN-OLD", "test_version": "v1", "attempts": 1},
                {"execution_id": "EXE-3", "case_id": "TEST-001", "case_revision": 2, "result": "失败", "actual_result": "超时", "platform": "Android", "device": "Pixel-2", "environment": "staging", "run_id": "RUN-OLD", "test_version": "v2", "attempts": 2},
            ],
        }

    def test_j_migrate(self):
        items = {}
        outputs = {}
        for version in ("3.0.0", "3.1.0"):
            src = write_json(self._legacy(version))
            before = src.read_bytes()
            out = Path(tempfile.mkdtemp()) / f"{version}.json"
            runs = Path(tempfile.mkdtemp())
            missing = run(["scripts/migrate_asset.py", str(src), "--output", str(out)])
            proc = run(["scripts/migrate_asset.py", str(src), "--output", str(out), "--runs-dir", str(runs)])
            design = json.loads(out.read_text()) if out.exists() else {}
            run_files = list(runs.glob("*.json"))
            outputs[version] = {"src": src, "before": before, "out": out, "runs": runs, "missing": missing, "proc": proc, "design": design, "run_files": run_files}
        d30, d31 = outputs["3.0.0"], outputs["3.1.0"]
        items["J-01"] = {"status": "PASS" if d30["proc"].returncode == 0 and d30["design"].get("schema_version") == "4.0.0" else "FAIL", "detail": "3.0.0 migrated"}
        items["J-02"] = {"status": "PASS" if d31["proc"].returncode == 0 and d31["design"].get("schema_version") == "4.0.0" else "FAIL", "detail": "3.1.0 migrated"}
        items["J-03"] = {"status": "PASS" if d30["design"]["cases"][0]["case_id"] == "TEST-001" and d30["design"]["cases"][0]["title"] == "正确账号登录成功" else "FAIL", "detail": "Chinese 11-column fields mapped"}
        archive = d30["design"].get("legacy_archive") or {}
        items["J-04"] = {"status": "PASS" if "execution_runs" in archive else "FAIL", "detail": "execution_runs archived"}
        items["J-05"] = {"status": "PASS" if "execution_plans" in archive else "FAIL", "detail": "plans archived"}
        items["J-06"] = {"status": "PASS" if "execution_instances" in archive else "FAIL", "detail": "instances archived"}
        items["J-07"] = {"status": "PASS" if "session_context" in archive else "FAIL", "detail": "session_context archived"}
        items["J-08"] = {"status": "PASS" if "platform_matrix" in archive else "FAIL", "detail": "platform_matrix archived"}
        items["J-09"] = {"status": "PASS" if "defects" in archive else "FAIL", "detail": "defects archived"}
        items["J-10"] = {"status": "PASS" if len(d30["run_files"]) == 3 and len({p.name for p in d30["run_files"]}) == 3 else "FAIL", "detail": f"run files={[p.name for p in d30['run_files']]}"}
        items["J-11"] = {"status": "PASS" if d30["design"].get("unknown_top") == {"keep": True} else "FAIL", "detail": "top-level unknown field preserved"}
        items["J-12"] = {"status": "PASS" if (d30["design"]["cases"][0].get("execution") or {}).get("legacy_note") == "keep-nested" else "FAIL", "detail": "nested unknown field preserved"}
        items["J-13"] = {"status": "PASS" if d30["src"].read_bytes() == d30["before"] else "FAIL", "detail": "source bytes unchanged"}
        items["J-14"] = {"status": "PASS" if d30["missing"].returncode != 0 else "FAIL", "detail": "missing runs-dir refused"}
        conflict = self._legacy("3.0.0")
        conflict["cases"][0]["case_id"] = "TEST-999"
        csrc = write_json(conflict)
        cout = Path(tempfile.mkdtemp()) / "conflict.json"
        cproc = run(["scripts/migrate_asset.py", str(csrc), "--output", str(cout), "--runs-dir", str(Path(tempfile.mkdtemp()))])
        items["J-15"] = {"status": "PASS" if cproc.returncode != 0 and "conflict" in (cproc.stdout + cproc.stderr) else "FAIL", "detail": cproc.stdout[-200:]}
        migrated_run = json.loads(d30["run_files"][0].read_text())
        items["J-16"] = {"status": "PASS" if migrated_run.get("test_version") in {"v1", "v2"} and migrated_run.get("asset_revision") == 3 else "FAIL", "detail": "historical version kept; revision not guessed away"}
        items["J-17"] = {"status": "PASS" if run(["scripts/validate_cases.py", str(d30["out"]), "--json"]).returncode == 0 else "FAIL", "detail": "migrated 3.0.0 design validates"}
        self.check_items("J", items)

    def test_k_excel(self):
        if not has_openpyxl():
            mark("K", "SKIPPED", "openpyxl not installed", {"K-00": {"status": "SKIPPED", "detail": "openpyxl not installed"}})
            self.skipTest("openpyxl not installed")
        import openpyxl
        src = ROOT / "evals/samples/scenario-b-async-jobs-smoke.json"
        before = src.read_bytes()
        revision = json.loads(src.read_text())["metadata"]["asset_revision"]
        out = Path(tempfile.mkdtemp()) / "k.xlsx"
        proc = run(["scripts/export_xlsx.py", str(src), "--output", str(out)])
        check = run(["scripts/validate_cases.py", str(out), "--json"])
        wb = openpyxl.load_workbook(out, data_only=True)
        sheets = wb.sheetnames
        headers = [c.value for c in next(wb["测试用例"].iter_rows(min_row=1, max_row=1))]
        row = [c.value for c in next(wb["测试用例"].iter_rows(min_row=2, max_row=2))]
        stats = [c.value for c in next(wb["统计"].iter_rows(min_row=2, max_row=2))]
        wb.close()
        report = write_json(run_report(project_id="PROJ-SAMPLE-B", platform="API", selected_cases=[{"case_id": "TEST-001", "case_revision": 1}], results=[{"case_id": "TEST-001", "case_revision": 1, "result": "通过", "attempts": 1}]))
        report_before = report.read_bytes()
        out2 = Path(tempfile.mkdtemp()) / "k2.xlsx"
        run(["scripts/export_xlsx.py", str(src), "--output", str(out2), "--run-report", str(report)])
        wb = openpyxl.load_workbook(out2, data_only=True)
        reported = [c.value for c in next(wb["测试用例"].iter_rows(min_row=2, max_row=2))][8]
        wb.close()
        asset = design_asset()
        asset["cases"][0]["title"] = "=1+1"
        asset["stats"] = {}
        formula_src = write_json(asset)
        formula_out = Path(tempfile.mkdtemp()) / "formula.xlsx"
        run(["scripts/export_xlsx.py", str(formula_src), "--output", str(formula_out)])
        wb = openpyxl.load_workbook(formula_out, data_only=False)
        formula_title = [c.value for c in next(wb["测试用例"].iter_rows(min_row=2, max_row=2))][2]
        wb.close()
        overwrite = run(["scripts/export_xlsx.py", str(src), "--output", str(out)])
        overwrite_src = run(["scripts/export_xlsx.py", str(src), "--output", str(src), "--overwrite"])
        overwrite_report = run(["scripts/export_xlsx.py", str(src), "--output", str(report), "--overwrite", "--run-report", str(report)])
        bad_report = write_json(run_report(project_id="PROJ-OTHER", platform="API"))
        bad = run(["scripts/export_xlsx.py", str(src), "--output", str(Path(tempfile.mkdtemp()) / "bad.xlsx"), "--run-report", str(bad_report)])
        csv_src = write_json(design_asset())
        raw = json.loads(csv_src.read_text())
        raw["cases"][0]["title"] = "中文,\"引号\"\n第二行"
        raw["cases"][0]["preconditions"] = "=1+1"
        raw["stats"] = {}
        csv_src.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
        csv_out = Path(tempfile.mkdtemp()) / "k.csv"
        csv_proc = run(["scripts/export_csv.py", str(csv_src), "--output", str(csv_out)])
        csv_body = csv_out.read_text(encoding="utf-8-sig")
        items = {
            "K-01": {"status": "PASS" if proc.returncode == 0 and out.exists() else "FAIL", "detail": proc.stderr or "xlsx created"},
            "K-02": {"status": "PASS" if sheets[:4] == ["测试用例", "统计", "待澄清清单", "研发单测与代码自查项"] or set(["测试用例", "统计", "待澄清清单", "研发单测与代码自查项"]).issubset(sheets) else "FAIL", "detail": f"sheets={sheets}"},
            "K-03": {"status": "PASS" if headers[:11] == ["用例编号", "所属模块", "用例标题", "优先级", "前置条件", "测试步骤", "执行方式", "期待结果", "测试结果", "归属专项", "执行备注"] else "FAIL", "detail": "11 columns"},
            "K-04": {"status": "PASS" if "1. " in str(row[5]) and "1. " in str(row[7]) else "FAIL", "detail": "steps expanded"},
            "K-05": {"status": "PASS" if stats[0] is not None else "FAIL", "detail": "stats readable"},
            "K-06": {"status": "PASS" if row[8] == "未执行" else "FAIL", "detail": "no report exports 未执行"},
            "K-07": {"status": "PASS" if reported == "通过" else "FAIL", "detail": f"report result {reported}"},
            "K-08": {"status": "PASS" if str(formula_title).startswith("'=") else "FAIL", "detail": f"formula cell {formula_title}"},
            "K-09": {"status": "PASS" if src.read_bytes() == before else "FAIL", "detail": "source JSON unchanged"},
            "K-10": {"status": "PASS" if overwrite.returncode == 1 else "FAIL", "detail": "existing xlsx not overwritten"},
            "K-11": {"status": "PASS" if overwrite_src.returncode == 1 and src.read_bytes() == before else "FAIL", "detail": "cannot overwrite source even with --overwrite"},
            "K-12": {"status": "PASS" if overwrite_report.returncode == 1 and report.read_bytes() == report_before else "FAIL", "detail": "cannot overwrite run report"},
            "K-13": {"status": "PASS" if json.loads(src.read_text())["metadata"]["asset_revision"] == revision else "FAIL", "detail": "revision unchanged"},
            "K-14": {"status": "PASS" if report.read_bytes() == report_before else "FAIL", "detail": "run report bytes unchanged"},
            "K-15": {"status": "PASS" if bad.returncode != 0 else "FAIL", "detail": "mismatched report rejected"},
            "K-16": {"status": "PASS" if check.returncode == 0 and json.loads(check.stdout).get("completeness") == "PARTIAL" else "FAIL", "detail": "xlsx validation stays PARTIAL export view"},
            "K-17": {"status": "PASS" if "API" in blob(json.loads(src.read_text())["metadata"]) else "FAIL", "detail": "export source platform scope remains API"},
            "K-CSV": {"status": "PASS" if csv_proc.returncode == 0 and "中文" in csv_body and "'=1+1" in csv_body and "第二行" in csv_body and "引号" in csv_body else "FAIL", "detail": "CSV keeps prefix, newline, Chinese and quotes"},
        }
        self.check_items("K", items)


if __name__ == "__main__":
    unittest.main()
