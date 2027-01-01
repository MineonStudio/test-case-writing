from __future__ import annotations

from collections import Counter

from .constants import (
    CHANGE_TYPES,
    CLARIFY_COLUMNS,
    COVER_STATES,
    DEV_COLUMNS,
    EXEC_MODES,
    MAIN_COLUMNS,
    PRIORITIES,
    RESULTS,
    SUPPORTED_SCHEMA,
)
from .schema import validate_schema
from .execution import get_planned_instances, recompute_execution_statistics, resolve_execution_scope
from .model import (
    case_id_of,
    exact_ids_in_text,
    get_current_baseline,
    parse_percent,
    ratio_or_na,
    req_id_of,
    split_ids,
    text,
    validate_legacy_steps,
)


def add(findings, level, code, message, deterministic=True):
    findings.append({"level": level, "code": code, "message": message, "deterministic": deterministic})


def compute_coverage(asset):
    requirements = asset.get("requirements") or []
    matrix = asset.get("requirement_matrix") or []
    req_ids = []
    if requirements:
        req_ids = [req_id_of(r) or text(r.get("requirement_id")) for r in requirements]
    else:
        req_ids = [req_id_of(r) for r in matrix]
    req_ids = [r for r in req_ids if r]
    by_id = {req_id_of(r): r for r in matrix if req_id_of(r)}
    n = len(set(req_ids)) if req_ids else len(by_id)
    states = Counter(text(by_id[r].get("覆盖状态") or by_id[r].get("coverage_status")) for r in by_id)
    n_na = states.get("不适用", 0)
    n_clarify = states.get("待澄清", 0)
    n_full = states.get("已覆盖", 0)
    n_partial = states.get("部分覆盖", 0)
    n_uncovered = states.get("未覆盖", 0)
    n_app = n - n_na - n_clarify
    baseline_ids = {case_id_of(c) for c in get_current_baseline(asset)}
    cases = {case_id_of(c): c for c in asset.get("cases") or []}
    executable_full = 0
    high_app = 0
    high_full = 0
    for rid, row in by_id.items():
        state = text(row.get("覆盖状态") or row.get("coverage_status"))
        risk = text(row.get("风险等级") or row.get("risk_level"))
        if state in {"不适用", "待澄清"}:
            continue
        linked = [cid for cid in split_ids(row.get("关联用例编号") or row.get("case_ids")) if cid in baseline_ids]
        if risk == "高":
            high_app += 1
            if state == "已覆盖" and linked:
                high_full += 1
        if state != "已覆盖" or not linked:
            continue
        ok = True
        for cid in linked:
            case = cases.get(cid) or {}
            design = text(case.get("design_status") or "可执行")
            if design in {"待澄清", "环境依赖", "观察项", "研发自查", "不适用", "部分可执行"}:
                ok = False
        if ok:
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
    }


def validate_formal_asset(data, findings, completeness="FULL"):
    if data is None:
        add(findings, "ERROR", "EMPTY_DATA", "no delivery data")
        return
    if not isinstance(data, dict):
        add(findings, "ERROR", "SCHEMA", "root must be object")
        return
    if not data:
        add(findings, "ERROR", "SCHEMA", "empty object is not a valid asset")
        return
    version = text(data.get("schema_version"))
    if completeness == "FULL":
        if version not in SUPPORTED_SCHEMA:
            add(findings, "ERROR", "SCHEMA", f"unsupported or missing schema_version: {version}")
        meta = data.get("metadata")
        if not isinstance(meta, dict):
            add(findings, "ERROR", "SCHEMA", "metadata is required")
        else:
            if not text(meta.get("project_id")):
                add(findings, "ERROR", "SCHEMA", "metadata.project_id required")
            rev = meta.get("asset_revision")
            if not isinstance(rev, int) or rev < 1:
                add(findings, "ERROR", "SCHEMA", "metadata.asset_revision must be positive integer")
        if not isinstance(data.get("cases"), list):
            add(findings, "ERROR", "SCHEMA", "cases must be a list")
            return
        for err in validate_schema(data):
            add(findings, "ERROR", "SCHEMA", err)
    cases = data.get("cases") or []
    if data.get("columns") is not None:
        cols = data.get("columns")
        if cols != MAIN_COLUMNS:
            add(findings, "ERROR", "COLUMNS", f"main columns/order mismatch: {cols}")
        if len(cols) != len(set(cols)):
            add(findings, "ERROR", "COLUMNS", "duplicate column names")
        if len(cols) > 11:
            add(findings, "ERROR", "COLUMNS", "main table has more than 11 columns")
    if completeness == "FULL" and isinstance(cases, list) and len(cases) == 0 and data.get("allow_empty_cases") is not True:
        add(findings, "ERROR", "EMPTY_CASES", "empty case list")

    ids = []
    for idx, case in enumerate(cases, start=1):
        if not isinstance(case, dict):
            add(findings, "ERROR", "SCHEMA", f"case #{idx} is not object")
            continue
        cid = case_id_of(case)
        ids.append(cid)
        if not cid:
            add(findings, "ERROR", "MISSING_FIELD", f"case #{idx} empty id")
        for field, keys in {
            "module": ("module", "所属模块"),
            "title": ("title", "用例标题"),
            "priority": ("priority", "优先级"),
            "preconditions": ("preconditions", "前置条件"),
            "execution_method": ("execution_method", "执行方式"),
            "specialty": ("specialty", "归属专项"),
        }.items():
            val = case.get(keys[0]) if case.get(keys[0]) is not None else case.get(keys[1])
            if val is None or not text(val).strip():
                add(findings, "ERROR", "MISSING_FIELD", f"{cid or idx} empty {field}")
        pri = text(case.get("priority") or case.get("优先级"))
        if pri and pri not in PRIORITIES:
            add(findings, "ERROR", "ENUM", f"{cid} invalid priority")
        mode = text(case.get("execution_method") or case.get("执行方式"))
        if mode and mode not in EXEC_MODES:
            add(findings, "ERROR", "ENUM", f"{cid} invalid execution_method")
        if mode == "人工执行" and not text(case.get("execution_reason")).strip():
            if completeness == "FULL" or not text(case.get("前置条件") or case.get("preconditions")).strip():
                add(findings, "ERROR", "MANUAL_REASON", f"{cid} missing execution_reason")
        if mode == "AI 执行":
            cap = text(case.get("execution_capability_status"))
            if cap not in {"已确认可用", "confirmed"}:
                add(findings, "ERROR", "AI_CAPABILITY", f"{cid} AI 执行 requires execution_capability_status=已确认可用")
        if completeness == "FULL" and text(data.get("schema_version")) == "3.1.0" and case.get("case_id"):
            for field in ("execution_reason", "required_environment", "execution_capability_status"):
                if not text(case.get(field)).strip():
                    add(findings, "ERROR", "AI_CAPABILITY", f"{cid} missing {field}")
            if not isinstance(case.get("required_tools"), list):
                add(findings, "ERROR", "AI_CAPABILITY", f"{cid} required_tools must be a list")
            if not isinstance(case.get("required_permissions"), list):
                add(findings, "ERROR", "AI_CAPABILITY", f"{cid} required_permissions must be a list")
        steps = case.get("steps")
        if steps:
            indexes = [s.get("index") for s in steps]
            if indexes != list(range(1, len(steps) + 1)):
                add(findings, "ERROR", "STEP_NUMBERING", f"{cid} steps index invalid")
            if any(not text(s.get("action")).strip() or not text(s.get("expected")).strip() for s in steps):
                add(findings, "ERROR", "STEP_EMPTY", f"{cid} empty step content")
        else:
            errors, _, _ = validate_legacy_steps(case.get("测试步骤"), case.get("期待结果"))
            for err in errors:
                code = "STEP_EXPECT_MISMATCH" if "mismatch" in err or "differ" in err else "STEP_NUMBERING"
                if "empty" in err:
                    code = "STEP_EMPTY"
                add(findings, "ERROR", code, f"{cid} {err}")
        # conflict between structured steps and legacy text
        if steps and case.get("测试步骤"):
            from .model import steps_to_columns
            a, e = steps_to_columns(steps)
            if text(case.get("测试步骤")).strip() and text(case.get("测试步骤")).strip() != a:
                add(findings, "ERROR", "FIELD_CONFLICT", f"{cid} steps conflict with 测试步骤")
        if completeness == "FULL":
            basis = set(split_ids(case.get("requirement_ids"))) | exact_ids_in_text(case.get("notes") or case.get("执行备注"))
            linked = False
            for row in data.get("requirement_matrix") or []:
                if cid in split_ids(row.get("关联用例编号") or row.get("case_ids")):
                    linked = True
            if not basis and not linked:
                add(findings, "ERROR", "TRACE", f"{cid} missing trace basis")

    if [i for i, c in Counter(ids).items() if i and c > 1]:
        add(findings, "ERROR", "DUP_ID", "duplicate case ids")
    known = {i for i in ids if i} | {case_id_of(c) for c in data.get("historical_cases") or []}

    clarifications = data.get("clarifications") or []
    qids = []
    for item in clarifications:
        qid = text(item.get("待澄清编号") or item.get("clarification_id"))
        qids.append(qid)
        for col in CLARIFY_COLUMNS:
            if col in item and item.get(col) is None:
                add(findings, "ERROR", "NULL_FIELD", f"{qid} {col} is null")
            if completeness == "FULL" and not text(item.get(col)).strip():
                add(findings, "ERROR", "MISSING_FIELD", f"{qid or 'clarification'} empty {col}")
        if not qid or not text(item.get("问题描述")).strip():
            add(findings, "ERROR", "MISSING_FIELD", "clarification incomplete")
        if text(item.get("问题描述")) in {"（无记录）", "占位"}:
            add(findings, "ERROR", "PLACEHOLDER", f"{qid} placeholder clarification")
    if [i for i, c in Counter(qids).items() if i and c > 1]:
        add(findings, "ERROR", "DUP_ID", "duplicate clarification ids")
    qset = {i for i in qids if i}

    matrix = data.get("requirement_matrix") or []
    reqs = data.get("requirements") or []
    if reqs:
        req_set = {text(r.get("requirement_id") or r.get("需求编号")) for r in reqs}
        matrix_ids = {req_id_of(r) for r in matrix}
        for rid in req_set:
            if rid and rid not in matrix_ids:
                add(findings, "ERROR", "TRACE", f"requirement {rid} missing from matrix")
        for rid in matrix_ids:
            if rid and rid not in req_set:
                add(findings, "ERROR", "TRACE", f"matrix requirement {rid} missing from requirements")
    for row in matrix:
        rid = req_id_of(row)
        state = text(row.get("覆盖状态") or row.get("coverage_status"))
        linked = split_ids(row.get("关联用例编号") or row.get("case_ids"))
        if state and state not in COVER_STATES:
            add(findings, "ERROR", "ENUM", f"{rid} invalid coverage")
        if state == "已覆盖" and not linked:
            add(findings, "ERROR", "TRACE", f"{rid} covered without cases")
        if state in {"部分覆盖", "未覆盖", "不适用"} and not text(row.get("未覆盖原因")).strip():
            add(findings, "ERROR", "TRACE", f"{rid} missing reason")
        if state == "待澄清" and text(row.get("待澄清项编号")) not in qset:
            add(findings, "ERROR", "TRACE", f"{rid} missing clarification")
        for cid in linked:
            if cid not in known:
                add(findings, "ERROR", "BAD_REF", f"{rid} references missing {cid}")

    for rel in data.get("change_relations") or []:
        ctype = text(rel.get("变更类型"))
        old_id = text(rel.get("原用例编号"))
        new_id = text(rel.get("新用例编号"))
        if ctype and ctype not in CHANGE_TYPES:
            add(findings, "ERROR", "ENUM", f"invalid change type {ctype}")
        if old_id and old_id not in known:
            add(findings, "ERROR", "BAD_REF", f"change old id {old_id} missing")
        if ctype == "替代" and old_id == new_id:
            add(findings, "ERROR", "REPLACE", "self-replacement forbidden")
        if new_id and new_id not in known and ctype not in {"废弃", "暂停"}:
            add(findings, "ERROR", "BAD_REF", f"change new id {new_id} missing")
        if ctype == "替代" and old_id:
            old = next((c for c in (data.get("historical_cases") or []) if case_id_of(c) == old_id), None)
            cur = next((c for c in cases if case_id_of(c) == old_id), None)
            if old and cur:
                old_exp = text(old.get("期待结果") or old.get("expected"))
                new_exp = text(cur.get("期待结果") or cur.get("expected"))
                if old_exp and new_exp and old_exp != new_exp:
                    add(findings, "ERROR", "HISTORY_OVERWRITE", f"{old_id} replaced case expected result was rewritten")

    # platform matrix per case
    required_by_case = {}
    for case in cases:
        plats = case.get("applicable_platforms") or (data.get("metadata") or {}).get("platforms") or []
        required_by_case[case_id_of(case)] = set(plats)
    matrix_p = data.get("platform_matrix") or []
    if matrix_p:
        seen = set()
        actual = {}
        for row in matrix_p:
            cid = text(row.get("用例编号") or row.get("case_id"))
            plat = text(row.get("平台") or row.get("platform"))
            key = (cid, plat, text(row.get("设备型号")), text(row.get("轮次")))
            if key in seen:
                add(findings, "ERROR", "PLATFORM", f"duplicate instance {key}")
            seen.add(key)
            actual.setdefault(cid, set()).add(plat)
        for cid, plats in required_by_case.items():
            if plats and plats - actual.get(cid, set()):
                add(findings, "ERROR", "PLATFORM", f"{cid} missing platforms {sorted(plats - actual.get(cid, set()))}")
        claimed = text((data.get("stats") or {}).get("整体结论"))
        if claimed == "通过":
            bad = [r for r in matrix_p if text(r.get("执行结果")) in {"失败", "阻塞", "未执行", ""}]
            if bad:
                add(findings, "ERROR", "PLATFORM", "overall pass forbidden")

    declared = data.get("stats") or {}
    computed = compute_coverage(data)
    if declared:
        if "计划执行实例数" in declared and (data.get("platform_matrix") or []):
            try:
                if int(declared["计划执行实例数"]) != len(data.get("platform_matrix") or []):
                    add(findings, "ERROR", "STATS", "计划执行实例数 mismatch")
            except (TypeError, ValueError):
                add(findings, "ERROR", "STATS", "计划执行实例数 invalid")
        if "用例总数" in declared:
            try:
                if int(declared["用例总数"]) != len(cases):
                    add(findings, "ERROR", "STATS", "用例总数 mismatch")
            except (TypeError, ValueError):
                add(findings, "ERROR", "STATS", "用例总数 invalid")
        for key in ("需求总数", "已确认适用需求数", "已完整覆盖需求数", "部分覆盖需求数", "未覆盖需求数", "待澄清需求数", "不适用需求数"):
            if key in declared:
                try:
                    if int(declared[key]) != int(computed[key]):
                        add(findings, "ERROR", "STATS", f"{key} mismatch")
                except (TypeError, ValueError):
                    add(findings, "ERROR", "STATS", f"{key} invalid")
        for key in ("需求设计覆盖率", "可执行需求覆盖率", "高风险需求完整覆盖率"):
            if key in declared:
                expected = computed[key]
                got, err = parse_percent(declared[key])
                if expected == "N/A":
                    if text(declared[key]) not in {"N/A", "NA"}:
                        add(findings, "ERROR", "STATS", f"{key} must be N/A")
                elif err:
                    add(findings, "ERROR", "STATS", f"{key} invalid percent")
                elif abs(got - float(expected)) > 0.001:
                    add(findings, "ERROR", "STATS", f"{key} mismatch")

    dids = []
    for item in data.get("dev_checks") or []:
        did = text(item.get("自查编号") or item.get("dev_check_id"))
        dids.append(did)
        if not did:
            add(findings, "ERROR", "MISSING_FIELD", "dev check missing id")
        for col in DEV_COLUMNS:
            if col in item and item.get(col) is None:
                add(findings, "ERROR", "NULL_FIELD", f"dev check {col} is null")
            if completeness == "FULL" and col in item and col not in {"备注", "关联用例编号"} and not text(item.get(col)).strip():
                add(findings, "ERROR", "MISSING_FIELD", f"{did} empty {col}")
        if text(item.get("自查项")) in {"（无记录）", "占位"}:
            add(findings, "ERROR", "PLACEHOLDER", f"{did} placeholder dev check")
    if [i for i, c in Counter(dids).items() if i and c > 1]:
        add(findings, "ERROR", "DUP_ID", "duplicate dev check ids")

    for key in ("decision_tables", "permission_matrices", "promotion_matrices", "state_transitions", "tenant_rules"):
        rows = data.get(key)
        if rows is None:
            continue
        if not isinstance(rows, list):
            add(findings, "ERROR", "SCHEMA", f"{key} must be a list")
            continue
        for row in rows:
            if not isinstance(row, dict) or not text(row.get("id")):
                add(findings, "ERROR", "SCHEMA", f"{key} item missing id")
