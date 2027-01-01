#!/usr/bin/env python3
"""One-click local checks. Does not modify tracked files."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(args, env=None):
    print("+", " ".join(args))
    return subprocess.run(args, cwd=str(ROOT), env=env).returncode


def main():
    env = os.environ.copy()
    env["TCW_ACCEPTANCE_OUT"] = env.get("TCW_ACCEPTANCE_OUT", "/tmp/core-test-report.json")
    env["TCW_WORKFLOW_OUT"] = env.get("TCW_WORKFLOW_OUT", "/tmp/workflow-results.json")
    cmds = [
        [sys.executable, "scripts/validate_framework.py"],
        [sys.executable, "scripts/validate_cases.py", "evals/samples/scenario-a-web-mall-incremental.json"],
        [sys.executable, "scripts/validate_cases.py", "evals/samples/scenario-b-async-jobs-smoke.json"],
        [sys.executable, "scripts/validate_cases.py", "evals/samples/scenario-c-dual-end-acceptance.json"],
        [sys.executable, "scripts/validate_cases.py", "evals/samples/normalized_asset_demo.json"],
        [sys.executable, "-m", "unittest", "discover", "-s", "scripts/tests", "-v"],
    ]
    code = 0
    for cmd in cmds:
        if run(cmd, env=env) != 0:
            code = 1
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=str(ROOT), capture_output=True, text=True)
    if dirty.stdout.strip():
        print("worktree dirty:")
        print(dirty.stdout)
        code = 1
    return code


if __name__ == "__main__":
    raise SystemExit(main())
