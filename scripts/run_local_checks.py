#!/usr/bin/env python3
"""One-click local checks for the skill repository."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(args):
    print("+", " ".join(args))
    proc = subprocess.run(args, cwd=str(ROOT))
    return proc.returncode


def main():
    cmds = [
        [sys.executable, "scripts/validate_framework.py"],
        [sys.executable, "scripts/validate_cases.py", "evals/samples/scenario-a-web-mall-incremental.json"],
        [sys.executable, "scripts/validate_cases.py", "evals/samples/scenario-b-async-jobs-smoke.json"],
        [sys.executable, "scripts/validate_cases.py", "evals/samples/scenario-c-dual-end-acceptance.json"],
        [sys.executable, "-m", "unittest", "discover", "-s", "scripts/tests", "-v"],
    ]
    code = 0
    for cmd in cmds:
        if run(cmd) != 0:
            code = 1
    return code


if __name__ == "__main__":
    raise SystemExit(main())
