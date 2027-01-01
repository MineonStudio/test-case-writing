#!/usr/bin/env python3
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "validate_cases.py"
SAMPLES = ROOT / "evals" / "samples"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import formal_asset  # noqa: E402
from validate_cases import MAIN_COLUMNS  # noqa: E402


def run(path):
    proc = subprocess.run([sys.executable, str(SCRIPT), str(path), "--json"], capture_output=True, text=True)
    report = json.loads(proc.stdout)
    return proc.returncode, report


def base_case(**overrides):
    case = {
        "用例编号": "TEST-001",
        "所属模块": "登录",
        "用例标题": "正确账号登录成功",
        "优先级": "P0",
        "前置条件": "已注册账号",
        "测试步骤": "1. 打开登录页\n2. 输入正确账号密码并提交",
        "执行方式": "人工执行",
        "execution_reason": "需人工核对",
        "期待结果": "1. 登录页展示账号和密码输入框\n2. 进入登录后首页，并显示该账号标识",
        "测试结果": "未执行",
        "归属专项": "功能",
        "执行备注": "REQ-LOGIN-001",
    }
    case.update(overrides)
    return case


class CaseValidatorTests(unittest.TestCase):
    def write(self, payload):
        data = formal_asset()
        if "cases" in payload:
            data["cases"] = payload["cases"]
            data["execution_plans"][0]["selected_case_ids"] = [c.get("用例编号") or c.get("case_id") for c in payload["cases"]]
            data["stats"] = {}
        if "stats" in payload:
            data["stats"].update(payload["stats"])
        for key in ("historical_cases", "change_relations", "platform_matrix", "task_mode", "requirement_matrix"):
            if key in payload:
                data[key] = payload[key]
        tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump(data, tmp, ensure_ascii=False)
        tmp.close()
        self.addCleanup(lambda: Path(tmp.name).unlink(missing_ok=True))
        return Path(tmp.name)

    def test_normal_input(self):
        path = self.write({"cases": [base_case()], "stats": {"用例总数": 1}})
        code, report = run(path)
        self.assertEqual(code, 0, report)
        self.assertTrue(report["ok"])

    def test_missing_field(self):
        case = base_case()
        del case["期待结果"]
        path = self.write({"cases": [case]})
        code, report = run(path)
        self.assertEqual(code, 1)
        self.assertTrue(any(f["code"] in {"MISSING_FIELD", "STEP_EMPTY", "STEP_NUMBERING", "STEP_EXPECT_MISMATCH"} for f in report["findings"]))

    def test_duplicate_id(self):
        path = self.write({"cases": [base_case(), base_case(**{"用例标题": "另一条"})]})
        code, report = run(path)
        self.assertEqual(code, 1)
        self.assertTrue(any(f["code"] == "DUP_ID" for f in report["findings"]))

    def test_step_expect_mismatch(self):
        case = base_case(**{"期待结果": "1. 仅一步预期"})
        path = self.write({"cases": [case]})
        code, report = run(path)
        self.assertEqual(code, 1)
        self.assertTrue(any(f["code"] == "STEP_EXPECT_MISMATCH" for f in report["findings"]))

    def test_wrong_stats(self):
        path = self.write({"cases": [base_case()], "stats": {"用例总数": 9, "P0条数": 1}})
        code, report = run(path)
        self.assertEqual(code, 1)
        self.assertTrue(any(f["code"] == "STATS" for f in report["findings"]))

    def test_history_replacement(self):
        historical = base_case(**{"测试结果": "通过", "期待结果": "1. 登录页展示账号和密码输入框\n2. 进入登录后首页，并显示该账号标识"})
        current_old = dict(historical)
        current_old["测试结果"] = "未执行"
        replacement = base_case(**{"用例编号": "TEST-002", "用例标题": "新规则下正确账号登录成功", "测试结果": "未执行"})
        payload = {
            "task_mode": "增量设计",
            "historical_cases": [historical],
            "cases": [current_old, replacement],
            "change_relations": [
                {
                    "原用例编号": "TEST-001",
                    "新用例编号": "TEST-002",
                    "变更类型": "替代",
                    "变更原因": "登录成功落地页变化",
                    "生效版本": "v2",
                    "失效版本": "v1",
                    "当前是否参与执行": "否",
                }
            ],
        }
        path = self.write(payload)
        code, report = run(path)
        self.assertEqual(code, 0, report)

        overwritten = dict(current_old)
        overwritten["期待结果"] = "1. 登录页展示账号和密码输入框\n2. 进入新首页"
        overwritten["测试步骤"] = "1. 打开登录页\n2. 输入正确账号密码并提交"
        payload["cases"] = [overwritten, replacement]
        path = self.write(payload)
        code, report = run(path)
        self.assertEqual(code, 1)
        self.assertTrue(any(f["code"] == "HISTORY_OVERWRITE" for f in report["findings"]))

    def test_multi_platform_matrix(self):
        payload = {
            "cases": [base_case(**{"执行方式": "人工执行", "前置条件": "真机，需人工执行"})],
            "platform_matrix": [
                {"用例编号": "TEST-001", "平台": "Web", "执行结果": "未执行"},
            ],
            "stats": {"用例总数": 1, "计划执行实例数": 1},
        }
        path = self.write(payload)
        code, report = run(path)
        self.assertEqual(code, 0, report)

        payload["stats"] = {"计划执行实例数": 9}
        path = self.write(payload)
        code, report = run(path)
        self.assertEqual(code, 1)
        self.assertTrue(any(f["code"] == "STATS" for f in report["findings"]))

    def test_samples_pass(self):
        for name in (
            "scenario-a-web-mall-incremental.json",
            "scenario-b-async-jobs-smoke.json",
            "scenario-c-dual-end-acceptance.json",
        ):
            code, report = run(SAMPLES / name)
            self.assertEqual(code, 0, f"{name}: {report}")

    def test_csv_normal(self):
        tmp = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8", newline="")
        case = base_case()
        tmp.write(",".join(MAIN_COLUMNS) + "\n")
        tmp.write(",".join('"' + str(case.get(c, "")).replace('"', '""') + '"' for c in MAIN_COLUMNS) + "\n")
        tmp.close()
        self.addCleanup(lambda: Path(tmp.name).unlink(missing_ok=True))
        code, report = run(Path(tmp.name))
        self.assertEqual(report.get("status"), "PARTIAL", report)
        self.assertEqual(report.get("errors"), 0, report)

    def test_xlsx_missing_dependency_or_ok(self):
        try:
            import openpyxl  # noqa: F401
        except ImportError:
            tmp = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
            tmp.close()
            self.addCleanup(lambda: Path(tmp.name).unlink(missing_ok=True))
            code, report = run(Path(tmp.name))
            self.assertEqual(code, 1)
            self.assertTrue(any(f["code"] == "XLSX_DEPENDENCY" for f in report["findings"]))
        else:
            self.skipTest("openpyxl installed; optional path covered separately")


if __name__ == "__main__":
    unittest.main()
