#!/usr/bin/env python3
"""Read-only validator for the coverage framework and repository references."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK = ROOT / "references" / "coverage-framework.json"
REQUIRED_ROLES = {"R1", "R2", "R3", "R4", "R5"}
DOC_GLOBS = ["SKILL.md", "README.md", "skill.yaml", "agents/openai.yaml"]


class DuplicateKeyError(ValueError):
    pass


def no_duplicate_pairs(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise DuplicateKeyError(f"duplicate JSON key: {key}")
        seen[key] = value
    return seen


def load_json(path: Path):
    text = path.read_text(encoding="utf-8")
    return json.loads(text, object_pairs_hook=no_duplicate_pairs)


def add(findings, level, code, message):
    findings.append({"level": level, "code": code, "message": message})


def iter_repo_files():
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel.startswith(".git/") or "/.git/" in rel:
            continue
        yield path, rel


def check_relative_refs(findings):
    pattern = re.compile(r"(?:(?:references|scripts|evals|agents|schemas)/[A-Za-z0-9_./-]+)")
    for path, rel in iter_repo_files():
        if path.suffix.lower() not in {".md", ".json", ".yaml", ".yml", ".py", ".txt"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            add(findings, "WARNING", "NON_UTF8", f"{rel} is not valid UTF-8")
            continue
        for match in pattern.findall(text):
            target = match.rstrip(".,;:)`'\"")
            if target.endswith("/"):
                candidate = ROOT / target
                if not candidate.exists():
                    add(findings, "ERROR", "MISSING_REF", f"{rel} references missing path {target}")
                continue
            candidate = ROOT / target
            if not candidate.exists():
                add(findings, "ERROR", "MISSING_REF", f"{rel} references missing path {target}")


def declared_counts(text: str):
    cats = re.findall(r"(\d+)\s*个一级分类", text)
    topics = re.findall(r"(\d+)\s*个二级主题", text)
    cps = re.findall(r"(\d+)\s*个三级检查点", text)
    combo = re.findall(r"(\d+)\s*/\s*(\d+)\s*/\s*(\d+)", text)
    return cats, topics, cps, combo


def validate_framework(findings):
    if not FRAMEWORK.exists():
        add(findings, "ERROR", "MISSING_FRAMEWORK", "references/coverage-framework.json not found")
        return None
    try:
        data = load_json(FRAMEWORK)
    except DuplicateKeyError as exc:
        add(findings, "ERROR", "DUP_JSON_KEY", str(exc))
        return None
    except json.JSONDecodeError as exc:
        add(findings, "ERROR", "INVALID_JSON", str(exc))
        return None

    if not isinstance(data, dict):
        add(findings, "ERROR", "SCHEMA", "framework root must be an object")
        return None

    for key in ("schema_version", "roles", "categories", "counts"):
        if key not in data:
            add(findings, "ERROR", "SCHEMA", f"missing root key {key}")

    roles = data.get("roles") or []
    role_ids = []
    mapped_cats = []
    if not isinstance(roles, list) or len(roles) != 5:
        add(findings, "ERROR", "ROLES", "roles must contain exactly 5 entries")
    else:
        for role in roles:
            if not isinstance(role, dict) or "id" not in role or "name" not in role:
                add(findings, "ERROR", "ROLES", "each role needs id and name")
                continue
            role_ids.append(role["id"])
            for item in role.get("categories") or []:
                mapped_cats.append(item.get("id"))
        if set(role_ids) != REQUIRED_ROLES:
            add(findings, "ERROR", "ROLES", f"role ids must be {sorted(REQUIRED_ROLES)}")

    categories = data.get("categories") or []
    if not isinstance(categories, list) or not categories:
        add(findings, "ERROR", "SCHEMA", "categories must be a non-empty list")
        return data

    cat_ids, topic_ids, cp_ids = [], [], []
    cat_names, topic_names = [], []
    actual_topics = 0
    actual_cps = 0
    cat_id_set = set()

    for cat in categories:
        if not isinstance(cat, dict):
            add(findings, "ERROR", "SCHEMA", "category must be an object")
            continue
        for key in ("id", "name", "role", "defaults", "topics"):
            if key not in cat:
                add(findings, "ERROR", "SCHEMA", f"category missing {key}")
        cid = cat.get("id")
        cname = cat.get("name")
        if not cid or not cname:
            add(findings, "ERROR", "EMPTY", "category id/name empty")
        cat_ids.append(cid)
        cat_names.append(cname)
        cat_id_set.add(cid)
        if cat.get("role") not in REQUIRED_ROLES:
            add(findings, "ERROR", "ROLE_MAP", f"{cid} has invalid role {cat.get('role')}")
        defaults = cat.get("defaults") or {}
        if not isinstance(defaults, dict):
            add(findings, "ERROR", "SCHEMA", f"{cid} defaults must be object")
        else:
            mapping = defaults.get("role_mapping") or []
            if cat.get("role") not in mapping:
                add(findings, "ERROR", "ROLE_MAP", f"{cid} defaults.role_mapping missing {cat.get('role')}")
        topics = cat.get("topics") or []
        if not topics:
            add(findings, "ERROR", "EMPTY", f"{cid} has no topics")
        for topic in topics:
            actual_topics += 1
            if not isinstance(topic, dict):
                add(findings, "ERROR", "SCHEMA", f"{cid} topic must be object")
                continue
            tid = topic.get("id")
            tname = topic.get("name")
            if not tid or not tname:
                add(findings, "ERROR", "EMPTY", f"{cid} topic id/name empty")
            topic_ids.append(tid)
            topic_names.append((cid, tname))
            cps = topic.get("checkpoints") or []
            if not cps:
                add(findings, "ERROR", "EMPTY", f"{tid} has no checkpoints")
            local_names = []
            for cp in cps:
                actual_cps += 1
                if not isinstance(cp, dict):
                    add(findings, "ERROR", "SCHEMA", f"{tid} checkpoint must be object")
                    continue
                pid = cp.get("id")
                pname = cp.get("name")
                if not pid or not pname:
                    add(findings, "ERROR", "EMPTY", f"{tid} checkpoint id/name empty")
                cp_ids.append(pid)
                local_names.append(pname)
                extra_roles = cp.get("role_mapping")
                if extra_roles is not None:
                    if not extra_roles or any(r not in REQUIRED_ROLES for r in extra_roles):
                        add(findings, "ERROR", "ROLE_MAP", f"{pid} has invalid role_mapping")
            dup_local = [n for n, c in Counter(local_names).items() if c > 1]
            if dup_local:
                add(findings, "ERROR", "DUP_VALUE", f"{tid} duplicate checkpoint names: {dup_local}")

    for label, values in (("category id", cat_ids), ("topic id", topic_ids), ("checkpoint id", cp_ids), ("category name", cat_names)):
        dups = [v for v, c in Counter(values).items() if c > 1]
        if dups:
            add(findings, "ERROR", "DUP_ID", f"duplicate {label}: {dups}")

    missing_map = sorted(cat_id_set - set(mapped_cats))
    extra_map = sorted(set(mapped_cats) - cat_id_set)
    if missing_map:
        add(findings, "ERROR", "ROLE_MAP", f"categories missing from roles map: {missing_map}")
    if extra_map:
        add(findings, "ERROR", "ROLE_MAP", f"roles map references unknown categories: {extra_map}")

    counts = data.get("counts") or {}
    actual = {"categories": len(categories), "topics": actual_topics, "checkpoints": actual_cps}
    for key, value in actual.items():
        if counts.get(key) != value:
            add(findings, "ERROR", "COUNT_MISMATCH", f"counts.{key}={counts.get(key)} actual={value}")

    # docs must declare the same current counts
    docs = [ROOT / p for p in DOC_GLOBS]
    docs += list((ROOT / "references").rglob("*.md"))
    for doc in docs:
        if not doc.exists():
            add(findings, "ERROR", "MISSING_DOC", f"missing {doc.relative_to(ROOT)}")
            continue
        text = doc.read_text(encoding="utf-8")
        cats, topics, cps, combo = declared_counts(text)
        rel = doc.relative_to(ROOT).as_posix()
        historical = any(token in text for token in ("上一版", "历史", "previous", "原 25", "相对上一版"))
        for n in cats:
            if int(n) != actual["categories"] and not (historical and int(n) == 25):
                add(findings, "ERROR", "DOC_COUNT", f"{rel} declares {n} 个一级分类, actual {actual['categories']}")
        for n in topics:
            if int(n) != actual["topics"] and not (historical and int(n) == 142):
                add(findings, "ERROR", "DOC_COUNT", f"{rel} declares {n} 个二级主题, actual {actual['topics']}")
        for n in cps:
            if int(n) != actual["checkpoints"] and not (historical and int(n) == 426):
                add(findings, "ERROR", "DOC_COUNT", f"{rel} declares {n} 个三级检查点, actual {actual['checkpoints']}")
        # current docs that mention the library size should include actual numbers
        if rel in {"SKILL.md", "README.md", "references/architecture-guide.md"}:
            if str(actual["categories"]) not in text or str(actual["topics"]) not in text or str(actual["checkpoints"]) not in text:
                add(findings, "ERROR", "DOC_COUNT", f"{rel} does not declare current counts {actual}")

    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate coverage framework and repository references.")
    parser.add_argument("--json", action="store_true", help="print machine-readable findings")
    args = parser.parse_args(argv)
    findings = []
    data = validate_framework(findings)
    check_relative_refs(findings)
    errors = [f for f in findings if f["level"] == "ERROR"]
    warnings = [f for f in findings if f["level"] == "WARNING"]
    report = {
        "ok": not errors,
        "errors": len(errors),
        "warnings": len(warnings),
        "counts": None if not data else data.get("counts"),
        "findings": findings,
    }
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("validate_framework")
        if data:
            print(f"counts: {data.get('counts')}")
        if not findings:
            print("OK: no findings")
        for item in findings:
            print(f"{item['level']}: {item['code']}: {item['message']}")
        print(f"summary: errors={len(errors)} warnings={len(warnings)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
