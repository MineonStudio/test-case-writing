#!/usr/bin/env python3
from __future__ import annotations

import copy
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_PAIRS = (
    ("examples/web.json", "examples/web.points.json"),
    ("examples/api.json", "examples/api.points.json"),
    ("examples/mobile.json", "examples/mobile.points.json"),
    ("examples/incremental.json", "examples/incremental.points.json"),
)


def load_validate_module():
    spec = importlib.util.spec_from_file_location("validate_cases", ROOT / "scripts" / "validate_cases.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


VALIDATE = load_validate_module()


def run(path, points=None):
    cmd = [sys.executable, "scripts/validate_cases.py", str(path), "--json"]
    if points is not None:
        cmd.extend(["--points", str(points)])
    return subprocess.run(
        cmd,
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )


def write_text(text, suffix=".json"):
    tmp = tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False, encoding="utf-8")
    tmp.write(text)
    tmp.close()
    return Path(tmp.name)


def write(payload):
    if isinstance(payload, str):
        return write_text(payload)
    return write_text(json.dumps(payload, ensure_ascii=False))


def valid():
    return {
        "cases": [
            {
                "id": "TEST-001",
                "module": "登录",
                "title": "正确账号登录成功",
                "priority": "P1",
                "steps": [{"action": "提交正确账号密码", "expected": "进入登录后首页并显示该账号标识"}],
            }
        ]
    }


def assert_fail(test, path, code=None, points=None):
    before = path.read_bytes() if path.exists() and path.is_file() else None
    points_before = None
    if points is not None:
        points_path = Path(points)
        if points_path.exists() and points_path.is_file():
            points_before = points_path.read_bytes()
    proc = run(path, points=points)
    test.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
    test.assertNotIn("Traceback", proc.stderr)
    payload = json.loads(proc.stdout)
    test.assertFalse(payload["ok"])
    test.assertGreaterEqual(payload["errors"], 1)
    if code:
        codes = code if isinstance(code, (list, tuple, set)) else [code]
        test.assertTrue(any(item["code"] in codes for item in payload["findings"]), payload)
    if before is not None:
        test.assertEqual(path.read_bytes(), before)
    if points_before is not None:
        test.assertEqual(Path(points).read_bytes(), points_before)
    return payload


def load_json(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def check_points_closed_loop(cases, points):
    findings = []
    VALIDATE.validate_cases(cases, findings)
    point_ids = VALIDATE.validate_points(points, findings)
    if point_ids is not None:
        VALIDATE.validate_point_coverage(cases, point_ids, findings)
    errors = [item for item in findings if item["level"] == "ERROR"]
    warnings = [item for item in findings if item["level"] == "WARNING"]
    if errors or warnings:
        raise AssertionError(f"closed loop failed: errors={errors} warnings={warnings}")
    return findings


def finding_codes(findings, level="ERROR"):
    return {item["code"] for item in findings if item["level"] == level}


class ValidateCasesTests(unittest.TestCase):
    def test_examples_pass(self):
        for path in sorted((ROOT / "examples").glob("*.json")):
            if path.name.endswith(".points.json"):
                continue
            proc = run(path)
            self.assertEqual(proc.returncode, 0, path.name + proc.stdout)
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["ok"])

    def test_valid_minimal_passes_and_is_readonly(self):
        path = write(valid())
        before = path.read_bytes()
        proc = run(path)
        payload = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(path.read_bytes(), before)

    def test_top_level_and_type_bypass(self):
        samples = {
            "null": "null",
            "array": "[]",
            "empty_string": '""',
            "number": "123",
            "true": "true",
            "false": "false",
            "empty_object": "{}",
            "cases_null": '{"cases": null}',
            "cases_empty": '{"cases": []}',
        }
        for name, text in samples.items():
            assert_fail(self, write_text(text))
        typed = valid()
        typed["cases"][0]["id"] = ["TEST-001"]
        assert_fail(self, write(typed), "MISSING_FIELD")
        typed = valid()
        typed["cases"][0]["title"] = {"x": 1}
        assert_fail(self, write(typed), "MISSING_FIELD")
        typed = valid()
        typed["cases"][0]["module"] = False
        assert_fail(self, write(typed), "MISSING_FIELD")
        typed = valid()
        typed["cases"][0]["priority"] = 1
        assert_fail(self, write(typed), "ENUM")
        typed = valid()
        typed["cases"][0]["steps"][0]["action"] = "   "
        assert_fail(self, write(typed), "STEP_EMPTY")
        typed = valid()
        typed["cases"][0]["platforms"] = [None]
        assert_fail(self, write(typed), "TYPE")

    def test_requirement_and_unhashable_refs(self):
        payload = valid()
        payload["requirements"] = []
        payload["cases"][0]["requirement_ids"] = ["REQ-001"]
        assert_fail(self, write(payload), "BAD_REF")
        payload = valid()
        payload["requirements"] = None
        assert_fail(self, write(payload), "TYPE")
        payload = valid()
        payload["requirements"] = "REQ-001"
        assert_fail(self, write(payload), "TYPE")
        payload = valid()
        payload["requirements"] = [{"id": ""}]
        assert_fail(self, write(payload), "REQUIREMENT")
        payload = valid()
        payload["cases"][0]["depends_on"] = [{"id": "TEST-001"}]
        assert_fail(self, write(payload), "TYPE")
        payload = valid()
        payload["cases"][0]["requirement_ids"] = [["REQ-001"]]
        payload["requirements"] = [{"id": "REQ-001", "description": "登录"}]
        assert_fail(self, write(payload), "TYPE")

    def test_existing_negative_rules(self):
        cases = {
            "invalid_json": "{",
            "dup_id": {"cases": [valid()["cases"][0], dict(valid()["cases"][0])]},
            "missing_steps": {"cases": [{**valid()["cases"][0], "steps": []}]},
            "empty_expected": {"cases": [{**valid()["cases"][0], "steps": [{"action": "提交", "expected": "  "}]}]},
            "bad_priority": {"cases": [{**valid()["cases"][0], "priority": "PX"}]},
            "completeness": {**valid(), "completeness": "PARTIAL"},
            "missing_dep": {"cases": [{**valid()["cases"][0], "depends_on": ["TEST-404"]}]},
            "self_dep": {"cases": [{**valid()["cases"][0], "depends_on": ["TEST-001"]}]},
            "cycle": {"cases": [
                {**valid()["cases"][0], "depends_on": ["TEST-002"]},
                {**valid()["cases"][0], "id": "TEST-002", "title": "第二条", "depends_on": ["TEST-001"]},
            ]},
            "missing_req": {"requirements": [{"id": "REQ-001", "description": "登录"}], "cases": [{**valid()["cases"][0], "requirement_ids": ["REQ-404"]}]},
        }
        for name, payload in cases.items():
            assert_fail(self, write(payload) if not isinstance(payload, str) else write_text(payload))
        nested = write_text('{"cases":[{"id":"TEST-001","module":"登录","title":"t","priority":"P1","steps":[{"action":"a","action":"b","expected":"首页显示账号标识"}]}]}')
        assert_fail(self, nested, "INVALID_JSON")
        for raw in (
            '{"cases":[{"id":"TEST-001","module":"登录","title":"t","priority":"P1","n":NaN,"steps":[{"action":"a","expected":"首页显示账号标识"}]}]}',
            '{"cases":[{"id":"TEST-001","module":"登录","title":"t","priority":"P1","n":Infinity,"steps":[{"action":"a","expected":"首页显示账号标识"}]}]}',
            '{"cases":[{"id":"TEST-001","module":"登录","title":"t","priority":"P1","n":-Infinity,"steps":[{"action":"a","expected":"首页显示账号标识"}]}]}',
            '{"n":1e999,"cases":[{"id":"TEST-001","module":"登录","title":"t","priority":"P1","steps":[{"action":"a","expected":"首页显示账号标识"}]}]}',
        ):
            assert_fail(self, write_text(raw), "INVALID_JSON")

    def test_io_errors_and_long_chain(self):
        missing = Path(tempfile.mkdtemp()) / "no-such.json"
        proc = run(missing)
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertFalse(json.loads(proc.stdout)["ok"])
        directory = Path(tempfile.mkdtemp())
        proc = run(directory)
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("Traceback", proc.stderr)
        bad = Path(tempfile.mkdtemp()) / "bad.json"
        bad.write_bytes(b"\xff\xfe not utf8")
        proc = run(bad)
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("Traceback", proc.stderr)
        locked = write(valid())
        os.chmod(locked, 0)
        try:
            proc = run(locked)
            self.assertNotEqual(proc.returncode, 0)
            self.assertNotIn("Traceback", proc.stderr)
        finally:
            os.chmod(locked, 0o644)
        chain = {"cases": []}
        for i in range(1, 41):
            case = dict(valid()["cases"][0])
            case["id"] = f"TEST-{i:03d}"
            case["title"] = f"链路 {i}"
            if i > 1:
                case["depends_on"] = [f"TEST-{i-1:03d}"]
            chain["cases"].append(case)
        proc = run(write(chain))
        self.assertEqual(proc.returncode, 0, proc.stdout)
        chain["cases"][0]["depends_on"] = ["TEST-040"]
        assert_fail(self, write(chain), "DEPENDS")

    def test_reverse_object_id_is_rejected(self):
        payload = valid()
        payload["cases"][0]["id"] = {"value": "TEST-001"}
        assert_fail(self, write(payload), "MISSING_FIELD")


class ValidatePointsClosedLoopTests(unittest.TestCase):
    def test_example_pairs_pass_with_zero_findings(self):
        for cases_path, points_path in EXAMPLE_PAIRS:
            cases = load_json(cases_path)
            points = load_json(points_path)
            check_points_closed_loop(copy.deepcopy(cases), copy.deepcopy(points))
            proc = run(ROOT / cases_path, points=ROOT / points_path)
            self.assertEqual(proc.returncode, 0, cases_path + proc.stdout + proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["ok"], payload)
            self.assertEqual(payload["errors"], 0, payload)
            self.assertEqual(payload["warnings"], 0, payload)

    def test_uncovered_point_is_rejected(self):
        original_cases = load_json("examples/web.json")
        original_points = load_json("examples/web.points.json")
        check_points_closed_loop(copy.deepcopy(original_cases), copy.deepcopy(original_points))
        mutated_cases = copy.deepcopy(original_cases)
        mutated_cases["cases"] = [case for case in mutated_cases["cases"] if case.get("test_point_id") != "TP-007"]
        findings = []
        VALIDATE.validate_cases(copy.deepcopy(mutated_cases), findings)
        point_ids = VALIDATE.validate_points(copy.deepcopy(original_points), findings)
        VALIDATE.validate_point_coverage(mutated_cases, point_ids, findings)
        self.assertIn("POINT_UNCOVERED", finding_codes(findings))
        payload = assert_fail(self, write(mutated_cases), "POINT_UNCOVERED", points=write(original_points))
        self.assertTrue(any("TP-007" in item["message"] for item in payload["findings"] if item["code"] == "POINT_UNCOVERED"), payload)

    def test_missing_point_ref_is_rejected(self):
        original_cases = load_json("examples/api.json")
        original_points = load_json("examples/api.points.json")
        check_points_closed_loop(copy.deepcopy(original_cases), copy.deepcopy(original_points))
        mutated_cases = copy.deepcopy(original_cases)
        mutated_cases["cases"][0]["test_point_id"] = "TP-404"
        findings = []
        point_ids = VALIDATE.validate_points(copy.deepcopy(original_points), findings)
        VALIDATE.validate_point_coverage(mutated_cases, point_ids, findings)
        self.assertIn("POINT_REF_MISSING", finding_codes(findings))
        payload = assert_fail(self, write(mutated_cases), "POINT_REF_MISSING", points=write(original_points))
        self.assertTrue(any("TP-404" in item["message"] for item in payload["findings"] if item["code"] == "POINT_REF_MISSING"), payload)

    def test_packed_point_ids_are_rejected(self):
        original_cases = load_json("examples/mobile.json")
        original_points = load_json("examples/mobile.points.json")
        check_points_closed_loop(copy.deepcopy(original_cases), copy.deepcopy(original_points))
        mutated_cases = copy.deepcopy(original_cases)
        mutated_cases["cases"][0]["test_point_id"] = ["TP-001", "TP-002"]
        findings = []
        point_ids = VALIDATE.validate_points(copy.deepcopy(original_points), findings)
        VALIDATE.validate_point_coverage(mutated_cases, point_ids, findings)
        self.assertTrue({"POINT_PACKED", "POINT_REF_INVALID"} & finding_codes(findings), findings)
        payload = assert_fail(
            self,
            write(mutated_cases),
            ["POINT_PACKED", "POINT_REF_INVALID"],
            points=write(original_points),
        )
        self.assertTrue(
            any(item["code"] in {"POINT_PACKED", "POINT_REF_INVALID"} for item in payload["findings"]),
            payload,
        )

    def test_duplicate_point_mapping_is_rejected(self):
        original_cases = load_json("examples/incremental.json")
        original_points = load_json("examples/incremental.points.json")
        check_points_closed_loop(copy.deepcopy(original_cases), copy.deepcopy(original_points))
        mutated_cases = copy.deepcopy(original_cases)
        mutated_cases["cases"][1]["test_point_id"] = mutated_cases["cases"][0]["test_point_id"]
        findings = []
        point_ids = VALIDATE.validate_points(copy.deepcopy(original_points), findings)
        VALIDATE.validate_point_coverage(mutated_cases, point_ids, findings)
        codes = finding_codes(findings)
        self.assertIn("POINT_DUPLICATE", codes)
        self.assertIn("POINT_UNCOVERED", codes)
        payload = assert_fail(self, write(mutated_cases), "POINT_DUPLICATE", points=write(original_points))
        self.assertTrue(any(item["code"] == "POINT_DUPLICATE" for item in payload["findings"]), payload)

    def test_invalid_points_structure_is_rejected(self):
        original_cases = load_json("examples/web.json")
        original_points = load_json("examples/web.points.json")
        check_points_closed_loop(copy.deepcopy(original_cases), copy.deepcopy(original_points))
        samples = {
            "null": "null",
            "array": "[]",
            "empty_object": "{}",
            "points_null": '{"points": null}',
            "points_empty": '{"points": []}',
        }
        for name, text in samples.items():
            findings = []
            try:
                data = VALIDATE.load_json_text(text)
            except (ValueError, json.JSONDecodeError):
                data = None
                findings.append({"level": "ERROR", "code": "INVALID_JSON", "message": name})
            else:
                VALIDATE.validate_points(data, findings)
            self.assertTrue(finding_codes(findings), name)
            assert_fail(self, write(original_cases), points=write_text(text))
        mutated_points = copy.deepcopy(original_points)
        mutated_points["points"][0]["target"] = None
        findings = []
        VALIDATE.validate_points(mutated_points, findings)
        self.assertIn("MISSING_FIELD", finding_codes(findings))
        assert_fail(self, write(original_cases), "MISSING_FIELD", points=write(mutated_points))
        mutated_points = copy.deepcopy(original_points)
        mutated_points["points"][0]["id"] = None
        findings = []
        VALIDATE.validate_points(mutated_points, findings)
        self.assertIn("MISSING_FIELD", finding_codes(findings))
        assert_fail(self, write(original_cases), "MISSING_FIELD", points=write(mutated_points))

    def test_without_points_keeps_backward_compatibility(self):
        original_cases = load_json("examples/web.json")
        proc = run(ROOT / "examples/web.json")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        payload = json.loads(proc.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["errors"], 0)
        stripped = copy.deepcopy(original_cases)
        for case in stripped["cases"]:
            case.pop("test_point_id", None)
        proc = run(write(stripped))
        self.assertEqual(proc.returncode, 0, proc.stdout)
        payload = json.loads(proc.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["errors"], 0)
        findings = []
        VALIDATE.validate_cases(copy.deepcopy(stripped), findings)
        self.assertFalse([item for item in findings if item["level"] == "ERROR"], findings)


def validate_points_only(points):
    findings = []
    point_ids = VALIDATE.validate_points(copy.deepcopy(points), findings)
    errors = [item for item in findings if item["level"] == "ERROR"]
    warnings = [item for item in findings if item["level"] == "WARNING"]
    return point_ids, findings, errors, warnings


class ValidateSweepAuditTests(unittest.TestCase):
    def test_example_sweep_audit_passes(self):
        for cases_path, points_path in EXAMPLE_PAIRS:
            points = load_json(points_path)
            self.assertIn("sweep_audit", points, points_path)
            self.assertEqual(set(points["sweep_audit"]), set(VALIDATE.SWEEP_DIMENSIONS), points_path)
            point_ids, findings, errors, warnings = validate_points_only(points)
            self.assertIsNotNone(point_ids, points_path)
            self.assertFalse(errors, findings)
            self.assertFalse(warnings, findings)
            check_points_closed_loop(load_json(cases_path), copy.deepcopy(points))
            proc = run(ROOT / cases_path, points=ROOT / points_path)
            self.assertEqual(proc.returncode, 0, cases_path + proc.stdout + proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["ok"], payload)
            self.assertEqual(payload["errors"], 0, payload)
            self.assertEqual(payload["warnings"], 0, payload)

    def test_missing_sweep_dimension_is_rejected(self):
        original_cases = load_json("examples/web.json")
        original_points = load_json("examples/web.points.json")
        check_points_closed_loop(copy.deepcopy(original_cases), copy.deepcopy(original_points))
        mutated_points = copy.deepcopy(original_points)
        del mutated_points["sweep_audit"]["security_abuse"]
        point_ids, findings, errors, warnings = validate_points_only(mutated_points)
        self.assertIsNotNone(point_ids)
        self.assertIn("SWEEP_AUDIT_INCOMPLETE", finding_codes(findings))
        self.assertTrue(errors)
        payload = assert_fail(self, write(original_cases), "SWEEP_AUDIT_INCOMPLETE", points=write(mutated_points))
        self.assertTrue(any(item["code"] == "SWEEP_AUDIT_INCOMPLETE" for item in payload["findings"]), payload)

    def test_applicable_empty_point_ids_is_rejected(self):
        original_cases = load_json("examples/api.json")
        original_points = load_json("examples/api.points.json")
        check_points_closed_loop(copy.deepcopy(original_cases), copy.deepcopy(original_points))
        mutated_points = copy.deepcopy(original_points)
        mutated_points["sweep_audit"]["race_and_recovery"]["point_ids"] = []
        point_ids, findings, errors, warnings = validate_points_only(mutated_points)
        self.assertIsNotNone(point_ids)
        self.assertIn("SWEEP_AUDIT_INVALID", finding_codes(findings))
        self.assertTrue(errors)
        payload = assert_fail(self, write(original_cases), "SWEEP_AUDIT_INVALID", points=write(mutated_points))
        self.assertTrue(any(item["code"] == "SWEEP_AUDIT_INVALID" for item in payload["findings"]), payload)

    def test_applicable_missing_point_is_rejected(self):
        original_cases = load_json("examples/mobile.json")
        original_points = load_json("examples/mobile.points.json")
        check_points_closed_loop(copy.deepcopy(original_cases), copy.deepcopy(original_points))
        mutated_points = copy.deepcopy(original_points)
        mutated_points["sweep_audit"]["identity_sync"]["point_ids"] = ["TP-404"]
        point_ids, findings, errors, warnings = validate_points_only(mutated_points)
        self.assertIsNotNone(point_ids)
        self.assertIn("SWEEP_POINT_MISSING", finding_codes(findings))
        self.assertTrue(errors)
        payload = assert_fail(self, write(original_cases), "SWEEP_POINT_MISSING", points=write(mutated_points))
        self.assertTrue(any("TP-404" in item["message"] for item in payload["findings"] if item["code"] == "SWEEP_POINT_MISSING"), payload)

    def test_na_missing_or_empty_reason_is_rejected(self):
        original_cases = load_json("examples/incremental.json")
        original_points = load_json("examples/incremental.points.json")
        check_points_closed_loop(copy.deepcopy(original_cases), copy.deepcopy(original_points))
        for reason in (None, "", "   "):
            mutated_points = copy.deepcopy(original_points)
            if reason is None:
                mutated_points["sweep_audit"]["security_abuse"].pop("reason", None)
            else:
                mutated_points["sweep_audit"]["security_abuse"]["reason"] = reason
            point_ids, findings, errors, warnings = validate_points_only(mutated_points)
            self.assertIsNotNone(point_ids)
            self.assertIn("SWEEP_AUDIT_INVALID", finding_codes(findings), reason)
            self.assertTrue(errors)
            payload = assert_fail(self, write(original_cases), "SWEEP_AUDIT_INVALID", points=write(mutated_points))
            self.assertTrue(any(item["code"] == "SWEEP_AUDIT_INVALID" for item in payload["findings"]), payload)
        mutated_points = copy.deepcopy(original_points)
        mutated_points["sweep_audit"]["observability_stats"]["reason"] = None
        point_ids, findings, errors, warnings = validate_points_only(mutated_points)
        self.assertIn("SWEEP_AUDIT_INVALID", finding_codes(findings))
        assert_fail(self, write(original_cases), "SWEEP_AUDIT_INVALID", points=write(mutated_points))

    def test_points_without_sweep_audit_remain_compatible(self):
        original_cases = load_json("examples/web.json")
        original_points = load_json("examples/web.points.json")
        check_points_closed_loop(copy.deepcopy(original_cases), copy.deepcopy(original_points))
        legacy_points = copy.deepcopy(original_points)
        legacy_points.pop("sweep_audit", None)
        self.assertNotIn("sweep_audit", legacy_points)
        point_ids, findings, errors, warnings = validate_points_only(legacy_points)
        self.assertIsNotNone(point_ids)
        self.assertFalse(errors, findings)
        self.assertFalse(warnings, findings)
        check_points_closed_loop(copy.deepcopy(original_cases), copy.deepcopy(legacy_points))
        proc = run(write(original_cases), points=write(legacy_points))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertTrue(payload["ok"], payload)
        self.assertEqual(payload["errors"], 0, payload)
        self.assertEqual(payload["warnings"], 0, payload)


class ValidatePointAtomicityTests(unittest.TestCase):
    def _inject_target(self, points_path, target):
        original_points = load_json(points_path)
        mutated_points = copy.deepcopy(original_points)
        mutated_points["points"][0]["target"] = target
        return original_points, mutated_points

    def _assert_multi_target_rejected(self, cases_path, points_path, target):
        original_cases = load_json(cases_path)
        original_points, mutated_points = self._inject_target(points_path, target)
        check_points_closed_loop(copy.deepcopy(original_cases), copy.deepcopy(original_points))
        self.assertTrue(VALIDATE.point_multi_target_reasons(target), target)
        point_ids, findings, errors, warnings = validate_points_only(mutated_points)
        self.assertIsNotNone(point_ids)
        self.assertIn("POINT_MULTI_TARGET", finding_codes(findings), findings)
        self.assertTrue(errors)
        payload = assert_fail(self, write(original_cases), "POINT_MULTI_TARGET", points=write(mutated_points))
        hits = [item for item in payload["findings"] if item["code"] == "POINT_MULTI_TARGET"]
        self.assertTrue(hits, payload)
        self.assertTrue(any(mutated_points["points"][0]["id"] in item["message"] for item in hits), payload)
        return payload

    def _assert_atomic_target_passes(self, cases_path, points_path, target):
        original_cases = load_json(cases_path)
        original_points, mutated_points = self._inject_target(points_path, target)
        check_points_closed_loop(copy.deepcopy(original_cases), copy.deepcopy(original_points))
        self.assertFalse(VALIDATE.point_multi_target_reasons(target), target)
        point_ids, findings, errors, warnings = validate_points_only(mutated_points)
        self.assertIsNotNone(point_ids)
        self.assertNotIn("POINT_MULTI_TARGET", finding_codes(findings), findings)
        self.assertFalse(errors, findings)
        self.assertFalse(warnings, findings)
        check_points_closed_loop(copy.deepcopy(original_cases), copy.deepcopy(mutated_points))
        proc = run(write(original_cases), points=write(mutated_points))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertTrue(payload["ok"], payload)
        self.assertEqual(payload["errors"], 0, payload)
        self.assertEqual(payload["warnings"], 0, payload)
        self.assertFalse(any(item["code"] == "POINT_MULTI_TARGET" for item in payload["findings"]), payload)

    def test_semicolon_packed_target_is_rejected(self):
        self._assert_multi_target_rejected(
            "examples/web.json",
            "examples/web.points.json",
            "A 生效；B 拦截",
        )

    def test_dual_branch_packed_targets_are_rejected(self):
        for target in (
            "优先保留原选项，否则回退默认项",
            "优先保留同周期，若缺失则回退默认周期",
        ):
            self._assert_multi_target_rejected(
                "examples/api.json",
                "examples/api.points.json",
                target,
            )

    def test_multi_error_code_packed_target_is_rejected(self):
        self._assert_multi_target_rejected(
            "examples/mobile.json",
            "examples/mobile.points.json",
            "提交不可用方式返回 44012、暂不能充值返回 44011",
        )

    def test_atomic_display_fields_and_amount_boundaries_pass(self):
        positives = (
            ("examples/web.json", "examples/web.points.json", "展示默认档、默认周期、实付总价与折合日均价"),
            ("examples/incremental.json", "examples/incremental.points.json", "数量上限为 9999 时允许提交"),
            ("examples/web.json", "examples/web.points.json", "数量上限为 10000 时允许提交"),
            ("examples/incremental.json", "examples/incremental.points.json", "会员优惠后应付 120.00 元时免运费"),
            ("examples/api.json", "examples/api.points.json", "若用户已过期，重购从到账起算"),
            ("examples/mobile.json", "examples/mobile.points.json", "已过期会员重新购买时从到账时刻起算"),
        )
        for cases_path, points_path, target in positives:
            self._assert_atomic_target_passes(cases_path, points_path, target)


if __name__ == "__main__":
    unittest.main()
