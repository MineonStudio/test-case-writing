#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(args):
    return subprocess.run([sys.executable, "scripts/query_framework.py", *args], cwd=str(ROOT), capture_output=True, text=True)


class QueryFrameworkTests(unittest.TestCase):
    def test_role_counts_and_inheritance(self):
        expected = {"R1": 18, "R2": 71, "R3": 505, "R4": 71, "R5": 24}
        for role, count in expected.items():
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

    def test_reverse_missing_r4_mapping_would_fail_count(self):
        payload = json.loads(run(["--role", "R4", "--json"]).stdout)
        ids = {item["id"] for item in payload["checkpoints"]}
        self.assertIn("CAT-SEC-T01-C01", ids)
        self.assertNotEqual(payload["count"], 41)


if __name__ == "__main__":
    unittest.main()
