#!/usr/bin/env python3
"""Read-only coverage-framework lookup with inherited applicability."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK = ROOT / "references" / "coverage-framework.json"


def load():
    return json.loads(FRAMEWORK.read_text(encoding="utf-8"))


def inherit(cat, topic, cp):
    data = {}
    data.update(cat.get("defaults") or {})
    data.update(topic.get("defaults") or {})
    data.update({k: v for k, v in cp.items() if k not in {"id", "name"}})
    return data


def collect_hits(
    data,
    *,
    role=None,
    category=None,
    topic=None,
    topic_id=None,
    checkpoint_id=None,
    specialty=None,
    platform=None,
    applicability=None,
    keyword=None,
):
    hits = []
    for cat in data.get("categories") or []:
        if category and category not in {cat.get("id"), cat.get("name")}:
            continue
        if specialty and specialty not in {cat.get("id"), cat.get("name"), cat.get("plugin")}:
            continue
        if platform:
            plat = platform.lower()
            name = cat.get("name", "")
            client_only = {"客户端安装卸载", "客户端生命周期", "客户端性能专项", "跨端同步"}
            ui_only = {"UI测试", "易用性测试"}
            if plat in {"api", "backend", "纯后端"} and (name in client_only or name in ui_only):
                continue
            if plat in {"web"} and name in client_only:
                continue
        for topic_item in cat.get("topics") or []:
            if topic and topic not in {topic_item.get("id"), topic_item.get("name")}:
                continue
            if topic_id and topic_item.get("id") != topic_id:
                continue
            for cp in topic_item.get("checkpoints") or []:
                if checkpoint_id and cp.get("id") != checkpoint_id:
                    continue
                attrs = inherit(cat, topic_item, cp)
                mapping = attrs.get("role_mapping") or [cat.get("role")]
                if role and role not in mapping:
                    continue
                blob = json.dumps({"category": cat.get("name"), "topic": topic_item.get("name"), "checkpoint": cp, "attrs": attrs}, ensure_ascii=False)
                if keyword and keyword not in blob:
                    continue
                if applicability:
                    values = attrs.get("applicability")
                    if isinstance(values, list):
                        matched = applicability in values
                    else:
                        matched = applicability == values
                    if not matched:
                        continue
                hits.append(
                    {
                        "category_id": cat.get("id"),
                        "category": cat.get("name"),
                        "topic_id": topic_item.get("id"),
                        "topic": topic_item.get("name"),
                        "id": cp.get("id"),
                        "name": cp.get("name"),
                        "attrs": attrs,
                    }
                )
    return hits


def main(argv=None):
    parser = argparse.ArgumentParser(description="Extract checkpoints without loading the full library into a prompt.")
    parser.add_argument("--role")
    parser.add_argument("--category")
    parser.add_argument("--topic")
    parser.add_argument("--topic-id")
    parser.add_argument("--checkpoint-id")
    parser.add_argument("--specialty")
    parser.add_argument("--platform")
    parser.add_argument("--applicability")
    parser.add_argument("--keyword")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    hits = collect_hits(
        load(),
        role=args.role,
        category=args.category,
        topic=args.topic,
        topic_id=args.topic_id,
        checkpoint_id=args.checkpoint_id,
        specialty=args.specialty,
        platform=args.platform,
        applicability=args.applicability,
        keyword=args.keyword,
    )
    payload = {"count": len(hits), "checkpoints": hits}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"matched {len(hits)} checkpoints")
        for item in hits[:50]:
            print(f"{item['id']}\t{item['category']}\t{item['name']}")
        if len(hits) > 50:
            print(f"... {len(hits) - 50} more")
    return 0


if __name__ == "__main__":
    sys.exit(main())
