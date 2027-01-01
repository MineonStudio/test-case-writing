from __future__ import annotations

import copy
import math
import re
from datetime import datetime, timezone

from .constants import INACTIVE_LIFECYCLE, SCHEMA_VERSION

STEP_RE = re.compile(r"(?m)^\s*(\d+)\s*[\.、\)]\s*")
ID_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_-])([A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+)(?![A-Za-z0-9_-])")
CASE_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+$")


def utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def text(value):
    if value is None:
        return ""
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return ""
    return str(value)


def split_ids(value):
    if value is None:
        return []
    if isinstance(value, list):
        out = []
        for item in value:
            out.extend(split_ids(item))
        return out
    raw = text(value).strip()
    if not raw:
        return []
    return [p.strip() for p in re.split(r"[,，;；\n\r]+", raw) if p.strip()]


def exact_ids_in_text(blob):
    return set(ID_TOKEN_RE.findall(text(blob)))


def parse_percent(value):
    if value is None or text(value).strip() == "":
        return None, "empty"
    if isinstance(value, bool):
        return None, "invalid"
    if isinstance(value, (int, float)):
        num = float(value)
        if math.isnan(num) or math.isinf(num) or num < 0:
            return None, "invalid"
        if num > 1:
            if num > 100:
                return None, "out_of_range"
            return num / 100.0, None
        return num, None
    raw = text(value).strip()
    if raw.upper() in {"N/A", "NA"}:
        return None, "na"
    pct = raw.endswith("%")
    body = raw[:-1].strip() if pct else raw
    try:
        num = float(body)
    except ValueError:
        return None, "invalid"
    if math.isnan(num) or math.isinf(num) or num < 0:
        return None, "invalid"
    if pct:
        if num > 100:
            return None, "out_of_range"
        return num / 100.0, None
    if num > 1:
        if num > 100:
            return None, "out_of_range"
        return num / 100.0, None
    return num, None


def ratio_or_na(numer, denom):
    if not denom:
        return "N/A"
    return numer / denom


def numbered_items(raw_text):
    raw = text(raw_text).replace("\r\n", "\n").strip()
    if not raw:
        return []
    matches = list(STEP_RE.finditer(raw))
    if not matches:
        return [("?", raw)]
    items = []
    for i, match in enumerate(matches):
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(raw)
        items.append((match.group(1), raw[start:end].strip()))
    return items


def validate_legacy_steps(steps_text, expected_text):
    steps = numbered_items(steps_text)
    expects = numbered_items(expected_text)
    errors = []
    if not steps or steps[0][0] == "?":
        errors.append("steps not numbered")
        return errors, [], []
    if not expects or expects[0][0] == "?":
        errors.append("expects not numbered")
        return errors, steps, expects
    snums = [int(s[0]) for s in steps]
    enums = [int(e[0]) for e in expects]
    if snums != list(range(1, len(snums) + 1)):
        errors.append("step numbers must start at 1 and be consecutive")
    if enums != list(range(1, len(enums) + 1)):
        errors.append("expected numbers must start at 1 and be consecutive")
    if len(steps) != len(expects):
        errors.append("step/expect count mismatch")
    if snums != enums:
        errors.append("step/expect numbers differ")
    if any(not s[1] for s in steps) or any(not e[1] for e in expects):
        errors.append("empty step or expected content")
    return errors, steps, expects


def steps_from_legacy(steps_text, expected_text):
    errors, steps, expects = validate_legacy_steps(steps_text, expected_text)
    if errors:
        raise ValueError("; ".join(errors))
    return [
        {"index": i, "action": action, "expected": expected}
        for i, ((_, action), (_, expected)) in enumerate(zip(steps, expects), start=1)
    ]


def steps_to_columns(steps):
    actions, expects = [], []
    for step in steps or []:
        idx = step.get("index")
        actions.append(f"{idx}. {text(step.get('action'))}")
        expects.append(f"{idx}. {text(step.get('expected'))}")
    return "\n".join(actions), "\n".join(expects)


def case_id_of(case):
    return text(case.get("case_id") or case.get("用例编号")).strip()


def req_id_of(row):
    return text(row.get("requirement_id") or row.get("需求编号")).strip()


def next_id(prefix, existing):
    nums = []
    for item in existing:
        raw = text(item)
        if raw.startswith(prefix + "-"):
            try:
                nums.append(int(raw.split("-")[-1]))
            except ValueError:
                pass
    return f"{prefix}-{(max(nums) + 1) if nums else 1:03d}"


def case_platforms(case, asset):
    plats = case.get("applicable_platforms") or []
    if plats:
        return list(plats)
    meta_plats = (asset.get("metadata") or {}).get("platforms") or []
    return list(meta_plats)


def normalize_case_for_export(case):
    item = copy.deepcopy(case) if isinstance(case, dict) else {}
    cid = case_id_of(item)
    if cid:
        item["case_id"] = cid
        item["用例编号"] = cid
    if item.get("steps"):
        steps_text, expect_text = steps_to_columns(item["steps"])
        item["测试步骤"] = steps_text
        item["期待结果"] = expect_text
    mapping = {
        "所属模块": "module",
        "用例标题": "title",
        "优先级": "priority",
        "前置条件": "preconditions",
        "执行方式": "execution_method",
        "测试结果": "legacy_result",
        "归属专项": "specialty",
        "执行备注": "notes",
    }
    for zh, en in mapping.items():
        if zh in item and en not in item:
            item[en] = item[zh]
        if en in item and zh not in item:
            item[zh] = item[en]
    return item


def get_current_baseline(asset):
    state = {}
    for rel in asset.get("change_relations") or []:
        ctype = text(rel.get("变更类型") or rel.get("change_type"))
        old_id = text(rel.get("原用例编号") or rel.get("old_case_id"))
        new_id = text(rel.get("新用例编号") or rel.get("new_case_id"))
        if ctype in {"替代", "废弃"} and old_id:
            state[old_id] = "inactive"
        elif ctype == "暂停" and old_id:
            state[old_id] = "inactive"
        elif ctype == "恢复":
            state[new_id or old_id] = "active"
        elif ctype in {"拆分", "合并"} and old_id:
            state[old_id] = "inactive"
    out = []
    for case in asset.get("cases") or []:
        cid = case_id_of(case)
        life = text(case.get("lifecycle_status") or "")
        decided = state.get(cid)
        if decided == "active":
            out.append(case)
            continue
        if decided == "inactive" or life in INACTIVE_LIFECYCLE or case.get("in_current_baseline") is False:
            continue
        out.append(case)
    return out
