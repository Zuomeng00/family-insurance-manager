"""`scripts/report_auto.py` 的纯函数测试（v1.10 工具脚本）。

只测不需要跑子进程、不需要真库的部分：指纹稳定性、状态文件命名、文件名清洗。
端到端生成（建临时库 → 跑脚本 → 二次跳过）由手工验证覆盖，逻辑简单不值得上子进程。
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "report_auto.py"


@pytest.fixture(scope="module")
def mod():
    spec = importlib.util.spec_from_file_location("report_auto", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _sample(report_no: str = "RP1", generated: str = "2026-12-22T10:00:00") -> dict:
    return {
        "meta": {"reportNo": report_no, "generatedAt": generated, "familyName": "张伟家庭"},
        "overview": {"policyCount": 5, "annualPremium": 12000.0},
        "members": [{"name": "张伟", "cells": [{"category": "重大疾病", "amount": 500000.0, "has": True}]}],
        "paymentPlan": {"items": [{"dueDate": "2027-01-01", "amount": 1000.0}], "total": 1000.0},
    }


def test_fingerprint_ignores_report_no_and_generated_at(mod):
    a = mod.fingerprint_of(_sample("RP1", "2026-12-22T10:00:00"))
    b = mod.fingerprint_of(_sample("RP2", "2026-12-22T11:30:00"))
    assert a == b


def test_fingerprint_changes_when_content_changes(mod):
    a = mod.fingerprint_of(_sample())
    changed = _sample()
    changed["overview"]["annualPremium"] = 12001.0
    assert mod.fingerprint_of(changed) != a

    added = _sample()
    added["members"].append({"name": "李娜", "cells": []})
    assert mod.fingerprint_of(added) != a


def test_fingerprint_tolerates_date_objects(mod):
    from datetime import date

    payload = _sample()
    payload["paymentPlan"]["items"][0]["dueDate"] = date(2027, 1, 1)
    # 与字符串版应得到同一指纹（脚本里 default=str 把 date 转成 ISO 串）
    assert mod.fingerprint_of(payload) == mod.fingerprint_of(_sample())


def test_state_path_is_per_database(mod, tmp_path):
    a = mod.state_path_for(tmp_path / "insurance.db")
    b = mod.state_path_for(tmp_path / "demo.db")
    assert a != b
    assert a.parent == tmp_path
    assert a.name.endswith(".report_auto_state.json")


def test_safe_filename_strips_illegal_chars(mod):
    assert mod.safe_filename('张/伟:家庭*?"<>|') == "张_伟_家庭"
    assert mod.safe_filename("") == "家庭"
    assert mod.safe_filename("   ") == "家庭"
    assert mod.safe_filename("张伟家庭") == "张伟家庭"


def test_default_out_dir(mod):
    out = mod.default_out_dir()
    assert isinstance(out, Path)
    assert out.name in {"托管报告", "reports"}
