from __future__ import annotations

from collections import Counter, defaultdict

from .constants import (
    CHANGE_TYPES,
    CLARIFY_COLUMNS,
    COVER_STATES,
    DEV_COLUMNS,
    PRIORITIES,
    READINESS,
    SECRET_MARKERS,
    SUPPORTED_DESIGN_SCHEMA,
    VAGUE_EXPECTED,
)
from .model import (
    CASE_ID_RE,
    case_id_of,
    exact_ids_in_text,
    get_current_baseline,
    parse_percent,
    ratio_or_na,
    req_id_of,
    split_ids,
    text,
)
from .schema import validate_schema


def add(findings, level, code, message, deterministic=True):
    findings.append({"level": level, "code": code, "message": message, "deterministic": deterministic})


def _blob(value):
    return text(value).lower()


def compute_coverage(asset):
    requirements = asset.get("requirements") or []
    matrix = asset.get("requirement_matrix") or []
    req_ids = [text(r.get("requirement_id") or r.get("需求编号")) for r in requirements] if requirements else [req_id_of(r) for r in matrix]
    req_ids = [r for r in req_ids if r]
    by_id = {req_id_of(r): r for r in matrix if req_id_of(r)}
    n = len(set(req_ids)) if req_ids else len(by_id)
    states = Counter(text(by_id[r].get("覆盖状态") or by_id[r].get("coverage_status")) for r in by_id if r in set(req_ids) or not req_ids)
    # Count only requirements present in the baseline list when it exists.
    scoped = [by_id[r] for r in set(req_ids) if r in by_id] if req_ids else list(by_id.values())
    states = Counter(text(r.get("覆盖状态") or r.get("coverage_status")) for r in scoped)
    n_na = states.get("不适用", 0)
    n_clarify = states.get("待澄清", 0)
    n_full = 0
    n_partial = states.get("部分覆盖", 0)
    n_uncovered = states.get("未覆盖", 0)
    baseline_ids = {case_id_of(c) for c in get_current_baseline(asset)}
    cases = {case_id_of(c): c for c in asset.get("cases") or []}
    executable_full = 0
    high_app = 0
    high_full = 0
    readiness = Counter()
    for case in get_current_baseline(asset):
        readiness[text((case.get("execution") or {}).get("readiness") or "")] += 1
    for row in scoped:
        state = text(row.get("覆盖状态") or row.get("coverage_status"))
        risk = text(row.get("风险等级") or row.get("risk_level"))
        linked = [cid for cid in split_ids(row.get("关联用例编号") or row.get("case_ids")) if cid in baseline_ids]
        if state == "已覆盖" and linked:
            n_full += 1
        elif state == "已覆盖" and not linked:
            n_uncovered += 1
        if state in {"不适用", "待澄清"}:
            continue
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
            ready = text((case.get("execution") or {}).get("readiness"))
            if design in {"待澄清", "环境依赖", "观察项", "研发自查", "不适用", "部分可执行"} or ready in {"DEV_CHECK", "NEEDS_CLARIFICATION"}:
                ok = False
        if ok:
            executable_full += 1
    n_app = n - n_na - n_clarify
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
        "自动化准备分布": dict(readiness),
    }


def _cycle(graph):
    seen, stack = set(), set()

    def dfs(node):
        if node in stack:
            return True
        if node in seen:
            return False
        seen.add(node)
        stack.add(node)
        for nxt in graph.get(node, []):
            if dfs(nxt):
                return True
        stack.remove(node)
        return False

    return any(dfs(n) for n in list(graph))


def validate_design_asset(data, findings, completeness="FULL"):
    if data is None:
        add(findings, "ERROR", "EMPTY_DATA", "no delivery data")
        return
    if not isinstance(data, dict) or not data:
        add(findings, "ERROR", "SCHEMA", "empty object is not a valid asset")
        return
    version = text(data.get("schema_version"))
    if completeness == "FULL":
        if version not in SUPPORTED_DESIGN_SCHEMA:
            add(findings, "ERROR", "SCHEMA", f"unsupported or missing schema_version: {version}")
            return
        for err in validate_schema(data, kind="design"):
            add(findings, "ERROR", "SCHEMA", err)
        meta = data.get("metadata")
        if not isinstance(meta, dict) or not text(meta.get("project_id")):
            add(findings, "ERROR", "SCHEMA", "metadata.project_id required")
        if not isinstance((meta or {}).get("asset_revision"), int) or (meta or {}).get("asset_revision") < 1:
            add(findings, "ERROR", "SCHEMA", "metadata.asset_revision must be positive integer")
        if not isinstance(data.get("cases"), list) or not data.get("cases"):
            add(findings, "ERROR", "EMPTY_CASES", "empty case list")
            return
        if not isinstance(data.get("requirements"), list) or not data.get("requirements"):
            add(findings, "ERROR", "TRACE", "formal asset requires an independent requirements list")
        if not isinstance(data.get("requirement_matrix"), list) or not data.get("requirement_matrix"):
            add(findings, "ERROR", "TRACE", "formal asset requires a requirement matrix")

    cases = data.get("cases") or []
    ids = []
    for idx, case in enumerate(cases, start=1):
        if not isinstance(case, dict):
            add(findings, "ERROR", "SCHEMA", f"case #{idx} is not object")
            continue
        cid = case_id_of(case)
        ids.append(cid)
        if not cid or not CASE_ID_RE.match(cid):
            add(findings, "ERROR", "BAD_ID", f"invalid case_id {cid or idx}")
        for field in ("module", "title", "priority"):
            zh = {"module": "所属模块", "title": "用例标题", "priority": "优先级"}[field]
            if not text(case.get(field) or case.get(zh)).strip():
                add(findings, "ERROR", "MISSING_FIELD", f"{cid or idx} empty {field}")
        pri = text(case.get("priority") or case.get("优先级"))
        if pri and pri not in PRIORITIES:
            add(findings, "ERROR", "ENUM", f"{cid} invalid priority")
        execution = case.get("execution") or {}
        ready = text(execution.get("readiness"))
        if completeness == "FULL" and ready not in READINESS:
            add(findings, "ERROR", "READINESS", f"{cid} invalid readiness")
        if ready == "MANUAL_ONLY" and not text(execution.get("reason") or case.get("execution_reason")).strip():
            add(findings, "ERROR", "MANUAL_REASON", f"{cid} MANUAL_ONLY requires reason")
        steps = case.get("steps")
        if completeness == "FULL" and (not isinstance(steps, list) or not steps):
            add(findings, "ERROR", "STEP_EMPTY", f"{cid} requires at least one executable step")
            steps = steps if isinstance(steps, list) else []
        steps = steps or []
        indexes = []
        for step in steps:
            if not isinstance(step, dict):
                add(findings, "ERROR", "STEP_NUMBERING", f"{cid} step is not an object")
                continue
            idx = step.get("index")
            if not isinstance(idx, int) or isinstance(idx, bool) or idx < 1:
                add(findings, "ERROR", "STEP_NUMBERING", f"{cid} step index invalid")
            indexes.append(idx)
            if not text(step.get("action")).strip() or not text(step.get("expected")).strip():
                add(findings, "ERROR", "STEP_EMPTY", f"{cid} empty step content")
            for assertion in step.get("assertions") or []:
                if not isinstance(assertion, dict) or not text(assertion.get("type")) or "value" not in assertion:
                    add(findings, "ERROR", "ASSERTION", f"{cid} assertion structure invalid")
        if steps and indexes != list(range(1, len(steps) + 1)):
            add(findings, "ERROR", "STEP_NUMBERING", f"{cid} steps index invalid")
        for step in steps:
            if not isinstance(step, dict):
                continue
            expected = text(step.get("expected"))
            if any(v in expected for v in VAGUE_EXPECTED) and len(expected) <= 8:
                add(findings, "WARNING", "VAGUE_EXPECTED", f"{cid} vague expected result", deterministic=False)
        secret_blob = _blob(case.get("test_data")) + _blob(case.get("preconditions"))
        if any(m in secret_blob for m in SECRET_MARKERS):
            add(findings, "ERROR", "SECRET", f"{cid} test data must not store real credentials")
        if completeness == "FULL":
            basis = set(split_ids(case.get("requirement_ids")))
            linked = any(cid in split_ids(row.get("关联用例编号") or row.get("case_ids")) for row in data.get("requirement_matrix") or [])
            notes = text(case.get("notes") or case.get("执行备注"))
            if not basis:
                add(findings, "ERROR", "TRACE", f"{cid} missing requirement_ids")
            req_set = {text(r.get("requirement_id")) for r in data.get("requirements") or []}
            for rid in basis:
                if rid not in req_set:
                    add(findings, "ERROR", "BAD_REF", f"{cid} references missing requirement {rid}")
            matrix_links = set()
            for row in data.get("requirement_matrix") or []:
                if cid in split_ids(row.get("关联用例编号") or row.get("case_ids")):
                    matrix_links.add(req_id_of(row))
            if basis and matrix_links and basis != matrix_links and not basis.issubset(matrix_links | basis):
                pass
            if matrix_links - basis:
                add(findings, "ERROR", "TRACE", f"{cid} matrix links {sorted(matrix_links - basis)} missing from requirement_ids")
            if basis - matrix_links and matrix_links:
                add(findings, "ERROR", "TRACE", f"{cid} requirement_ids {sorted(basis - matrix_links)} missing from matrix links")
            if not basis and not linked and any(k in notes for k in ("风险", "专项", "REQ")):
                add(findings, "ERROR", "TRACE", f"{cid} keyword notes cannot replace requirement tracing")

    if [i for i, c in Counter(ids).items() if i and c > 1]:
        add(findings, "ERROR", "DUP_ID", "duplicate case ids")
    known = {i for i in ids if i} | {case_id_of(c) for c in data.get("historical_cases") or []}
    inactive = set()
    baseline = {case_id_of(c) for c in get_current_baseline(data)}
    inactive = known - baseline

    graph = defaultdict(list)
    for case in cases:
        cid = case_id_of(case)
        for dep in split_ids(case.get("depends_on")):
            if dep == cid:
                add(findings, "ERROR", "DEPENDS", f"{cid} cannot depend on itself")
            if dep not in known:
                add(findings, "ERROR", "DEPENDS", f"{cid} depends on missing {dep}")
            elif dep in inactive:
                add(findings, "WARNING", "DEPENDS", f"{cid} depends on inactive {dep}")
            graph[cid].append(dep)
    if _cycle(graph):
        add(findings, "ERROR", "DEPENDS", "cyclic depends_on")

    reqs = data.get("requirements") or []
    req_ids = [text(r.get("requirement_id")) for r in reqs]
    if [i for i, c in Counter(req_ids).items() if i and c > 1]:
        add(findings, "ERROR", "DUP_ID", "duplicate requirement ids")
    matrix = data.get("requirement_matrix") or []
    matrix_ids = [req_id_of(r) for r in matrix if req_id_of(r)]
    if [i for i, c in Counter(matrix_ids).items() if i and c > 1]:
        add(findings, "ERROR", "DUP_ID", "duplicate matrix requirement ids")
    if reqs:
        req_set = set(req_ids)
        matrix_ids = {req_id_of(r) for r in matrix}
        for rid in req_set:
            if rid and rid not in matrix_ids:
                add(findings, "ERROR", "TRACE", f"requirement {rid} missing from matrix")
        for rid in matrix_ids:
            if rid and rid not in req_set:
                add(findings, "ERROR", "TRACE", f"matrix requirement {rid} missing from requirements")
    qset = {text(i.get("待澄清编号") or i.get("clarification_id")) for i in data.get("clarifications") or []}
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

    replace_graph = defaultdict(list)
    for rel in data.get("change_relations") or []:
        ctype = text(rel.get("变更类型") or rel.get("change_type"))
        old_id = text(rel.get("原用例编号") or rel.get("old_case_id"))
        new_id = text(rel.get("新用例编号") or rel.get("new_case_id"))
        if ctype and ctype not in CHANGE_TYPES:
            add(findings, "ERROR", "ENUM", f"invalid change type {ctype}")
        if old_id and old_id not in known:
            add(findings, "ERROR", "BAD_REF", f"change old id {old_id} missing")
        if ctype == "替代" and old_id and old_id == new_id:
            add(findings, "ERROR", "REPLACE", "self-replacement forbidden")
        if new_id and new_id not in known and ctype not in {"废弃", "暂停"}:
            add(findings, "ERROR", "BAD_REF", f"change new id {new_id} missing")
        if ctype == "替代" and old_id and new_id:
            replace_graph[old_id].append(new_id)
    if _cycle(replace_graph):
        add(findings, "ERROR", "REPLACE", "cyclic replacement forbidden")

    for item in data.get("clarifications") or []:
        qid = text(item.get("待澄清编号") or item.get("clarification_id"))
        for col in CLARIFY_COLUMNS:
            if completeness == "FULL" and not text(item.get(col)).strip():
                add(findings, "ERROR", "MISSING_FIELD", f"{qid or 'clarification'} empty {col}")
    for item in data.get("dev_checks") or []:
        did = text(item.get("自查编号") or item.get("dev_check_id"))
        for col in DEV_COLUMNS:
            if completeness == "FULL" and col not in {"备注", "关联用例编号"} and not text(item.get(col)).strip():
                add(findings, "ERROR", "MISSING_FIELD", f"{did or 'dev'} empty {col}")

    for table in data.get("decision_tables") or []:
        if not text(table.get("id")) or not table.get("conditions") or not table.get("rows"):
            add(findings, "ERROR", "RULE", "decision table needs id, conditions, and rows")
        for row in table.get("rows") or []:
            if "when" not in row or "then" not in row:
                add(findings, "ERROR", "RULE", f"{table.get('id')} row missing when/then")
    for matrix_p in data.get("permission_matrices") or []:
        if not text(matrix_p.get("id")) or not matrix_p.get("roles") or not matrix_p.get("rules"):
            add(findings, "ERROR", "RULE", "permission matrix needs id, roles, and rules")
    for promo in data.get("promotion_matrices") or []:
        if not text(promo.get("id")) or not promo.get("combinations"):
            add(findings, "ERROR", "RULE", "promotion matrix needs id and combinations")
    for st in data.get("state_transitions") or []:
        if not text(st.get("id")) or not text(st.get("from")) or not text(st.get("to")) or not text(st.get("event")):
            add(findings, "ERROR", "RULE", "state transition needs id, from, event, to")
        if text(st.get("from")) == text(st.get("to")) and not st.get("allow_self"):
            add(findings, "WARNING", "RULE", f"{st.get('id')} self transition")

    declared = data.get("stats") or {}
    computed = compute_coverage(data)
    if declared:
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
