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
    data = load()
    hits = []
    for cat in data.get("categories") or []:
        if args.category and args.category not in {cat.get("id"), cat.get("name")}:
            continue
        if args.specialty and args.specialty not in {cat.get("id"), cat.get("name"), cat.get("plugin")}:
            continue
        if args.platform:
            plat = args.platform.lower()
            name = cat.get("name", "")
            client_only = {"客户端安装卸载", "客户端生命周期", "客户端性能专项", "跨端同步"}
            ui_only = {"UI测试", "易用性测试"}
            if plat in {"api", "backend", "纯后端"} and (name in client_only or name in ui_only):
                continue
            if plat in {"web"} and name in client_only:
                continue
        for topic in cat.get("topics") or []:
            if args.topic and args.topic not in {topic.get("id"), topic.get("name")}:
                continue
            if args.topic_id and topic.get("id") != args.topic_id:
                continue
            for cp in topic.get("checkpoints") or []:
                if args.checkpoint_id and cp.get("id") != args.checkpoint_id:
                    continue
                attrs = inherit(cat, topic, cp)
                mapping = attrs.get("role_mapping") or [cat.get("role")]
                if args.role and args.role not in mapping:
                    continue
                blob = json.dumps({"category": cat.get("name"), "topic": topic.get("name"), "checkpoint": cp, "attrs": attrs}, ensure_ascii=False)
                if args.keyword and args.keyword not in blob:
                    continue
                if args.applicability:
                    values = attrs.get("applicability")
                    if isinstance(values, list):
                        matched = args.applicability in values
                    else:
                        matched = args.applicability == values
                    if not matched:
                        continue
                hits.append(
                    {
                        "category_id": cat.get("id"),
                        "category": cat.get("name"),
                        "topic_id": topic.get("id"),
                        "topic": topic.get("name"),
                        "id": cp.get("id"),
                        "name": cp.get("name"),
                        "attrs": attrs,
                    }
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
