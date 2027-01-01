#!/usr/bin/env python3
from __future__ import annotations

import json
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK = ROOT / "references" / "coverage-framework.json"


class FrameworkTests(unittest.TestCase):
    def test_counts_and_unique_ids(self):
        data = json.loads(FRAMEWORK.read_text(encoding="utf-8"))
        cats = data["categories"]
        topic_ids, cp_ids, all_ids = [], [], []
        topics = cps = 0
        for cat in cats:
            all_ids.append(cat["id"])
            for topic in cat["topics"]:
                topics += 1
                topic_ids.append(topic["id"])
                all_ids.append(topic["id"])
                for cp in topic["checkpoints"]:
                    cps += 1
                    cp_ids.append(cp["id"])
                    all_ids.append(cp["id"])
        self.assertEqual(len(cats), 34)
        self.assertEqual(topics, 184)
        self.assertEqual(cps, 659)
        self.assertEqual(len(all_ids), 877)
        self.assertEqual(len(all_ids), len(set(all_ids)))
        self.assertEqual({role["id"] for role in data["roles"]}, {"R1", "R2", "R3", "R4", "R5"})
        self.assertFalse([k for k, v in Counter(cp_ids).items() if v > 1])


if __name__ == "__main__":
    unittest.main()
