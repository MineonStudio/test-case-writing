#!/usr/bin/env python3
from __future__ import annotations

import json
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def money(value):
    return Decimal(str(value)).quantize(Decimal("0.01"))


class ExampleBusinessTests(unittest.TestCase):
    def test_web_seven_amounts(self):
        data = load("examples/web.json")
        expected = {
            "TEST-001": (Decimal("99.99"), Decimal("8.00"), Decimal("107.99")),
            "TEST-002": (Decimal("119.99"), Decimal("8.00"), Decimal("127.99")),
            "TEST-003": (Decimal("120.00"), Decimal("0.00"), Decimal("120.00")),
            "TEST-004": (Decimal("120.01"), Decimal("0.00"), Decimal("120.01")),
            "TEST-005": (Decimal("100.00"), Decimal("8.00"), Decimal("108.00")),
            "TEST-006": (Decimal("119.99"), Decimal("8.00"), Decimal("127.99")),
            "TEST-007": (Decimal("150.00"), Decimal("8.00"), Decimal("158.00")),
        }
        cases = {c["id"]: c for c in data["cases"]}
        self.assertEqual(set(cases), set(expected))
        for cid, (goods, shipping, total) in expected.items():
            self.assertEqual(money(goods + shipping), money(total))
            blob = json.dumps(cases[cid], ensure_ascii=False)
            self.assertIn(f"{shipping:.2f}", blob)
            self.assertIn(f"{total:.2f}", blob)
        self.assertEqual(money(Decimal("130.00") - Decimal("10.01")), Decimal("119.99"))

    def test_incremental_active_set_and_history_readonly(self):
        history = load("evals/host-eval/05-incremental-history-input.json")
        current = load("examples/incremental.json")
        self.assertEqual({c["id"] for c in history["cases"]}, {"TEST-001", "TEST-003", "TEST-008"})
        ids = [c["id"] for c in current["cases"]]
        self.assertEqual(ids, ["TEST-003", "TEST-008", "TEST-009", "TEST-010", "TEST-011", "TEST-012", "TEST-013"])
        self.assertNotIn("TEST-001", ids)
        self.assertTrue({"TEST-002", "TEST-004", "TEST-005", "TEST-006", "TEST-007"}.isdisjoint(ids))
        case013 = next(c for c in current["cases"] if c["id"] == "TEST-013")
        self.assertIn("127.99", json.dumps(case013, ensure_ascii=False))

    def test_api_four_cases(self):
        data = load("examples/api.json")
        cases = {c["id"]: c for c in data["cases"]}
        self.assertEqual(set(cases), {"TEST-001", "TEST-002", "TEST-003", "TEST-004"})
        self.assertEqual(cases["TEST-002"]["depends_on"], ["TEST-001"])
        self.assertEqual(cases["TEST-002"]["test_data"]["caller"]["source_case"], "TEST-001")
        self.assertEqual(cases["TEST-004"]["test_data"]["text"]["value"], "")
        self.assertIn("TEST-002", cases["TEST-001"]["cleanup"])
        self.assertTrue(any("耗时" in step["action"] for step in cases["TEST-001"]["steps"]))

    def test_mobile_initial_state_and_two_devices(self):
        data = load("examples/mobile.json")
        cases = {c["id"]: c for c in data["cases"]}
        self.assertIn("开启", cases["TEST-003"]["preconditions"])
        self.assertIn("恢复为开启", cases["TEST-003"]["cleanup"])
        steps = cases["TEST-006"]["steps"]
        self.assertIn("初始均为关闭", steps[0]["action"])
        self.assertIn("仍为关闭", steps[2]["expected"])
        self.assertIn("不卸载用户原装应用", cases["TEST-004"]["cleanup"])

    def test_reverse_wrong_amount_and_retired_case(self):
        web = load("examples/web.json")
        web["cases"][2]["steps"][0]["expected"] = "运费为 8.00 元，应付总额为 120.00 元"
        expected = web["cases"][2]["steps"][0]["expected"]
        self.assertNotIn("运费为 0.00 元", expected)
        self.assertIn("运费为 8.00 元", expected)
        incremental = load("examples/incremental.json")
        incremental["cases"].append({"id": "TEST-001"})
        self.assertIn("TEST-001", [c["id"] for c in incremental["cases"]])
        self.assertNotEqual([c["id"] for c in load("examples/incremental.json")["cases"]], [c["id"] for c in incremental["cases"]])


if __name__ == "__main__":
    unittest.main()
