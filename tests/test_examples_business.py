#!/usr/bin/env python3
from __future__ import annotations

import copy
import hashlib
import json
import re
import subprocess
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HISTORY_PATH = ROOT / "evals" / "host-eval" / "05-incremental-history-input.json"
FREE_SHIPPING_THRESHOLD = Decimal("120.00")
PAID_SHIPPING = Decimal("8.00")
FREE_SHIPPING = Decimal("0.00")

GOODS_RE = re.compile(r"优惠后商品金额(?:显示|为)?\s*(\d+\.\d{2})")
SHIPPING_RE = re.compile(r"运费为\s*(\d+\.\d{2})")
TOTAL_RE = re.compile(r"(?:含运费)?应付总额为\s*(\d+\.\d{2})")


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def money(value):
    return Decimal(str(value)).quantize(Decimal("0.01"))


def case_map(data, label):
    cases = data.get("cases")
    if not isinstance(cases, list) or not cases:
        raise AssertionError(f"{label} cases must be a non-empty array")
    mapped = {}
    for case in cases:
        cid = case.get("id")
        if not isinstance(cid, str) or not cid.strip():
            raise AssertionError(f"{label} contains a case without a usable id")
        if cid in mapped:
            raise AssertionError(f"{label} duplicate case id {cid}")
        mapped[cid] = case
    return mapped


def claimed_amounts(case):
    cid = case.get("id", "<unknown>")
    texts = []
    for step in case.get("steps") or []:
        if isinstance(step, dict):
            texts.append(str(step.get("expected") or ""))
            texts.append(str(step.get("action") or ""))
    blob = "\n".join(texts)
    goods = GOODS_RE.findall(blob)
    shipping = SHIPPING_RE.findall(blob)
    totals = TOTAL_RE.findall(blob)
    if not goods:
        raise AssertionError(f"{cid} steps do not state 优惠后商品金额")
    if not shipping:
        raise AssertionError(f"{cid} steps do not state 运费为 X.XX")
    if not totals:
        raise AssertionError(f"{cid} steps do not state 应付总额")
    goods_values = {money(item) for item in goods}
    shipping_values = {money(item) for item in shipping}
    total_values = {money(item) for item in totals}
    if len(goods_values) != 1:
        raise AssertionError(f"{cid} claimed 优惠后商品金额 is inconsistent: {sorted(goods_values)}")
    if len(shipping_values) != 1:
        raise AssertionError(f"{cid} claimed 运费 is inconsistent: {sorted(shipping_values)}")
    if len(total_values) != 1:
        raise AssertionError(f"{cid} claimed 应付总额 is inconsistent: {sorted(total_values)}")
    claimed_goods = goods_values.pop()
    claimed_shipping = shipping_values.pop()
    claimed_total = total_values.pop()
    for assertion in case.get("assertions") or []:
        if not isinstance(assertion, dict):
            continue
        target = str(assertion.get("target") or "")
        equals = assertion.get("equals")
        if equals is None:
            continue
        if target == "运费" and money(equals) != claimed_shipping:
            raise AssertionError(f"{cid} assertion 运费 {equals} does not match claimed shipping {claimed_shipping}")
        if target in {"优惠后商品金额", "商品金额"} and money(equals) != claimed_goods:
            raise AssertionError(f"{cid} assertion goods {equals} does not match claimed goods {claimed_goods}")
        if target in {"应付总额", "含运费应付总额"} and money(equals) != claimed_total:
            raise AssertionError(f"{cid} assertion total {equals} does not match claimed total {claimed_total}")
    return claimed_goods, claimed_shipping, claimed_total


def expected_shipping_amounts(case):
    cid = case.get("id", "<unknown>")
    test_data = case.get("test_data")
    if not isinstance(test_data, dict):
        raise AssertionError(f"{cid} missing test_data")
    if "member" not in test_data:
        raise AssertionError(f"{cid} test_data missing member")
    member = test_data["member"]
    if not isinstance(member, bool):
        raise AssertionError(f"{cid} test_data.member must be boolean")
    if "amount_before_discount" in test_data and "discount" in test_data:
        expected_goods = money(Decimal(str(test_data["amount_before_discount"])) - Decimal(str(test_data["discount"])))
        if "payable_after_discount" not in test_data:
            raise AssertionError(f"{cid} test_data missing payable_after_discount")
        declared = money(test_data["payable_after_discount"])
        if declared != expected_goods:
            raise AssertionError(
                f"{cid} payable_after_discount {declared} != amount_before_discount - discount {expected_goods}"
            )
    else:
        if "payable_after_discount" not in test_data:
            raise AssertionError(f"{cid} test_data missing payable_after_discount")
        expected_goods = money(test_data["payable_after_discount"])
    expected_shipping = FREE_SHIPPING if (member and expected_goods >= FREE_SHIPPING_THRESHOLD) else PAID_SHIPPING
    expected_total = money(expected_goods + expected_shipping)
    return expected_goods, expected_shipping, expected_total


def validate_shipping_case(case):
    cid = case.get("id", "<unknown>")
    expected_goods, expected_shipping, expected_total = expected_shipping_amounts(case)
    claimed_goods, claimed_shipping, claimed_total = claimed_amounts(case)
    if claimed_goods != expected_goods:
        raise AssertionError(f"{cid} claimed 优惠后商品金额 {claimed_goods} != independent {expected_goods}")
    if claimed_shipping != expected_shipping:
        raise AssertionError(f"{cid} claimed 运费 {claimed_shipping} != independent {expected_shipping}")
    if claimed_total != expected_total:
        raise AssertionError(f"{cid} claimed 应付总额 {claimed_total} != independent {expected_total}")
    if claimed_goods == claimed_total and expected_shipping != FREE_SHIPPING:
        raise AssertionError(f"{cid} 优惠后商品金额 and 含运费应付总额 collapsed while shipping is {expected_shipping}")


def validate_web_shipping_cases(data):
    cases = case_map(data, "web")
    if len(cases) != 7:
        raise AssertionError(f"web examples must contain 7 cases, got {len(cases)}")
    required_inputs = {
        (True, money("99.99"), None, None),
        (True, money("119.99"), None, None),
        (True, money("120.00"), None, None),
        (True, money("120.01"), None, None),
        (True, money("100.00"), None, None),
        (True, money("119.99"), money("130.00"), money("10.01")),
        (False, money("150.00"), None, None),
    }
    seen_inputs = set()
    for case in cases.values():
        validate_shipping_case(case)
        test_data = case["test_data"]
        seen_inputs.add(
            (
                test_data["member"],
                money(test_data["payable_after_discount"]),
                money(test_data["amount_before_discount"]) if "amount_before_discount" in test_data else None,
                money(test_data["discount"]) if "discount" in test_data else None,
            )
        )
    missing = required_inputs - seen_inputs
    if missing:
        raise AssertionError(f"web examples missing required amount inputs: {sorted(missing)}")


def validate_incremental_shipping_cases(data, history):
    history_cases = case_map(history, "history")
    current_cases = case_map(data, "incremental")
    history_ids = set(history_cases)
    if history_ids != {"TEST-001", "TEST-003", "TEST-008"}:
        raise AssertionError(f"history ids must be TEST-001/003/008, got {sorted(history_ids)}")
    current_ids = set(current_cases)
    expected_ids = {"TEST-003", "TEST-008", "TEST-009", "TEST-010", "TEST-011", "TEST-012", "TEST-013"}
    if current_ids != expected_ids:
        raise AssertionError(f"incremental current ids must be {sorted(expected_ids)}, got {sorted(current_ids)}")
    if "TEST-001" in current_ids:
        raise AssertionError("retired TEST-001 must not re-enter the current executable cases")
    for reused in ("TEST-003", "TEST-008"):
        if reused not in current_cases:
            raise AssertionError(f"valid historical case {reused} was not reused")
    for case in current_cases.values():
        validate_shipping_case(case)


def require_source(case, field, source_case):
    cid = case.get("id", "<unknown>")
    payload = (case.get("test_data") or {}).get(field)
    if not isinstance(payload, dict):
        raise AssertionError(f"{cid} test_data.{field} must be an object")
    if payload.get("source_case") != source_case:
        raise AssertionError(f"{cid} test_data.{field}.source_case must be {source_case}")
    source_field = payload.get("source_field")
    if not isinstance(source_field, str) or not source_field.strip():
        raise AssertionError(f"{cid} test_data.{field}.source_field must be a non-empty string")
    return source_field


def validate_api_smoke_cases(data):
    cases = case_map(data, "api")
    if len(cases) > 5:
        raise AssertionError(f"api smoke cases must be <= 5, got {len(cases)}")
    platforms = set()
    for case in cases.values():
        declared = case.get("platforms")
        if not isinstance(declared, list) or not declared:
            raise AssertionError(f"{case['id']} missing platforms")
        platforms.update(declared)
        reqs = case.get("execution_requirements")
        if reqs is not None:
            if not isinstance(reqs, dict):
                raise AssertionError(f"{case['id']} execution_requirements must be an object")
            if not isinstance(reqs.get("environment"), str) or not reqs["environment"].strip():
                raise AssertionError(f"{case['id']} execution_requirements.environment must be a non-empty string")
            capabilities = reqs.get("capabilities")
            if not isinstance(capabilities, list) or not capabilities or not all(isinstance(item, str) and item.strip() for item in capabilities):
                raise AssertionError(f"{case['id']} execution_requirements.capabilities must be a non-empty string array")
    if platforms != {"API"}:
        raise AssertionError(f"api platform set must be {{'API'}}, got {sorted(platforms)}")
    for cid in ("TEST-002", "TEST-003"):
        if cid not in cases:
            raise AssertionError(f"api examples missing {cid}")
        depends = cases[cid].get("depends_on")
        if not isinstance(depends, list) or "TEST-001" not in depends:
            raise AssertionError(f"{cid} must depend on TEST-001")
    if "TEST-001" not in cases:
        raise AssertionError("api examples missing TEST-001")
    reqs = cases["TEST-001"].get("execution_requirements")
    if not isinstance(reqs, dict):
        raise AssertionError("TEST-001 execution_requirements must be present")
    for field in ("caller", "requestId", "text", "jobId"):
        require_source(cases["TEST-002"], field, "TEST-001")
    require_source(cases["TEST-003"], "jobId", "TEST-001")
    if "TEST-004" not in cases:
        raise AssertionError("api examples missing TEST-004")
    empty = cases["TEST-004"].get("test_data") or {}
    text = empty.get("text")
    if not isinstance(text, dict) or text.get("value") != "":
        raise AssertionError("TEST-004 test_data.text.value must be empty")
    for field in ("caller", "requestId"):
        payload = empty.get(field)
        if not isinstance(payload, dict) or not payload:
            raise AssertionError(f"TEST-004 must keep other valid parameter {field}")


def nonempty_text(value):
    return isinstance(value, str) and bool(value.strip())


def validate_mobile_cases(data):
    cases = case_map(data, "mobile")
    platforms = set()
    for case in cases.values():
        declared = case.get("platforms")
        if not isinstance(declared, list) or not declared:
            raise AssertionError(f"{case['id']} missing platforms")
        platforms.update(declared)
    if not {"Android", "iOS"}.issubset(platforms):
        raise AssertionError(f"mobile platform set must cover Android and iOS, got {sorted(platforms)}")
    for cid in ("TEST-003", "TEST-004", "TEST-005", "TEST-006"):
        if cid not in cases:
            raise AssertionError(f"mobile examples missing {cid}")
    if not nonempty_text(cases["TEST-003"].get("preconditions")):
        raise AssertionError("TEST-003 preconditions must be a non-empty string")
    if not nonempty_text(cases["TEST-003"].get("cleanup")):
        raise AssertionError("TEST-003 cleanup must be a non-empty string")
    steps = cases["TEST-006"].get("steps")
    if not nonempty_text(cases["TEST-006"].get("preconditions")):
        raise AssertionError("TEST-006 preconditions must be a non-empty string")
    if not isinstance(steps, list) or len(steps) < 2:
        raise AssertionError("TEST-006 must keep a multi-step structure")
    if not nonempty_text(cases["TEST-006"].get("cleanup")):
        raise AssertionError("TEST-006 cleanup must be a non-empty string")
    for cid in ("TEST-004", "TEST-005"):
        if not nonempty_text(cases[cid].get("cleanup")):
            raise AssertionError(f"{cid} cleanup must be a non-empty string")


def find_case(data, cid):
    for case in data["cases"]:
        if case.get("id") == cid:
            return case
    raise AssertionError(f"missing case {cid}")


class ExampleBusinessTests(unittest.TestCase):
    def test_web_shipping_cases(self):
        validate_web_shipping_cases(load("examples/web.json"))

    def test_incremental_shipping_cases_and_history_readonly(self):
        before_bytes = HISTORY_PATH.read_bytes()
        before_hash = hashlib.sha256(before_bytes).hexdigest()
        proc = subprocess.run(
            [sys.executable, "scripts/validate_cases.py", str(HISTORY_PATH), "--json"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        after_bytes = HISTORY_PATH.read_bytes()
        self.assertEqual(before_bytes, after_bytes)
        self.assertEqual(before_hash, hashlib.sha256(after_bytes).hexdigest())
        validate_incremental_shipping_cases(load("examples/incremental.json"), json.loads(before_bytes.decode("utf-8")))

    def test_api_smoke_cases(self):
        validate_api_smoke_cases(load("examples/api.json"))

    def test_mobile_cases(self):
        validate_mobile_cases(load("examples/mobile.json"))

    def test_reverse_web_full_threshold_charged_shipping(self):
        original = load("examples/web.json")
        validate_web_shipping_cases(original)
        mutated = copy.deepcopy(original)
        case = find_case(mutated, "TEST-003")
        case["steps"][0]["expected"] = "优惠后商品金额为 120.00 元，运费为 8.00 元，含运费应付总额为 128.00 元"
        case["assertions"][0]["equals"] = "8.00"
        with self.assertRaises(AssertionError) as ctx:
            validate_web_shipping_cases(mutated)
        self.assertIn("TEST-003", str(ctx.exception))
        self.assertRegex(str(ctx.exception), r"运费|应付总额")

    def test_reverse_web_member_100_wrongly_free_shipping(self):
        original = load("examples/web.json")
        validate_web_shipping_cases(original)
        mutated = copy.deepcopy(original)
        case = find_case(mutated, "TEST-005")
        case["steps"][0]["expected"] = "优惠后商品金额为 100.00 元，运费为 0.00 元，含运费应付总额为 100.00 元"
        case["assertions"][0]["equals"] = "0.00"
        with self.assertRaises(AssertionError) as ctx:
            validate_web_shipping_cases(mutated)
        self.assertIn("TEST-005", str(ctx.exception))
        self.assertRegex(str(ctx.exception), r"运费|应付总额")

    def test_reverse_web_discount_changed_but_goods_unchanged(self):
        original = load("examples/web.json")
        validate_web_shipping_cases(original)
        mutated = copy.deepcopy(original)
        case = find_case(mutated, "TEST-006")
        case["test_data"]["discount"] = "9.99"
        with self.assertRaises(AssertionError) as ctx:
            validate_web_shipping_cases(mutated)
        self.assertIn("TEST-006", str(ctx.exception))
        self.assertIn("payable_after_discount", str(ctx.exception))

    def test_reverse_incremental_test012_restores_old_free_shipping(self):
        history = load("evals/host-eval/05-incremental-history-input.json")
        original = load("examples/incremental.json")
        validate_incremental_shipping_cases(original, history)
        mutated = copy.deepcopy(original)
        case = find_case(mutated, "TEST-012")
        case["steps"][1]["expected"] = "运费为 0.00 元，含运费应付总额为 100.00 元"
        with self.assertRaises(AssertionError) as ctx:
            validate_incremental_shipping_cases(mutated, history)
        self.assertIn("TEST-012", str(ctx.exception))
        self.assertRegex(str(ctx.exception), r"运费|应付总额")

    def test_reverse_api_test003_loses_depends_on(self):
        original = load("examples/api.json")
        validate_api_smoke_cases(original)
        mutated = copy.deepcopy(original)
        find_case(mutated, "TEST-003")["depends_on"] = []
        with self.assertRaises(AssertionError) as ctx:
            validate_api_smoke_cases(mutated)
        self.assertIn("TEST-003", str(ctx.exception))
        self.assertIn("TEST-001", str(ctx.exception))

    def test_reverse_mobile_drops_all_ios_platforms(self):
        original = load("examples/mobile.json")
        validate_mobile_cases(original)
        mutated = copy.deepcopy(original)
        for case in mutated["cases"]:
            case["platforms"] = [item for item in case.get("platforms") or [] if item != "iOS"]
        with self.assertRaises(AssertionError) as ctx:
            validate_mobile_cases(mutated)
        self.assertIn("iOS", str(ctx.exception))

    def test_reverse_incremental_retired_test001_returns(self):
        history = load("evals/host-eval/05-incremental-history-input.json")
        original = load("examples/incremental.json")
        validate_incremental_shipping_cases(original, history)
        mutated = copy.deepcopy(original)
        retired = copy.deepcopy(history["cases"][0])
        mutated["cases"].append(retired)
        with self.assertRaises(AssertionError) as ctx:
            validate_incremental_shipping_cases(mutated, history)
        self.assertIn("TEST-001", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
