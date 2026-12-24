"""自动出托管报告（v1.11，容器内服务）测试。"""

from __future__ import annotations

from datetime import date

import pytest

from app.config import settings
from app.enums import (
    CoverageTermType,
    Gender,
    InsuranceType,
    PaymentFrequency,
    PaymentTermType,
    Relation,
)
from app.services import report_auto


@pytest.fixture()
def report_dir(tmp_path, monkeypatch):
    target = tmp_path / "reports"
    monkeypatch.setattr(settings, "report_dir", str(target), raising=False)
    return target


@pytest.fixture()
def seed(member_factory, policy_factory):
    member_factory(
        id="m_me", name="张伟", relation=Relation.self_,
        birth_date=date(1991, 3, 8), gender=Gender.male,
    )
    policy_factory(
        id="p1", insurance_type=InsuranceType.critical_illness,
        policyholder_id="m_me", insured_id="m_me", effective_date=date(2021, 6, 15),
        coverage_term_type=CoverageTermType.whole_life, coverage_term_value=None,
        payment_term_type=PaymentTermType.fixed_years, payment_term_value=20,
        payment_frequency=PaymentFrequency.yearly, premium_per_period="12000",
        insured_amount="500000", product_name="终身重疾A",
    )


def test_generates_once_then_skips(db_session, seed, report_dir):
    name = report_auto.run_once(db_session)
    assert name and name.endswith(".docx")
    assert (report_dir / name).is_file()
    assert (report_dir / name).stat().st_size > 10_000

    # 没变化 → 跳过
    assert report_auto.run_once(db_session) is None

    status = report_auto.get_status(db_session)
    assert status["fileName"] == name
    assert status["generatedAt"]
    assert status["enabled"] is True


def test_new_policy_triggers_regeneration(db_session, seed, report_dir, policy_factory):
    first = report_auto.run_once(db_session)
    assert first
    before_mtime = (report_dir / first).stat().st_mtime_ns

    policy_factory(
        id="p2", insurance_type=InsuranceType.medical,
        policyholder_id="m_me", insured_id="m_me", effective_date=date(2026, 1, 1),
        coverage_term_type=CoverageTermType.fixed_years, coverage_term_value=1,
        payment_term_type=PaymentTermType.fixed_years, payment_term_value=1,
        payment_frequency=PaymentFrequency.yearly, premium_per_period="800",
        insured_amount="2000000", product_name="百万医疗B",
    )
    second = report_auto.run_once(db_session)
    assert second, "新增保单后应重新生成"
    assert second == first, "同一天应是同一个文件名（覆盖）"
    assert (report_dir / second).stat().st_mtime_ns != before_mtime


def test_fingerprint_ignores_report_no_and_generated_at():
    base = {
        "meta": {"reportNo": "RP1", "generatedAt": "2026-01-01T10:00:00", "familyName": "张家"},
        "overview": {"policyCount": 3},
    }
    same = {
        "meta": {"reportNo": "RP2", "generatedAt": "2026-01-02T11:30:00", "familyName": "张家"},
        "overview": {"policyCount": 3},
    }
    changed = {
        "meta": {"reportNo": "RP1", "generatedAt": "2026-01-01T10:00:00", "familyName": "张家"},
        "overview": {"policyCount": 4},
    }
    assert report_auto.fingerprint_of(base) == report_auto.fingerprint_of(same)
    assert report_auto.fingerprint_of(base) != report_auto.fingerprint_of(changed)


def test_empty_database_still_generates(db_session, report_dir):
    """空库也要能出一份（报告里会提示补数据），不能报错。"""
    name = report_auto.run_once(db_session)
    assert name and (report_dir / name).is_file()
