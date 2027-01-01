#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(path):
    return subprocess.run(
        [sys.executable, "scripts/validate_cases.py", str(path), "--json"],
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


def assert_fail(test, path, code=None):
    before = path.read_bytes() if path.exists() and path.is_file() else None
    proc = run(path)
    test.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
    test.assertNotIn("Traceback", proc.stderr)
    payload = json.loads(proc.stdout)
    test.assertFalse(payload["ok"])
    test.assertGreaterEqual(payload["errors"], 1)
    if code:
        test.assertTrue(any(item["code"] == code for item in payload["findings"]), payload)
    if before is not None:
        test.assertEqual(path.read_bytes(), before)
    return payload


class ValidateCasesTests(unittest.TestCase):
    def test_examples_pass(self):
        for path in sorted((ROOT / "examples").glob("*.json")):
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


if __name__ == "__main__":
    unittest.main()
