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
    def test_role_and_checkpoint_and_inheritance(self):
        role = json.loads(run(["--role", "R1", "--json"]).stdout)
        self.assertGreater(role["count"], 0)
        self.assertLess(role["count"], 659)
        all_hits = json.loads(run(["--json"]).stdout)
        topic_id = all_hits["checkpoints"][0]["topic_id"]
        checkpoint = all_hits["checkpoints"][0]["id"]
        one = json.loads(run(["--topic-id", topic_id, "--checkpoint-id", checkpoint, "--json"]).stdout)
        self.assertEqual(one["count"], 1)
        self.assertEqual(one["checkpoints"][0]["id"], checkpoint)
        self.assertTrue(one["checkpoints"][0]["attrs"])
        backend = json.loads(run(["--platform", "backend", "--json"]).stdout)
        names = {c["category"] for c in backend["checkpoints"]}
        self.assertNotIn("客户端安装卸载", names)


if __name__ == "__main__":
    unittest.main()
