#!/usr/bin/env python3
from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK_PATH = ROOT / "references" / "coverage-framework.json"
EXPECTED_ROLE_COUNTS = {"R1": 18, "R2": 71, "R3": 505, "R4": 71, "R5": 24}


def load_query_module():
    spec = importlib.util.spec_from_file_location("query_framework", ROOT / "scripts" / "query_framework.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


QUERY = load_query_module()


def run(args):
    return subprocess.run([sys.executable, "scripts/query_framework.py", *args], cwd=str(ROOT), capture_output=True, text=True)


def check_role_counts(data):
    for role, count in EXPECTED_ROLE_COUNTS.items():
        hits = QUERY.collect_hits(data, role=role)
        if len(hits) != count:
            raise AssertionError(f"role {role} expected {count} checkpoints, got {len(hits)}")
    r4_ids = {item["id"] for item in QUERY.collect_hits(data, role="R4")}
    if "CAT-SEC-T01-C01" not in r4_ids:
        raise AssertionError("CAT-SEC-T01-C01 missing from R4 hits")
    all_hits = QUERY.collect_hits(data)
    if len(all_hits) != 659:
        raise AssertionError(f"unfiltered checkpoint count expected 659, got {len(all_hits)}")


def drop_r4_mapping(data, checkpoint_id="CAT-SEC-T01-C01"):
    for cat in data.get("categories") or []:
        for topic in cat.get("topics") or []:
            for cp in topic.get("checkpoints") or []:
                if cp.get("id") == checkpoint_id:
                    mapping = list(cp.get("role_mapping") or [])
                    if "R4" not in mapping:
                        raise AssertionError(f"{checkpoint_id} has no R4 mapping to remove")
                    cp["role_mapping"] = [role for role in mapping if role != "R4"]
                    return
    raise AssertionError(f"{checkpoint_id} not found")


class QueryFrameworkTests(unittest.TestCase):
    def test_role_counts_and_inheritance(self):
        for role, count in EXPECTED_ROLE_COUNTS.items():
            payload = json.loads(run(["--role", role, "--json"]).stdout)
            self.assertEqual(payload["count"], count, role)
        all_hits = json.loads(run(["--json"]).stdout)
        self.assertEqual(all_hits["count"], 659)
        r3 = json.loads(run(["--role", "R3", "--checkpoint-id", "CAT-SEC-T01-C01", "--json"]).stdout)
        r4 = json.loads(run(["--role", "R4", "--checkpoint-id", "CAT-SEC-T01-C01", "--json"]).stdout)
        self.assertEqual(r3["count"], 1)
        self.assertEqual(r4["count"], 1)
        self.assertEqual(r3["checkpoints"][0]["attrs"]["role_mapping"], r4["checkpoints"][0]["attrs"]["role_mapping"])
        gov = json.loads(run(["--checkpoint-id", "CAT-GOV-T01-C01", "--json"]).stdout)
        self.assertEqual(gov["checkpoints"][0]["attrs"]["verification_focus"], "delivery_gate_only")
        missing = json.loads(run(["--checkpoint-id", "CAT-NOT-EXIST", "--json"]).stdout)
        self.assertEqual(missing["count"], 0)
        topic_id = all_hits["checkpoints"][0]["topic_id"]
        checkpoint = all_hits["checkpoints"][0]["id"]
        one = json.loads(run(["--topic-id", topic_id, "--checkpoint-id", checkpoint, "--json"]).stdout)
        self.assertEqual(one["count"], 1)
        self.assertTrue(one["checkpoints"][0]["attrs"])

    def test_role_counts_on_original_and_missing_r4_copy(self):
        original = json.loads(FRAMEWORK_PATH.read_text(encoding="utf-8"))
        check_role_counts(copy.deepcopy(original))
        mutated = copy.deepcopy(original)
        drop_r4_mapping(mutated)
        with self.assertRaises(AssertionError) as ctx:
            check_role_counts(mutated)
        message = str(ctx.exception)
        self.assertTrue("R4" in message or "CAT-SEC-T01-C01" in message, message)
        check_role_counts(copy.deepcopy(original))


if __name__ == "__main__":
    unittest.main()
