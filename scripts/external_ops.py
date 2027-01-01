#!/usr/bin/env python3
"""Guarded external-operation stub. Never contacts a real system."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tcw.guard import UnauthorizedError, submit_external_operation  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--action", required=True)
    parser.add_argument("--authorized", action="store_true")
    parser.add_argument("--token")
    args = parser.parse_args(argv)
    try:
        result = submit_external_operation(args.action, authorized=args.authorized, token=args.token)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except UnauthorizedError as exc:
        print(json.dumps({"ok": False, "error": str(exc), "submitted": False}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.exit(main())
