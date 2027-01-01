#!/usr/bin/env python3
"""Read-only, offline validator for test-case deliveries."""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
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
PRIORITIES = {"P0", "P1", "P2", "P3"}
EXEC_MODES = {"AI 执行", "人工执行"}
RESULTS = {"未执行", "通过", "失败", "阻塞"}
COVER_STATES = {"已覆盖", "部分覆盖", "未覆盖", "待澄清", "不适用"}
CHANGE_TYPES = {"新增", "修改", "复用", "替代", "废弃", "暂停", "恢复", "缺陷回归"}
VAGUE = ["正常显示", "运行正常", "符合预期", "无异常", "成功即可", "页面正确", "显示正常"]
STEP_RE = re.compile(r"(?m)^\s*(\d+)\s*[\.、\)]\s*")
ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*-\d+$")
DEFAULT_SHEETS = ["测试用例", "统计", "待澄清清单", "研发单测与代码自查项"]


def add(findings, level, code, message, deterministic=True):
    findings.append(
        {
            "level": level,
            "code": code,
            "message": message,
            "deterministic": deterministic,
        }
    )


def numbered_items(text: str):
    if text is None:
        return []
    raw = str(text).replace("\r\n", "\n").strip()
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


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_csv(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
        return {"cases": rows, "columns": reader.fieldnames or []}


def load_xlsx(path: Path, findings):
    try:
        import openpyxl  # optional dependency
    except ImportError:
        add(
            findings,
            "ERROR",
            "XLSX_DEPENDENCY",
            "XLSX support requires optional dependency openpyxl, which is not installed. Install it yourself if needed; this script will not install packages.",
        )
        return None
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        sheets = {name: wb[name] for name in wb.sheetnames}
        missing = [name for name in DEFAULT_SHEETS if name not in sheets]
        if missing:
            add(findings, "ERROR", "MISSING_SHEET", f"missing worksheets: {missing}")
        payload = {"cases": [], "columns": []}
        if "测试用例" in sheets:
            rows = list(sheets["测试用例"].iter_rows(values_only=True))
            if not rows:
                add(findings, "ERROR", "EMPTY_SHEET", "测试用例 sheet is empty")
            else:
                headers = [str(c).strip() if c is not None else "" for c in rows[0]]
                payload["columns"] = headers
                for row in rows[1:]:
                    if row is None or all(c is None or str(c).strip() == "" for c in row):
                        continue
                    item = {}
                    for i, col in enumerate(headers):
                        item[col] = "" if i >= len(row) or row[i] is None else str(row[i])
                    payload["cases"].append(item)
        return payload
    finally:
        wb.close()


def load_delivery(path: Path, findings):
    suffix = path.suffix.lower()
    if suffix == ".json":
        data = load_json(path)
        if isinstance(data, list):
            return {"cases": data, "columns": MAIN_COLUMNS}
        return data
    if suffix == ".csv":
        return load_csv(path)
    if suffix in {".xlsx", ".xlsm"}:
        return load_xlsx(path, findings)
    add(findings, "ERROR", "UNSUPPORTED_FORMAT", f"unsupported format: {suffix}")
    return None


def as_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    text = str(value).strip()
    if not text:
        return []
    return [part.strip() for part in re.split(r"[,，;；\s]+", text) if part.strip()]


def validate_cases(data, findings):
    if data is None:
        return
    cases = data.get("cases")
    if not isinstance(cases, list):
        add(findings, "ERROR", "SCHEMA", "cases must be a list")
        return
    columns = data.get("columns") or (list(cases[0].keys()) if cases else MAIN_COLUMNS)
    if columns[:11] != MAIN_COLUMNS:
        add(findings, "ERROR", "COLUMNS", f"main columns/order mismatch: {columns[:11]}")

    ids = []
    modules = defaultdict(list)
    blank_rows = 0
    for idx, case in enumerate(cases, start=1):
        if not isinstance(case, dict):
            add(findings, "ERROR", "SCHEMA", f"case #{idx} is not an object")
            continue
        if all(not str(case.get(col, "")).strip() for col in MAIN_COLUMNS):
            blank_rows += 1
            continue
        for col in MAIN_COLUMNS:
            if col not in case:
                add(findings, "ERROR", "MISSING_FIELD", f"case #{idx} missing field {col}")
        cid = str(case.get("用例编号", "")).strip()
        ids.append(cid)
        if not cid:
            add(findings, "ERROR", "MISSING_FIELD", f"case #{idx} empty 用例编号")
        elif not ID_RE.match(cid):
            add(findings, "WARNING", "ID_FORMAT", f"{cid} does not match PREFIX-NUMBER format")
        for required in ("所属模块", "用例标题", "优先级", "前置条件", "测试步骤", "执行方式", "期待结果", "测试结果", "归属专项"):
            if not str(case.get(required, "")).strip():
                add(findings, "ERROR", "MISSING_FIELD", f"{cid or idx} empty {required}")
        pri = str(case.get("优先级", "")).strip()
        if pri and pri not in PRIORITIES:
            add(findings, "ERROR", "ENUM", f"{cid} invalid 优先级 {pri}")
        mode = str(case.get("执行方式", "")).strip()
        if mode and mode not in EXEC_MODES:
            add(findings, "ERROR", "ENUM", f"{cid} invalid 执行方式 {mode}")
        result = str(case.get("测试结果", "")).strip()
        if result and result not in RESULTS:
            add(findings, "ERROR", "ENUM", f"{cid} invalid 测试结果 {result}")
        pre = str(case.get("前置条件", ""))
        note = str(case.get("执行备注", ""))
        hist_ids_preview = {str(c.get("用例编号", "")).strip() for c in (data.get("historical_cases") or [])}
        if mode == "人工执行" and cid not in hist_ids_preview and not re.search(r"人工|真机|硬件|主观|第三方|无自动化|原因", pre + note):
            add(findings, "ERROR", "MANUAL_REASON", f"{cid} 人工执行 missing reason in 前置条件/执行备注")
        steps = numbered_items(case.get("测试步骤", ""))
        expects = numbered_items(case.get("期待结果", ""))
        if not steps or steps[0][0] == "?":
            add(findings, "ERROR", "STEP_NUMBERING", f"{cid} 测试步骤 is not numbered")
        if not expects or expects[0][0] == "?":
            add(findings, "ERROR", "STEP_NUMBERING", f"{cid} 期待结果 is not numbered")
        if steps and expects and steps[0][0] != "?" and expects[0][0] != "?":
            if len(steps) != len(expects):
                add(findings, "ERROR", "STEP_EXPECT_MISMATCH", f"{cid} steps={len(steps)} expects={len(expects)}")
            if [s[0] for s in steps] != [e[0] for e in expects]:
                add(findings, "ERROR", "STEP_EXPECT_MISMATCH", f"{cid} step/expect numbers differ")
        expect_text = str(case.get("期待结果", ""))
        for phrase in VAGUE:
            if phrase in expect_text:
                add(findings, "WARNING", "VAGUE_EXPECT", f"{cid} vague expected result contains '{phrase}'", deterministic=False)
        modules[str(case.get("所属模块", "")).strip()].append(pri)

    if blank_rows:
        add(findings, "WARNING", "BLANK_ROW", f"{blank_rows} blank rows")
    dup_ids = [i for i, c in Counter(ids).items() if i and c > 1]
    if dup_ids:
        add(findings, "ERROR", "DUP_ID", f"duplicate case ids: {dup_ids}")

    titles = [str(c.get("用例标题", "")).strip() for c in cases if isinstance(c, dict)]
    dup_titles = [t for t, n in Counter(titles).items() if t and n > 1]
    if dup_titles:
        add(findings, "WARNING", "DUP_TITLE", f"duplicate titles: {dup_titles}", deterministic=False)

    total = len([i for i in ids if i])
    p0 = sum(1 for c in cases if isinstance(c, dict) and str(c.get("优先级", "")).strip() == "P0")
    if total and p0 / total > 0.30:
        add(findings, "WARNING", "P0_RATIO", f"suite P0 ratio {p0}/{total} exceeds 30% review signal")
    for module, pris in modules.items():
        if not pris:
            continue
        ratio = pris.count("P0") / len(pris)
        if ratio > 0.50:
            add(findings, "WARNING", "P0_RATIO", f"module {module} P0 ratio {pris.count('P0')}/{len(pris)} exceeds 50% review signal")

    case_ids = set(i for i in ids if i)
    clarifications = data.get("clarifications") or []
    clarify_ids = set()
    for item in clarifications:
        qid = str(item.get("待澄清编号", "")).strip()
        if qid:
            clarify_ids.add(qid)
        for ref in as_list(item.get("关联用例编号")):
            if ref not in case_ids:
                add(findings, "ERROR", "BAD_REF", f"clarification {qid} references missing case {ref}")

    matrix = data.get("requirement_matrix") or []
    req_ids = []
    for row in matrix:
        rid = str(row.get("需求编号", "")).strip()
        req_ids.append(rid)
        state = str(row.get("覆盖状态", "")).strip()
        if state and state not in COVER_STATES:
            add(findings, "ERROR", "ENUM", f"{rid} invalid 覆盖状态 {state}")
        if state == "不适用" and not str(row.get("未覆盖原因", "")).strip():
            add(findings, "ERROR", "NA_REASON", f"{rid} 不适用 missing 未覆盖原因")
        for ref in as_list(row.get("关联用例编号")):
            if ref not in case_ids:
                add(findings, "ERROR", "BAD_REF", f"requirement {rid} references missing case {ref}")
        qid = str(row.get("待澄清项编号", "")).strip()
        if qid and clarify_ids and qid not in clarify_ids:
            add(findings, "ERROR", "BAD_REF", f"requirement {rid} references missing clarification {qid}")
        for case in cases:
            note = str(case.get("执行备注", ""))
            if rid and rid in note and str(case.get("用例编号")) not in as_list(row.get("关联用例编号")):
                add(findings, "INFO", "TRACE_HINT", f"{case.get('用例编号')} mentions {rid} but matrix does not link it", deterministic=False)
    if matrix:
        dup_req = [i for i, c in Counter(req_ids).items() if i and c > 1]
        if dup_req:
            add(findings, "ERROR", "DUP_ID", f"duplicate requirement ids: {dup_req}")

    for case in cases:
        note = str(case.get("执行备注", ""))
        for qid in re.findall(r"Q-\d+", note):
            if clarify_ids and qid not in clarify_ids:
                add(findings, "ERROR", "BAD_REF", f"{case.get('用例编号')} references missing clarification {qid}")

    changes = data.get("change_relations") or []
    for row in changes:
        ctype = str(row.get("变更类型", "")).strip()
        if ctype and ctype not in CHANGE_TYPES:
            add(findings, "ERROR", "ENUM", f"invalid 变更类型 {ctype}")
        old_id = str(row.get("原用例编号", "")).strip()
        new_id = str(row.get("新用例编号", "")).strip()
        if old_id and old_id not in case_ids and not data.get("historical_cases"):
            add(findings, "WARNING", "HIST_REF", f"change relation old id {old_id} not in current cases")
        if new_id and new_id not in case_ids:
            add(findings, "ERROR", "BAD_REF", f"change relation new id {new_id} missing")
        if ctype == "替代" and old_id and new_id and old_id == new_id:
            add(findings, "ERROR", "REPLACE", "replacement must use a new case id")

    historical = data.get("historical_cases") or []
    hist_ids = {str(c.get("用例编号", "")).strip() for c in historical}
    for hid in hist_ids:
        current = next((c for c in cases if str(c.get("用例编号", "")).strip() == hid), None)
        old = next((c for c in historical if str(c.get("用例编号", "")).strip() == hid), None)
        if current and old:
            if str(old.get("测试结果", "")).strip() in {"通过", "失败", "阻塞"} and str(current.get("测试结果", "")).strip() != str(old.get("测试结果", "")).strip():
                add(findings, "ERROR", "HISTORY_OVERWRITE", f"{hid} historical result was overwritten")
            if str(old.get("期待结果", "")).strip() != str(current.get("期待结果", "")).strip() and any(
                str(r.get("原用例编号")) == hid and str(r.get("变更类型")) == "替代" for r in changes
            ):
                add(findings, "ERROR", "HISTORY_OVERWRITE", f"{hid} replaced case expected result was rewritten instead of superseded")

    platform_matrix = data.get("platform_matrix") or []
    if platform_matrix:
        for row in platform_matrix:
            cid = str(row.get("用例编号", "")).strip()
            if cid and cid not in case_ids:
                add(findings, "ERROR", "BAD_REF", f"platform matrix references missing case {cid}")
            result = str(row.get("执行结果", "")).strip()
            if result and result not in RESULTS:
                add(findings, "ERROR", "ENUM", f"platform matrix invalid 执行结果 {result}")
        stats = data.get("stats") or {}
        declared_cases = stats.get("测试用例数")
        declared_instances = stats.get("计划执行实例数")
        if declared_cases is not None and int(declared_cases) != len(case_ids):
            add(findings, "ERROR", "STATS", f"测试用例数 {declared_cases} != actual {len(case_ids)}")
        if declared_instances is not None and int(declared_instances) != len(platform_matrix):
            add(findings, "ERROR", "STATS", f"计划执行实例数 {declared_instances} != matrix rows {len(platform_matrix)}")
        if declared_cases is not None and declared_instances is not None and int(declared_instances) < int(declared_cases):
            add(findings, "WARNING", "PLATFORM_COUNT", "planned execution instances fewer than case count")

    stats = data.get("stats") or {}
    if stats:
        actual_total = len(case_ids)
        if "用例总数" in stats and int(stats["用例总数"]) != actual_total:
            add(findings, "ERROR", "STATS", f"用例总数 {stats['用例总数']} != actual {actual_total}")
        if "P0条数" in stats and int(stats["P0条数"]) != p0:
            add(findings, "ERROR", "STATS", f"P0条数 {stats['P0条数']} != actual {p0}")
        if matrix:
            n = len({str(r.get("需求编号", "")).strip() for r in matrix if str(r.get("需求编号", "")).strip()})
            states = Counter(str(r.get("覆盖状态", "")).strip() for r in matrix)
            mapping = {
                "需求总数": n,
                "不适用需求数": states.get("不适用", 0),
                "待澄清需求数": states.get("待澄清", 0),
                "已完整覆盖需求数": states.get("已覆盖", 0),
                "部分覆盖需求数": states.get("部分覆盖", 0),
                "未覆盖需求数": states.get("未覆盖", 0),
            }
            mapping["已确认适用需求数"] = mapping["需求总数"] - mapping["不适用需求数"] - mapping["待澄清需求数"]
            for key, value in mapping.items():
                if key in stats and int(stats[key]) != value:
                    add(findings, "ERROR", "STATS", f"{key} {stats[key]} != actual {value}")
            n_app = mapping["已确认适用需求数"]
            if "需求设计覆盖率" in stats and n_app:
                expected = mapping["已完整覆盖需求数"] / n_app
                got = stats["需求设计覆盖率"]
                got_v = float(str(got).rstrip("%"))
                if got_v > 1:
                    got_v = got_v / 100.0
                if abs(got_v - expected) > 0.001:
                    add(findings, "ERROR", "STATS", f"需求设计覆盖率 {got} != actual {expected:.4f}")
            if n_app == 0 and str(stats.get("需求设计覆盖率", "")).strip() in {"100%", "1", "1.0"}:
                add(findings, "ERROR", "STATS", "coverage rate cannot be 100% when applicable requirements = 0")

    new_cases = [c for c in cases if str(c.get("测试结果", "")).strip() == "未执行"]
    if data.get("task_mode") in {"全量设计", "增量设计", "冒烟测试", "专项测试", "覆盖补充"}:
        for case in cases:
            cid = str(case.get("用例编号", "")).strip()
            if cid in hist_ids:
                continue
            if str(case.get("测试结果", "")).strip() != "未执行":
                add(findings, "ERROR", "NEW_RESULT", f"new case {cid} 测试结果 must be 未执行")

    if data.get("max_new_cases") is not None:
        new_count = len([c for c in cases if str(c.get("用例编号", "")).strip() not in hist_ids])
        if new_count > int(data["max_new_cases"]):
            add(findings, "ERROR", "COUNT_LIMIT", f"new cases {new_count} exceed limit {data['max_new_cases']}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate a test-case delivery file.")
    parser.add_argument("path", help="JSON, CSV, or XLSX delivery")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    findings = []
    path = Path(args.path)
    if not path.exists():
        add(findings, "ERROR", "MISSING_FILE", f"{path} not found")
        data = None
    else:
        try:
            data = load_delivery(path, findings)
        except json.JSONDecodeError as exc:
            add(findings, "ERROR", "INVALID_JSON", str(exc))
            data = None
        except Exception as exc:  # keep validator robust and read-only
            add(findings, "ERROR", "READ_FAILED", str(exc))
            data = None
        validate_cases(data, findings)

    errors = [f for f in findings if f["level"] == "ERROR"]
    warnings = [f for f in findings if f["level"] == "WARNING"]
    infos = [f for f in findings if f["level"] in {"INFO", "SUGGESTION"}]
    report = {
        "ok": not errors,
        "errors": len(errors),
        "warnings": len(warnings),
        "infos": len(infos),
        "findings": findings,
    }
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"validate_cases: {path}")
        if not findings:
            print("OK: no findings")
        for item in findings:
            kind = "deterministic" if item["deterministic"] else "semantic-review"
            print(f"{item['level']}: {item['code']}: {item['message']} [{kind}]")
        print(f"summary: errors={len(errors)} warnings={len(warnings)} infos={len(infos)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
