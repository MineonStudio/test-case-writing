#!/usr/bin/env python3
"""Shared deterministic kernel for test-case assets.

JSON is the source of truth. This module is offline, standard-library only,
and never talks to external systems.
"""
from __future__ import annotations

import copy
import json
import math
import os
import re
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

MAIN_COLUMNS = [
    "用例编号",
    "所属模块",
    "用例标题",
    "优先级",
    "前置条件",
    "测试步骤",
    "执行方式",
    "期待结果",
    "测试结果",
    "归属专项",
    "执行备注",
]
CLARIFY_COLUMNS = [
    "待澄清编号",
    "所属模块",
    "问题描述",
    "缺失或冲突类型",
    "影响范围",
    "关联需求编号",
    "关联用例编号",
    "当前处理方式",
    "建议确认方",
    "状态",
]
DEV_COLUMNS = [
    "自查编号",
    "所属模块",
    "自查项",
    "不能黑盒执行的原因",
    "建议验证方式",
    "关联需求编号",
    "关联用例编号",
    "风险等级",
    "所需权限或环境",
    "备注",
]
MATRIX_COLUMNS = [
    "需求编号",
    "需求来源",
    "所属模块",
    "独立需求点",
    "测试对象",
    "风险等级",
    "适用测试专项",
    "关联用例编号",
    "覆盖状态",
    "未覆盖原因",
    "待澄清项编号",
]
CHANGE_COLUMNS = [
    "原用例编号",
    "新用例编号",
    "变更类型",
    "变更原因",
    "生效版本",
    "失效版本",
    "当前是否参与执行",
]
PLATFORM_COLUMNS = [
    "用例编号",
    "平台",
    "系统版本",
    "设备型号",
    "应用版本",
    "执行结果",
    "实测信息",
    "缺陷编号",
    "证据位置",
]
DEFAULT_SHEETS = ["测试用例", "统计", "待澄清清单", "研发单测与代码自查项"]
PRIORITIES = {"P0", "P1", "P2", "P3"}
EXEC_MODES = {"AI 执行", "人工执行"}
RESULTS = {"未执行", "通过", "失败", "阻塞"}
COVER_STATES = {"已覆盖", "部分覆盖", "未覆盖", "待澄清", "不适用"}
CHANGE_TYPES = {"新增", "修改", "复用", "替代", "废弃", "暂停", "恢复", "缺陷回归", "拆分", "合并"}
DESIGN_STATUSES = {"可执行", "部分可执行", "待澄清", "观察项", "环境依赖", "研发自查", "不适用"}
LIFECYCLE = {"新增", "修改", "复用", "替代", "废弃", "暂停", "恢复", "缺陷回归", "有效", "失效"}
FLOW_STATUSES = {"当前待测", "已下发", "暂时跳过", "等待反馈", "待复测", "暂停", "已完成"}
VAGUE = ["正常显示", "运行正常", "符合预期", "无异常", "成功即可", "页面正确", "显示正常"]
STEP_RE = re.compile(r"(?m)^\s*(\d+)\s*[\.、\)]\s*")
ID_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]*-\d+")
INACTIVE_LIFECYCLE = {"替代", "废弃", "暂停", "失效"}
SCHEMA_VERSION = "3.0.0"


def utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def add(findings, level, code, message, deterministic=True):
    findings.append(
        {
            "level": level,
            "code": code,
            "message": message,
            "deterministic": deterministic,
        }
    )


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
    parts = [p.strip() for p in re.split(r"[,，;；\s]+", raw) if p.strip()]
    return parts


def exact_ids_in_text(blob):
    return set(ID_TOKEN_RE.findall(text(blob)))


def parse_percent(value):
    """Return (ratio or None, error or None). Zero-denominator handled by caller."""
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
    if raw.upper() in {"N/A", "NA", "NONE", "NULL"}:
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


def steps_from_legacy(steps_text, expected_text):
    steps = numbered_items(steps_text)
    expects = numbered_items(expected_text)
    paired = []
    for i, ((sn, action), (en, expected)) in enumerate(zip(steps, expects), start=1):
        paired.append({"index": i, "action": action, "expected": expected, "legacy_step": sn, "legacy_expected": en})
    return paired


def steps_to_columns(steps):
    actions = []
    expects = []
    for step in steps or []:
        idx = step.get("index")
        actions.append(f"{idx}. {text(step.get('action'))}")
        expects.append(f"{idx}. {text(step.get('expected'))}")
    return "\n".join(actions), "\n".join(expects)


def case_id_of(case):
    return text(case.get("case_id") or case.get("用例编号")).strip()


def req_id_of(row):
    return text(row.get("requirement_id") or row.get("需求编号")).strip()


def normalize_case(case):
    item = copy.deepcopy(case) if isinstance(case, dict) else {}
    cid = case_id_of(item)
    if cid:
        item["case_id"] = cid
        item["用例编号"] = cid
    item.setdefault("case_revision", 1)
    if not item.get("steps"):
        legacy_steps = numbered_items(item.get("测试步骤"))
        legacy_expects = numbered_items(item.get("期待结果"))
        if (
            legacy_steps
            and legacy_expects
            and legacy_steps[0][0] != "?"
            and legacy_expects[0][0] != "?"
            and len(legacy_steps) == len(legacy_expects)
        ):
            item["steps"] = steps_from_legacy(item.get("测试步骤"), item.get("期待结果"))
        else:
            item["steps"] = []
    else:
        steps_text, expect_text = steps_to_columns(item["steps"])
        item.setdefault("测试步骤", steps_text)
        item.setdefault("期待结果", expect_text)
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
    if "requirement_ids" not in item:
        item["requirement_ids"] = sorted(exact_ids_in_text(item.get("执行备注") or item.get("notes") or ""))
        item["requirement_ids"] = [x for x in item["requirement_ids"] if x.startswith("REQ-") or x.startswith("req-")]
    item.setdefault("design_status", "可执行")
    item.setdefault("lifecycle_status", "有效")
    item.setdefault("risk_level", "中")
    item.setdefault("applicable_platforms", [])
    item.setdefault("execution_reason", "")
    item.setdefault("in_current_baseline", item.get("lifecycle_status") not in INACTIVE_LIFECYCLE)
    return item


def normalize_asset(data):
    if data is None:
        return None
    if isinstance(data, list):
        data = {"cases": data}
    asset = copy.deepcopy(data)
    asset.setdefault("schema_version", SCHEMA_VERSION)
    meta = asset.setdefault("metadata", {})
    meta.setdefault("project_id", "PROJ-UNSET")
    meta.setdefault("asset_revision", 1)
    meta.setdefault("task_mode", asset.get("task_mode") or "全量设计")
    cases = [normalize_case(c) for c in (asset.get("cases") or [])]
    asset["cases"] = cases
    if asset.get("historical_cases"):
        asset["historical_cases"] = [normalize_case(c) for c in asset["historical_cases"]]
    asset.setdefault("requirements", [])
    asset.setdefault("requirement_matrix", [])
    asset.setdefault("change_relations", [])
    asset.setdefault("execution_plans", [])
    asset.setdefault("execution_runs", [])
    asset.setdefault("platform_matrix", [])
    asset.setdefault("clarifications", [])
    asset.setdefault("dev_checks", [])
    asset.setdefault("environment_dependencies", asset.get("env_dependencies") or [])
    asset.setdefault("defects", [])
    asset.setdefault("residual_risks", [])
    asset.setdefault("stats", {})
    asset.setdefault("session_context", {})
    return asset


def load_json_file(path: Path):
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        raise ValueError("empty file")
    return json.loads(raw)


def atomic_write_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name, suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    reread = load_json_file(path)
    return reread


def current_baseline_cases(asset):
    replaced = set()
    for rel in asset.get("change_relations") or []:
        ctype = text(rel.get("变更类型") or rel.get("change_type"))
        old_id = text(rel.get("原用例编号") or rel.get("old_case_id"))
        active = text(rel.get("当前是否参与执行") or rel.get("active"))
        if ctype in {"替代", "废弃"} or active in {"否", "false", "False", "0"}:
            if old_id:
                replaced.add(old_id)
    out = []
    for case in asset.get("cases") or []:
        cid = case_id_of(case)
        life = text(case.get("lifecycle_status") or "")
        if cid in replaced or life in INACTIVE_LIFECYCLE or case.get("in_current_baseline") is False:
            continue
        out.append(case)
    return out


def latest_runs_by_instance(asset):
    latest = {}
    history_count = 0
    for run in asset.get("execution_runs") or []:
        if text(run.get("record_status") or "有效") in {"撤销", "void"}:
            continue
        history_count += 1
        key = (
            text(run.get("case_id")),
            text(run.get("version") or asset.get("metadata", {}).get("current_test_version") or ""),
            text(run.get("run_id") or ""),
            text(run.get("platform") or ""),
            text(run.get("device") or ""),
        )
        prev = latest.get(key)
        if prev is None or text(run.get("executed_at")) >= text(prev.get("executed_at")):
            latest[key] = run
    return latest, history_count


def compute_coverage(asset):
    matrix = asset.get("requirement_matrix") or []
    by_id = {}
    for row in matrix:
        rid = req_id_of(row)
        if rid:
            by_id[rid] = row
    n = len(by_id)
    states = Counter(text(r.get("覆盖状态") or r.get("coverage_status")) for r in by_id.values())
    n_na = states.get("不适用", 0)
    n_clarify = states.get("待澄清", 0)
    n_full = states.get("已覆盖", 0)
    n_partial = states.get("部分覆盖", 0)
    n_uncovered = states.get("未覆盖", 0)
    n_app = n - n_na - n_clarify
    cases = {case_id_of(c): c for c in asset.get("cases") or []}
    executable_full = 0
    high_app = 0
    high_full = 0
    for row in by_id.values():
        state = text(row.get("覆盖状态") or row.get("coverage_status"))
        risk = text(row.get("风险等级") or row.get("risk_level"))
        if state in {"不适用", "待澄清"}:
            continue
        if risk == "高":
            high_app += 1
            if state == "已覆盖":
                high_full += 1
        if state != "已覆盖":
            continue
        linked = split_ids(row.get("关联用例编号") or row.get("case_ids"))
        ok = True
        for cid in linked:
            case = cases.get(cid)
            if not case:
                ok = False
                break
            design = text(case.get("design_status") or "可执行")
            if design in {"待澄清", "环境依赖", "观察项", "研发自查", "不适用"}:
                ok = False
                break
        if ok and linked:
            executable_full += 1
    return {
        "需求总数": n,
        "已确认适用需求数": n_app,
        "已完整覆盖需求数": n_full,
        "部分覆盖需求数": n_partial,
        "未覆盖需求数": n_uncovered,
        "待澄清需求数": n_clarify,
        "不适用需求数": n_na,
        "需求设计覆盖率": ratio_or_na(n_full, n_app),
        "可执行需求覆盖率": ratio_or_na(executable_full, n_app),
        "高风险需求完整覆盖率": ratio_or_na(high_full, high_app),
        "高风险适用需求数": high_app,
        "高风险完整覆盖需求数": high_full,
        "可执行完整覆盖需求数": executable_full,
    }


def planned_instances(asset):
    matrix = asset.get("platform_matrix") or []
    if matrix:
        return matrix
    baseline = current_baseline_cases(asset)
    platforms = asset.get("metadata", {}).get("platforms") or []
    instances = []
    for case in baseline:
        plats = case.get("applicable_platforms") or platforms or [""]
        for plat in plats:
            instances.append({"case_id": case_id_of(case), "platform": plat, "priority": case.get("优先级") or case.get("priority")})
    return instances


def compute_execution_stats(asset):
    instances = planned_instances(asset)
    latest, history_count = latest_runs_by_instance(asset)
    # If no execution_runs, fall back to platform matrix / case result for current round only.
    results = []
    if latest:
        for inst in instances:
            cid = text(inst.get("case_id") or inst.get("用例编号"))
            plat = text(inst.get("platform") or inst.get("平台"))
            match = None
            for key, run in latest.items():
                if key[0] == cid and (not plat or not key[3] or key[3] == plat):
                    match = run
                    break
            results.append(text((match or {}).get("result") or "未执行"))
    elif asset.get("platform_matrix"):
        results = [text(r.get("执行结果") or r.get("result") or "未执行") for r in asset["platform_matrix"]]
    else:
        results = [text(c.get("测试结果") or "未执行") for c in current_baseline_cases(asset)]
    total = len(results)
    passed = results.count("通过")
    failed = results.count("失败")
    blocked = results.count("阻塞")
    pending = results.count("未执行")
    p0_ids = {case_id_of(c) for c in current_baseline_cases(asset) if text(c.get("优先级") or c.get("priority")) == "P0"}
    p0_results = []
    if asset.get("platform_matrix"):
        for row in asset["platform_matrix"]:
            if text(row.get("用例编号") or row.get("case_id")) in p0_ids:
                p0_results.append(text(row.get("执行结果") or "未执行"))
    else:
        p0_results = [
            text(c.get("测试结果") or "未执行")
            for c in current_baseline_cases(asset)
            if case_id_of(c) in p0_ids
        ]
    p0_total = len(p0_results)
    p0_done = p0_results.count("通过") + p0_results.count("失败")
    p0_pass = p0_results.count("通过")
    return {
        "应执行实例总数": total,
        "通过": passed,
        "失败": failed,
        "阻塞": blocked,
        "未执行": pending,
        "实际执行完成率": ratio_or_na(passed + failed, total),
        "实际执行通过率": ratio_or_na(passed, passed + failed),
        "计划通过率": ratio_or_na(passed, total),
        "阻塞率": ratio_or_na(blocked, total),
        "P0完成率": ratio_or_na(p0_done, p0_total),
        "P0通过率": ratio_or_na(p0_pass, p0_done),
        "历史总执行次数": history_count,
        "最新结果实例数": len(latest) if latest else total,
    }


def compute_asset_counts(asset):
    cases = asset.get("cases") or []
    baseline = current_baseline_cases(asset)
    changes = asset.get("change_relations") or []
    counts = Counter(text(r.get("变更类型") or r.get("change_type")) for r in changes)
    latest, history_count = latest_runs_by_instance(asset)
    executed = 0
    if latest:
        executed = sum(1 for r in latest.values() if text(r.get("result")) in {"通过", "失败", "阻塞"})
    elif asset.get("platform_matrix"):
        executed = sum(1 for r in asset["platform_matrix"] if text(r.get("执行结果")) in {"通过", "失败", "阻塞"})
    return {
        "资产用例总数": len(cases),
        "当前有效用例数": len(baseline),
        "新增数": counts.get("新增", 0),
        "复用数": counts.get("复用", 0),
        "被替代数": counts.get("替代", 0),
        "废弃数": counts.get("废弃", 0),
        "暂停数": counts.get("暂停", 0),
        "计划执行数": len(planned_instances(asset)),
        "实际执行数": executed,
        "历史总执行次数": history_count,
    }


def recompute_stats(asset):
    stats = {}
    stats.update(compute_coverage(asset))
    stats.update(compute_execution_stats(asset))
    stats.update(compute_asset_counts(asset))
    cases = current_baseline_cases(asset)
    stats["用例总数"] = len(asset.get("cases") or [])
    stats["P0条数"] = sum(1 for c in cases if text(c.get("优先级") or c.get("priority")) == "P0")
    stats["测试用例数"] = len(cases)
    stats["计划执行实例数"] = len(planned_instances(asset))
    return stats


def _check_steps(findings, case):
    cid = case_id_of(case)
    steps = case.get("steps") or []
    if steps:
        indexes = [s.get("index") for s in steps]
        if indexes != list(range(1, len(steps) + 1)):
            add(findings, "ERROR", "STEP_NUMBERING", f"{cid} steps index must start at 1 and be consecutive")
        for step in steps:
            if not text(step.get("action")).strip() or not text(step.get("expected")).strip():
                add(findings, "ERROR", "STEP_EMPTY", f"{cid} step {step.get('index')} has empty action/expected")
        return
    steps_legacy = numbered_items(case.get("测试步骤"))
    expects = numbered_items(case.get("期待结果"))
    if not steps_legacy or steps_legacy[0][0] == "?":
        add(findings, "ERROR", "STEP_NUMBERING", f"{cid} 测试步骤 is not numbered")
        return
    nums = [int(s[0]) for s in steps_legacy]
    if nums != list(range(1, len(nums) + 1)):
        add(findings, "ERROR", "STEP_NUMBERING", f"{cid} step numbers must start at 1 without gaps/duplicates")
    if any(not s[1] for s in steps_legacy):
        add(findings, "ERROR", "STEP_EMPTY", f"{cid} empty step content")
    if len(steps_legacy) != len(expects) or [s[0] for s in steps_legacy] != [e[0] for e in expects]:
        add(findings, "ERROR", "STEP_EXPECT_MISMATCH", f"{cid} steps and expects mismatch")


def validate_asset(data, findings, completeness="FULL"):
    if data is None:
        add(findings, "ERROR", "EMPTY_DATA", "no delivery data")
        return
    if not isinstance(data, dict):
        add(findings, "ERROR", "SCHEMA", "delivery root must be an object or case list")
        return
    asset = normalize_asset(data)
    cases = asset.get("cases")
    if not isinstance(cases, list):
        add(findings, "ERROR", "SCHEMA", "cases must be a list")
        return
    if data.get("columns"):
        cols = data.get("columns")
        if cols != MAIN_COLUMNS:
            add(findings, "ERROR", "COLUMNS", f"main columns/order mismatch: {cols}")
        if len(cols) != len(set(cols)):
            add(findings, "ERROR", "COLUMNS", "duplicate column names")

    ids = []
    modules = defaultdict(list)
    for idx, case in enumerate(cases, start=1):
        cid = case_id_of(case)
        ids.append(cid)
        if not cid:
            add(findings, "ERROR", "MISSING_FIELD", f"case #{idx} empty case id")
        required_vals = {
            "module": case.get("所属模块") or case.get("module"),
            "title": case.get("用例标题") or case.get("title"),
            "priority": case.get("优先级") or case.get("priority"),
            "preconditions": case.get("前置条件") or case.get("preconditions"),
            "execution_method": case.get("执行方式") or case.get("execution_method"),
            "specialty": case.get("归属专项") or case.get("specialty"),
        }
        for name, value in required_vals.items():
            if not text(value).strip():
                add(findings, "ERROR", "MISSING_FIELD", f"{cid or idx} empty {name}")
        pri = text(case.get("优先级") or case.get("priority")).strip()
        if pri and pri not in PRIORITIES:
            add(findings, "ERROR", "ENUM", f"{cid} invalid priority {pri}")
        mode = text(case.get("执行方式") or case.get("execution_method")).strip()
        if mode and mode not in EXEC_MODES:
            add(findings, "ERROR", "ENUM", f"{cid} invalid execution_method {mode}")
        reason = text(case.get("execution_reason") or "")
        pre = text(case.get("前置条件") or case.get("preconditions"))
        notes = text(case.get("执行备注") or case.get("notes"))
        if mode == "人工执行" and not (reason.strip() or pre.strip()):
            add(findings, "ERROR", "MANUAL_REASON", f"{cid} 人工执行 missing execution_reason/preconditions")
        if mode == "人工执行" and not reason.strip() and "人工" not in pre and "原因" not in (pre + notes):
            add(findings, "ERROR", "MANUAL_REASON", f"{cid} 人工执行 missing explicit reason")
        if mode == "AI 执行" and not (reason.strip() or "计划" in notes or "环境" in pre or "账号" in pre or "工具" in (pre + notes + reason)):
            add(findings, "WARNING", "AI_CAPABILITY", f"{cid} AI 执行 lacks capability evidence", deterministic=False)
        result = text(case.get("测试结果") or case.get("legacy_result") or "未执行").strip()
        if result and result not in RESULTS:
            add(findings, "ERROR", "ENUM", f"{cid} invalid result {result}")
        _check_steps(findings, case)
        expect_text = text(case.get("期待结果"))
        for phrase in VAGUE:
            if phrase in expect_text:
                add(findings, "WARNING", "VAGUE_EXPECT", f"{cid} vague expected result contains '{phrase}'", deterministic=False)
        modules[text(case.get("所属模块") or case.get("module"))].append(pri)

        # FIX-03: every active case needs a trace basis
        if completeness == "FULL":
            basis = set(split_ids(case.get("requirement_ids"))) | exact_ids_in_text(notes)
            matrix_link = False
            for row in asset.get("requirement_matrix") or []:
                if cid in split_ids(row.get("关联用例编号") or row.get("case_ids")):
                    matrix_link = True
            specialty = text(case.get("归属专项") or case.get("specialty"))
            if not basis and not matrix_link and specialty not in {"安全", "UI/兼容"} and "专项" not in notes and "缺陷" not in notes and "REQ-" not in notes:
                # allow specialty/risk derived notes
                if not any(k in notes for k in ("REQ-", "专项", "风险", "缺陷", "DEF-")):
                    add(findings, "ERROR", "TRACE", f"{cid} missing requirement/risk/defect trace basis")

    dup_ids = [i for i, c in Counter(ids).items() if i and c > 1]
    if dup_ids:
        add(findings, "ERROR", "DUP_ID", f"duplicate case ids: {dup_ids}")

    case_ids = {i for i in ids if i}
    hist_ids = {case_id_of(c) for c in asset.get("historical_cases") or []}
    retired_ids = set()
    for rel in asset.get("change_relations") or []:
        if text(rel.get("变更类型")) in {"替代", "废弃"}:
            retired_ids.add(text(rel.get("原用例编号")))
    known_ids = case_ids | hist_ids | retired_ids

    # clarifications FIX-13
    clarifications = asset.get("clarifications") or []
    clarify_ids = []
    for item in clarifications:
        qid = text(item.get("待澄清编号") or item.get("clarification_id")).strip()
        clarify_ids.append(qid)
        for field in CLARIFY_COLUMNS:
            if field in item and item.get(field) is None:
                add(findings, "ERROR", "NULL_FIELD", f"clarification {qid} field {field} is null")
        if not qid:
            add(findings, "ERROR", "MISSING_FIELD", "clarification missing id")
        if not text(item.get("问题描述")).strip():
            add(findings, "ERROR", "MISSING_FIELD", f"{qid} empty 问题描述")
        for ref in split_ids(item.get("关联用例编号")):
            if ref not in known_ids:
                add(findings, "ERROR", "BAD_REF", f"clarification {qid} references missing case {ref}")
    if [i for i, c in Counter(clarify_ids).items() if i and c > 1]:
        add(findings, "ERROR", "DUP_ID", "duplicate clarification ids")
    clarify_set = {i for i in clarify_ids if i}

    # referenced Q ids in cases/matrix must exist even if list empty
    referenced_q = set()
    for case in cases:
        referenced_q |= {x for x in exact_ids_in_text(case.get("执行备注") or case.get("notes")) if x.startswith("Q-")}
    for row in asset.get("requirement_matrix") or []:
        referenced_q |= set(split_ids(row.get("待澄清项编号")))
    for qid in referenced_q:
        if qid not in clarify_set:
            add(findings, "ERROR", "BAD_REF", f"referenced clarification {qid} missing from list")

    # matrix FIX-03/04
    matrix = asset.get("requirement_matrix") or []
    req_ids = []
    linked_cases = set()
    for row in matrix:
        rid = req_id_of(row)
        req_ids.append(rid)
        state = text(row.get("覆盖状态") or row.get("coverage_status")).strip()
        linked = split_ids(row.get("关联用例编号") or row.get("case_ids"))
        linked_cases.update(linked)
        if state and state not in COVER_STATES:
            add(findings, "ERROR", "ENUM", f"{rid} invalid coverage state {state}")
        if state == "已覆盖" and not linked:
            add(findings, "ERROR", "TRACE", f"{rid} 已覆盖 must link valid cases")
        if state == "部分覆盖" and not text(row.get("未覆盖原因")).strip():
            add(findings, "ERROR", "TRACE", f"{rid} 部分覆盖 must describe the gap")
        if state == "未覆盖" and not text(row.get("未覆盖原因")).strip():
            add(findings, "ERROR", "TRACE", f"{rid} 未覆盖 must give reason")
        if state == "不适用" and not text(row.get("未覆盖原因")).strip():
            add(findings, "ERROR", "NA_REASON", f"{rid} 不适用 missing reason")
        if state == "待澄清":
            qid = text(row.get("待澄清项编号")).strip()
            if not qid or qid not in clarify_set:
                add(findings, "ERROR", "TRACE", f"{rid} 待澄清 must link a valid clarification id")
        for ref in linked:
            if ref not in known_ids:
                add(findings, "ERROR", "BAD_REF", f"requirement {rid} references missing case {ref}")
    if [i for i, c in Counter(req_ids).items() if i and c > 1]:
        add(findings, "ERROR", "DUP_ID", "duplicate requirement ids")

    # substring false match check is implicit via exact split_ids / token regex

    # change relations FIX-14
    relations = asset.get("change_relations") or []
    graph = defaultdict(list)
    for row in relations:
        ctype = text(row.get("变更类型")).strip()
        old_id = text(row.get("原用例编号")).strip()
        new_id = text(row.get("新用例编号")).strip()
        if ctype and ctype not in CHANGE_TYPES:
            add(findings, "ERROR", "ENUM", f"invalid change type {ctype}")
        if old_id and old_id not in known_ids:
            add(findings, "ERROR", "BAD_REF", f"change old id {old_id} does not exist")
        if new_id and new_id not in known_ids and ctype not in {"废弃", "暂停"}:
            add(findings, "ERROR", "BAD_REF", f"change new id {new_id} does not exist")
        if ctype == "替代" and old_id and new_id and old_id == new_id:
            add(findings, "ERROR", "REPLACE", "self-replacement is forbidden")
        if old_id and new_id and old_id != new_id and ctype in {"替代", "拆分", "合并"}:
            graph[old_id].append(new_id)
    # cycle detection
    visiting, visited = set(), set()

    def dfs(node):
        if node in visiting:
            return True
        if node in visited:
            return False
        visiting.add(node)
        for nxt in graph.get(node, []):
            if dfs(nxt):
                return True
        visiting.remove(node)
        visited.add(node)
        return False

    for node in list(graph):
        if dfs(node):
            add(findings, "ERROR", "REPLACE", "cyclic replacement detected")
            break

    # FIX-01 history vs current round
    historical = {case_id_of(c): c for c in asset.get("historical_cases") or []}
    current_map = {case_id_of(c): c for c in cases}
    for hid, old in historical.items():
        current = current_map.get(hid)
        if not current:
            continue
        old_expected = text(old.get("期待结果"))
        new_expected = text(current.get("期待结果"))
        replaced = any(text(r.get("原用例编号")) == hid and text(r.get("变更类型")) == "替代" for r in relations)
        if replaced and old_expected and new_expected and old_expected != new_expected:
            add(findings, "ERROR", "HISTORY_OVERWRITE", f"{hid} replaced case expected result was rewritten instead of superseded")
        # historical snapshot result must remain in historical_cases; current round may reset to 未执行
        # inheriting old pass into current round without a new execution is illegal when task is a new version
        old_result = text(old.get("测试结果"))
        new_result = text(current.get("测试结果"))
        if old_result in {"通过", "失败", "阻塞"} and new_result == old_result and asset.get("metadata", {}).get("current_test_version"):
            if text(asset.get("metadata", {}).get("current_test_version")) != text(asset.get("metadata", {}).get("requirement_version")):
                add(findings, "ERROR", "INHERIT_RESULT", f"{hid} must not inherit previous round result {old_result} into the new version")

    # new cases in design modes should be 未执行 unless execution_runs exist
    task_mode = text(asset.get("task_mode") or asset.get("metadata", {}).get("task_mode"))
    if task_mode in {"全量设计", "增量设计", "冒烟测试", "专项测试", "覆盖补充"} and not asset.get("execution_runs"):
        for case in cases:
            cid = case_id_of(case)
            if cid in historical and text(case.get("lifecycle_status")) in INACTIVE_LIFECYCLE:
                continue
            # current round result for reused cases must be 未执行 at design time
            if text(case.get("测试结果") or "未执行") != "未执行" and cid not in historical:
                add(findings, "ERROR", "NEW_RESULT", f"new case {cid} 测试结果 must be 未执行")
            if cid in historical and text(case.get("测试结果")) in {"通过", "失败", "阻塞"}:
                # reused historical case in current design snapshot should be reset
                if any(text(r.get("原用例编号")) == cid and text(r.get("变更类型")) == "复用" for r in relations) or cid in historical:
                    add(findings, "ERROR", "INHERIT_RESULT", f"{cid} current round must start as 未执行, historical result stays in historical_cases")

    # platform matrix FIX-07
    platform_matrix = asset.get("platform_matrix") or []
    required_platforms = asset.get("metadata", {}).get("platforms") or asset.get("required_platforms") or []
    if platform_matrix:
        seen = set()
        actual_platforms = set()
        for row in platform_matrix:
            cid = text(row.get("用例编号") or row.get("case_id"))
            plat = text(row.get("平台") or row.get("platform"))
            device = text(row.get("设备型号") or row.get("device"))
            rnd = text(row.get("轮次") or row.get("run_id") or "")
            key = (cid, plat, device, rnd)
            if key in seen:
                add(findings, "ERROR", "PLATFORM", f"duplicate execution instance {key}")
            seen.add(key)
            actual_platforms.add(plat)
            if cid not in known_ids:
                add(findings, "ERROR", "BAD_REF", f"platform matrix references missing case {cid}")
            result = text(row.get("执行结果") or row.get("result"))
            if result and result not in RESULTS:
                add(findings, "ERROR", "ENUM", f"platform matrix invalid result {result}")
        if required_platforms:
            missing = [p for p in required_platforms if p not in actual_platforms]
            extra_dup = [p for p, n in Counter(text(r.get("平台") or r.get("platform")) for r in platform_matrix).items() if p and n and required_platforms and p not in required_platforms]
            if missing:
                add(findings, "ERROR", "PLATFORM", f"missing required platforms: {missing}")
            # two iOS rows cannot stand in for iOS+Android: if required has 2 platforms, actual unique must include both
            if len(set(required_platforms)) > 1 and set(required_platforms) - actual_platforms:
                add(findings, "ERROR", "PLATFORM", "required platform set is not fully represented")
        # overall pass forbidden if any required instance failed/blocked/pending when claiming overall pass
        claimed = text((asset.get("stats") or {}).get("整体结论") or "")
        if claimed == "通过":
            bad = [r for r in platform_matrix if text(r.get("执行结果")) in {"失败", "阻塞", "未执行", ""}]
            if bad:
                add(findings, "ERROR", "PLATFORM", "overall pass is forbidden while required instances failed/blocked/pending")

    # stats must match recomputation, not be trusted blindly FIX-04/05/06
    declared = data.get("stats") or {}
    computed = recompute_stats(asset)
    if declared:
        for key in (
            "需求总数",
            "已确认适用需求数",
            "已完整覆盖需求数",
            "部分覆盖需求数",
            "未覆盖需求数",
            "待澄清需求数",
            "不适用需求数",
            "用例总数",
            "P0条数",
        ):
            if key in declared:
                try:
                    if int(declared[key]) != int(computed[key]):
                        add(findings, "ERROR", "STATS", f"{key} {declared[key]} != recomputed {computed[key]}")
                except (TypeError, ValueError):
                    add(findings, "ERROR", "STATS", f"{key} is not an integer")
        for key in ("需求设计覆盖率", "可执行需求覆盖率", "高风险需求完整覆盖率"):
            if key in declared:
                expected = computed[key]
                got, err = parse_percent(declared[key])
                if expected == "N/A":
                    if text(declared[key]).strip() not in {"N/A", "NA"}:
                        add(findings, "ERROR", "STATS", f"{key} must be N/A when denominator is 0")
                elif err:
                    add(findings, "ERROR", "STATS", f"{key} invalid percent {declared[key]}")
                elif abs(got - float(expected)) > 0.001:
                    add(findings, "ERROR", "STATS", f"{key} {declared[key]} != recomputed {expected:.4f}")
        if "计划执行实例数" in declared and platform_matrix:
            try:
                if int(declared["计划执行实例数"]) != len(platform_matrix):
                    add(findings, "ERROR", "STATS", "计划执行实例数 mismatch")
            except (TypeError, ValueError):
                add(findings, "ERROR", "STATS", "计划执行实例数 invalid")

    # P0 ratio warning
    baseline = current_baseline_cases(asset)
    total = len(baseline) or len(cases)
    p0 = sum(1 for c in (baseline or cases) if text(c.get("优先级") or c.get("priority")) == "P0")
    if total and p0 / total > 0.30:
        add(findings, "WARNING", "P0_RATIO", f"suite P0 ratio {p0}/{total} exceeds 30% review signal")

    if data.get("max_new_cases") is not None:
        new_count = len([c for c in cases if case_id_of(c) not in hist_ids])
        if new_count > int(data["max_new_cases"]):
            add(findings, "ERROR", "COUNT_LIMIT", f"new cases {new_count} exceed limit {data['max_new_cases']}")

    # FIX-13 empty lists vs stats
    if declared:
        if "待澄清项数" in declared:
            try:
                if int(declared["待澄清项数"]) != len(clarifications):
                    add(findings, "ERROR", "STATS", "待澄清项数 mismatch")
            except (TypeError, ValueError):
                add(findings, "ERROR", "STATS", "待澄清项数 invalid")
        if "研发自查项数" in declared:
            try:
                if int(declared["研发自查项数"]) != len(asset.get("dev_checks") or []):
                    add(findings, "ERROR", "STATS", "研发自查项数 mismatch")
            except (TypeError, ValueError):
                add(findings, "ERROR", "STATS", "研发自查项数 invalid")

    for item in asset.get("dev_checks") or []:
        did = text(item.get("自查编号") or item.get("dev_check_id"))
        if not did:
            add(findings, "ERROR", "MISSING_FIELD", "dev check missing id")
        if not text(item.get("自查项")).strip():
            add(findings, "ERROR", "MISSING_FIELD", f"{did} empty 自查项")

    return asset
