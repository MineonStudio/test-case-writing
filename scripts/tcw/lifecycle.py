from __future__ import annotations

from .model import case_id_of, get_current_baseline, text


def all_known_ids(asset):
    ids = []
    for case in (asset.get("cases") or []) + (asset.get("historical_cases") or []):
        ids.append(case_id_of(case))
    for rel in asset.get("change_relations") or []:
        ids.append(text(rel.get("原用例编号")))
        ids.append(text(rel.get("新用例编号")))
    return [i for i in ids if i]


def next_case_id(asset, prefix="TEST"):
    nums = []
    for cid in all_known_ids(asset):
        if cid == prefix or cid.startswith(prefix + "-"):
            tail = cid.split("-")[-1]
            try:
                nums.append(int(tail))
            except ValueError:
                pass
    nxt = (max(nums) + 1) if nums else 1
    width = 3
    for cid in all_known_ids(asset):
        if cid.startswith(prefix + "-"):
            tail = cid.split("-")[-1]
            if tail.isdigit():
                width = max(width, len(tail)) if prefix == "TEST" else len(tail)
    if prefix != "TEST":
        width = max((len(cid.split("-")[-1]) for cid in all_known_ids(asset) if cid.startswith(prefix + "-") and cid.split("-")[-1].isdigit()), default=1)
        return f"{prefix}-{nxt}"
    return f"{prefix}-{nxt:0{width}d}"


def restore_to_baseline(asset, case_id):
    case = next((c for c in asset.get("cases") or [] if case_id_of(c) == case_id), None)
    if not case:
        raise ValueError("case not found")
    case["lifecycle_status"] = "恢复"
    case["in_current_baseline"] = True
    asset.setdefault("change_relations", []).append(
        {
            "原用例编号": case_id,
            "新用例编号": case_id,
            "变更类型": "恢复",
            "变更原因": "暂停后恢复",
            "当前是否参与执行": "是",
        }
    )
    return get_current_baseline(asset)
