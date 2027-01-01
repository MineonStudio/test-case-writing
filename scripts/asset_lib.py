#!/usr/bin/env python3
"""Compatibility facade over the design-asset kernel."""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tcw.constants import *  # noqa: F401,F403
from tcw.io import AssetError, atomic_write_json, load_json_file, locked_update  # noqa: F401
from tcw.model import *  # noqa: F401,F403
from tcw.validate import add, compute_coverage, validate_design_asset  # noqa: F401


def validate_asset(data, findings, completeness="FULL"):
    return validate_design_asset(data, findings, completeness=completeness)
