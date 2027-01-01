from __future__ import annotations

from .model import case_id_of, next_id, split_ids, text, utc_now
from .plans import create_plan


KIND_MAP = {
    "产品缺陷": "产品缺陷",
    "环境": "环境阻塞",
    "数据": "数据问题",
    "需求": "需求不清",
}


def draft_defect_from_failure(asset, execution_id, kind="产品缺陷"):
    run = next((r for r in asset.get("execution_runs") or [] if text(r.get("execution_id")) == execution_id), None)
    if not run:
        raise ValueError("execution_id not found")
    if text(run.get("result")) != "失败":
        raise ValueError("defect draft requires a failed execution")
    case = next((c for c in asset.get("cases") or [] if case_id_of(c) == text(run.get("case_id"))), None) or {}
    defect_id = next_id("DEF", [d.get("defect_id") for d in asset.get("defects") or []])
    steps = case.get("steps") or []
    draft = {
        "defect_id": defect_id,
        "title": f"{text(case.get('title') or case.get('用例标题') or run.get('case_id'))} 失败",
        "kind": KIND_MAP.get(kind, kind),
        "case_ids": [text(run.get("case_id"))],
        "requirement_ids": split_ids(case.get("requirement_ids")),
        "execution_ids": [execution_id],
        "reproduce_steps": steps,
        "expected": " / ".join(text(s.get("expected")) for s in steps),
        "actual": text(run.get("actual_result")),
        "status": "草稿",
        "created_at": utc_now(),
        "external_submission": "forbidden_without_authorization",
    }
    asset.setdefault("defects", []).append(draft)
    run.setdefault("defect_ids", []).append(defect_id)
    return draft


def create_retest_plan_from_defect(asset, defect_id, name=None):
    defect = next((d for d in asset.get("defects") or [] if text(d.get("defect_id")) == defect_id), None)
    if not defect:
        raise ValueError("defect not found")
    if text(defect.get("status")) not in {"已修复", "fixed", "resolved"}:
        raise ValueError("retest plan requires a fixed defect")
    case_ids = split_ids(defect.get("case_ids"))
    return create_plan(asset, name or f"retest-{defect_id}", selected_case_ids=case_ids)
