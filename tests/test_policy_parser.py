"""保单字段抽取规则测试（v1.11，纯函数）。"""

from __future__ import annotations

from app.services.policy_parser import normalize, parse_policy


def test_normalize_keeps_newlines_and_merges_ocr_spaces():
    raw = "保 险 金 额 ： 500,000.00 元\n投 保 人 ： 张 三\n2023 年 6 月 1 日"
    out = normalize(raw)
    assert "保险金额:500,000.00元" in out
    assert "投保人:张三" in out
    assert out.count("\n") == 2  # 换行不能被吃掉

    # 数字间空格合并、数字与单位之间空格去掉
    assert "12 000" not in normalize("保费 12 000")
    assert "1年" in normalize("保险期间 1 年")


def test_full_policy_text():
    text = """中国平安人寿保险股份有限公司
人身保险合同
保险合同编号：P090000012345678
投保人：张三
被保险人：李四
险种名称：平安福终身寿险（2023）
保险期间：终身
交费期间：20年
保险金额：人民币 300,000.00 元
保险费：人民币 12,000.00 元（年交）
合同生效日：2023年06月01日
"""
    out = parse_policy(text)
    assert out["company"] == "中国平安人寿保险股份有限公司"
    assert out["productName"] == "平安福终身寿险(2023)"
    assert out["insuranceType"] == "寿险"
    assert out["policyNo"] == "P090000012345678"
    assert out["effectiveDate"] == "2023-06-01"
    assert out["insuredAmount"] == 300000.0
    assert out["premiumPerPeriod"] == 12000.0
    assert out["paymentFrequency"] == "年缴"
    assert out["coverageTermType"] == "终身"
    assert out["paymentTermType"] == "固定年限"
    assert out["paymentTermValue"] == 20
    assert out["policyholderName"] == "张三"
    assert out["insuredName"] == "李四"
    assert out["remark"] == "保单号：P090000012345678"


def test_ocr_style_spaced_text():
    text = """中国 人民 财产 保险 股份 有限公司
保 险 单 号 ： RBX20240101001
投 保 人 ： 王 小 明
被 保 险 人 ： 王 小 红
险 种 名 称 ： 百万 医疗 保险
保 险 期 间 ： 1 年
交 费 期 间 ： 一次性 交清
保 险 金 额 ： 人民币 2,000,000.00 元
保 险 费 ： 人民币 856.00 元
生 效 日 期 ： 2024-01-01
"""
    out = parse_policy(text)
    assert out["company"] == "中国人民财产保险股份有限公司"
    assert out["productName"] == "百万医疗保险"
    assert out["insuranceType"] == "医疗险"
    assert out["policyNo"] == "RBX20240101001"
    assert out["effectiveDate"] == "2024-01-01"
    assert out["insuredAmount"] == 2000000.0
    assert out["premiumPerPeriod"] == 856.0
    assert out["paymentTermType"] == "趸交"
    assert out["paymentTermValue"] is None
    assert out["policyholderName"] == "王小明"
    assert out["insuredName"] == "王小红"
    assert out["coverageTermType"] == "固定年限"
    assert out["coverageTermValue"] == 1


def test_to_age_terms_and_critical_illness():
    text = """新华人寿保险股份有限公司
险种名称：新华健康无忧重大疾病保险
保险期间：至70周岁
交费期间：至60周岁
保险金额：500000
保险费：8600元
生效日期：2020-05-20
"""
    out = parse_policy(text)
    assert out["insuranceType"] == "重疾险"
    assert out["coverageTermType"] == "至某年龄"
    assert out["coverageTermValue"] == 70
    assert out["paymentTermType"] == "交至某年龄"
    assert out["paymentTermValue"] == 60


def test_monthly_payment_and_accident_type():
    text = """中国人寿保险股份有限公司
险种名称：国寿百万如意行意外伤害保险
保险期间：30年
交费期间：10年
保险金额：1000000
保险费：300元
月交
生效日期：2024-03-01
"""
    out = parse_policy(text)
    assert out["insuranceType"] == "意外险"
    assert out["paymentFrequency"] == "月缴"
    assert out["paymentTermType"] == "固定年限"
    assert out["paymentTermValue"] == 10


def test_premium_rate_is_not_premium():
    """「保险费率」不能被当成「保险费」。"""
    out = parse_policy("保险费率：2.5%\n保险费：人民币 5000 元")
    assert out["premiumPerPeriod"] == 5000.0

    only_rate = parse_policy("保险费率：2.5%\n无其他金额")
    assert "premiumPerPeriod" not in only_rate


def test_irrelevant_text_returns_empty():
    assert parse_policy("这是一张医院发票，总金额 300 元。") == {}
    assert parse_policy("") == {}
    assert parse_policy("   \n  ") == {}


def test_invalid_date_is_skipped():
    out = parse_policy("生效日期：2023-13-45\n保险金额：100000")
    assert "effectiveDate" not in out
    assert out["insuredAmount"] == 100000.0
