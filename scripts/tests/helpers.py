from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run(args, cwd=None):
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, cwd=str(cwd or ROOT))


def write_json(payload, directory=None):
    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8", dir=directory)
    json.dump(payload, tmp, ensure_ascii=False, indent=2)
    tmp.close()
    return Path(tmp.name)


def design_asset(**overrides):
    data = {
        "schema_version": "4.0.0",
        "metadata": {"project_id": "PROJ-T", "asset_revision": 1, "platforms": ["Web"], "task_mode": "全量设计"},
        "requirements": [{"requirement_id": "REQ-LOGIN-001", "title": "正确账号可登录"}],
        "cases": [
            {
                "case_id": "TEST-001",
                "case_revision": 1,
                "module": "登录",
                "title": "正确账号登录成功",
                "priority": "P1",
                "preconditions": "已注册账号",
                "specialty": "功能",
                "requirement_ids": ["REQ-LOGIN-001"],
                "design_status": "可执行",
                "lifecycle_status": "有效",
                "applicable_platforms": ["Web"],
                "depends_on": [],
                "test_data": {"account_role": "registered"},
                "execution": {
                    "preferred_method": "AI",
                    "readiness": "AI_READY",
                    "reason": "Web 登录页可观察",
                    "required_capabilities": ["browser"],
                    "required_environment": "Web 测试环境",
                    "required_permissions": [],
                },
                "steps": [
                    {"index": 1, "action": "打开登录页", "expected": "登录页展示账号和密码输入框"},
                    {"index": 2, "action": "提交正确账号密码", "expected": "进入登录后首页并显示该账号标识"},
                ],
            }
        ],
        "requirement_matrix": [
            {
                "需求编号": "REQ-LOGIN-001",
                "需求来源": "PRD",
                "所属模块": "登录",
                "独立需求点": "正确账号可登录",
                "测试对象": "登录",
                "风险等级": "中",
                "适用测试专项": "功能",
                "关联用例编号": "TEST-001",
                "覆盖状态": "已覆盖",
                "未覆盖原因": "",
                "待澄清项编号": "",
            }
        ],
        "stats": {
            "需求总数": 1,
            "已确认适用需求数": 1,
            "已完整覆盖需求数": 1,
            "部分覆盖需求数": 0,
            "未覆盖需求数": 0,
            "待澄清需求数": 0,
            "不适用需求数": 0,
            "需求设计覆盖率": "100%",
            "可执行需求覆盖率": "100%",
            "高风险需求完整覆盖率": "N/A",
        },
    }
    data.update(overrides)
    return data


def run_report(**overrides):
    data = {
        "schema_version": "1.0.0",
        "project_id": "PROJ-T",
        "run_id": "RUN-001",
        "test_version": "v1",
        "asset_revision": 1,
        "platform": "Web",
        "device": "",
        "environment": "lab",
        "started_at": "2027-01-01T00:00:00+00:00",
        "finished_at": "2027-01-01T00:10:00+00:00",
        "selected_cases": [{"case_id": "TEST-001", "case_revision": 1}],
        "results": [{"case_id": "TEST-001", "case_revision": 1, "result": "通过", "actual_result": "进入首页", "attempts": 1}],
    }
    data.update(overrides)
    return data


def has_openpyxl():
    try:
        import openpyxl  # noqa: F401
        return True
    except ImportError:
        return False
