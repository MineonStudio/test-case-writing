#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(path, *extra):
    return subprocess.run([sys.executable, "scripts/validate_cases.py", str(path), "--json", *extra], cwd=str(ROOT), capture_output=True, text=True)


def write(payload):
    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    if isinstance(payload, str):
        tmp.write(payload)
    else:
        json.dump(payload, tmp, ensure_ascii=False)
    tmp.close()
    return Path(tmp.name)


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


class ValidateCasesTests(unittest.TestCase):
    def test_examples_pass(self):
        for path in sorted((ROOT / "examples").glob("*.json")):
            proc = run(path)
            self.assertEqual(proc.returncode, 0, path.name + proc.stdout)

    def test_valid_minimal_passes_and_is_readonly(self):
        path = write(valid())
        before = path.read_bytes()
        proc = run(path)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(path.read_bytes(), before)

    def test_negative_rules(self):
        cases = {
            "invalid_json": "{",
            "empty_cases": {"cases": []},
            "dup_id": {"cases": [valid()["cases"][0], dict(valid()["cases"][0])]},
            "missing_steps": {"cases": [{**valid()["cases"][0], "steps": []}]},
            "empty_expected": {"cases": [{**valid()["cases"][0], "steps": [{"action": "提交", "expected": "  "}]}]},
            "bad_priority": {"cases": [{**valid()["cases"][0], "priority": "PX"}]},
            "completeness": {**valid(), "completeness": "PARTIAL"},
            "missing_dep": {"cases": [{**valid()["cases"][0], "depends_on": ["TEST-404"]}]},
            "cycle": {"cases": [
                {**valid()["cases"][0], "depends_on": ["TEST-002"]},
                {**valid()["cases"][0], "id": "TEST-002", "title": "第二条", "depends_on": ["TEST-001"]},
            ]},
            "missing_req": {"requirements": [{"id": "REQ-001", "description": "登录"}], "cases": [{**valid()["cases"][0], "requirement_ids": ["REQ-404"]}]},
        }
        for name, payload in cases.items():
            proc = run(write(payload))
            self.assertEqual(proc.returncode, 1, name + proc.stdout)
            self.assertNotIn("Traceback", proc.stderr)
        dup = write('{"cases":[{"id":"TEST-001","id":"TEST-002","module":"登录","title":"t","priority":"P1","steps":[{"action":"a","expected":"首页显示账号标识"}]}]}')
        self.assertEqual(run(dup).returncode, 1)
        nan = write('{"cases":[{"id":"TEST-001","module":"登录","title":"t","priority":"P1","n":NaN,"steps":[{"action":"a","expected":"首页显示账号标识"}]}]}')
        self.assertEqual(run(nan).returncode, 1)
        inf = write('{"n":1e999,"cases":[{"id":"TEST-001","module":"登录","title":"t","priority":"P1","steps":[{"action":"a","expected":"首页显示账号标识"}]}]}')
        self.assertEqual(run(inf).returncode, 1)


if __name__ == "__main__":
    unittest.main()
