#!/usr/bin/env python3
"""Compatibility facade over the tcw package."""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tcw.constants import *  # noqa: F401,F403
from tcw.execution import *  # noqa: F401,F403
from tcw.io import AssetError, atomic_write_json, load_json_file, locked_update  # noqa: F401
from tcw.model import *  # noqa: F401,F403
from tcw.validate import add, compute_coverage, validate_formal_asset  # noqa: F401


def normalize_asset(data):
    """Legacy helper for export only. Formal validation does not use this to fill defaults."""
    from tcw.model import normalize_case_for_export
    import copy
    if data is None:
        return None
    if isinstance(data, list):
        data = {"cases": data}
    asset = copy.deepcopy(data)
    asset["cases"] = [normalize_case_for_export(c) for c in (asset.get("cases") or [])]
    return asset


def current_baseline_cases(asset):
    from tcw.model import get_current_baseline
    return get_current_baseline(asset)


def validate_asset(data, findings, completeness="FULL"):
    return validate_formal_asset(data, findings, completeness=completeness)


def recompute_stats(asset):
    stats = compute_coverage(asset)
    try:
        stats.update(recompute_execution_statistics(asset))
    except Exception:
        pass
    return stats
