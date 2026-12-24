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


# ---------------------------------------------------------------------------
# v1.11.1：真实保单版式暴露的问题（回归用例，文本均为虚构）
# ---------------------------------------------------------------------------

def test_company_not_swallowing_thanks_sentence():
    """「衷心地感谢您对 XX 财产保险股份有限公司」不能把整句当公司名。"""
    text = """尊敬的客户:
您好!衷心地感谢您对众安在线财产保险股份有限公司的支持和信任!
本保险产品由众安在线财产保险股份有限公司承保。
"""
    out = parse_policy(text)
    assert out["company"] == "众安在线财产保险股份有限公司"


def test_property_insurer_does_not_make_property_policy():
    """公司名里的「财产保险」不能把医疗险判成财产险。"""
    text = """本保险产品由众安在线财产保险股份有限公司承保。
个人医疗保险（互联网2025版）
最高保险金额（元）
恶性肿瘤先进疗法医疗保险金 6,000,000
一般医疗及外购药械费用医疗保险金 3,000,000
保险期间 自2026年04月17日 00时00分00秒起至2027年04月16日 23时59分59秒止
"""
    out = parse_policy(text)
    assert out["insuranceType"] == "医疗险"


def test_medical_amount_takes_max_of_benefit_table():
    text = """个人医疗保险（互联网2025版）
最高保险金额（元）
恶性肿瘤先进疗法医疗保险金 6,000,000
重大疾病住院护工费用保险金 15,000
一般医疗及外购药械费用医疗保险金 3,000,000
"""
    out = parse_policy(text)
    assert out["insuranceType"] == "医疗险"
    assert out["insuredAmount"] == 6000000.0


def test_names_from_name_label_sections():
    """大护甲式：「投保人信息 / 姓名/名称：张三」「被保险人信息 / 中文姓名：李四」。"""
    text = """中国人民财产保险股份有限公司
保险单号：PEAA20264403QA00B56540
投保人信息
姓名/名称： 张三 证件类型： 身份证 证件号码： 422823199508134456
被保险人信息
中文姓名： 李四 证件类型： 身份证 证件号码： 420521199612050067
受益人信息（若未指定，依法律规定处理）
中文姓名： 张三 证件类型： 身份证
"""
    out = parse_policy(text)
    assert out["policyholderName"] == "张三"
    assert out["insuredName"] == "李四"


def test_names_from_table_rows():
    """i小神童式：表头一行、姓名在下一行（被保人还带序号列）。"""
    text = """中国平安财产保险股份有限公司
平安小神童少儿意外险(互联网版)
1、投保人信息
投保人姓名 证件类型 证件号码 手机号码
张三 身份证 422823199508134456 152****7216
2、被保险人信息
序号 被保险人姓名 证件类型 证件号码 方案名称 购买份数 其他信息 受益人
1 李四 身份证 420502202501316526 方案一 经典版 1
"""
    out = parse_policy(text)
    assert out["policyholderName"] == "张三"
    assert out["insuredName"] == "李四"


def test_names_do_not_grab_sentence_words():
    """「投保人申请」「被保险人信息」「详见被保险人清单」「被保险人义务」都不能当人名。"""
    text = """本公司依据投保人申请，按以下条件承保。
2、被保险人信息
被保险人 详见被保险人清单 性别 出生日期
投保人应在充分了解的基础上履行如实告知义务。
投保人、被保险人义务
"""
    out = parse_policy(text)
    assert "policyholderName" not in out
    assert "insuredName" not in out


def test_premium_with_lowercase_rmb_and_total_label():
    """「保险费 (大写)… (小写) RMB 286.00元」与「保险费合计/（元）…（小写）RMB86.00」。"""
    out = parse_policy("保险费 (大写)人民币 贰佰捌拾陆圆整 (小写) RMB 286.00元")
    assert out["premiumPerPeriod"] == 286.0

    out2 = parse_policy(
        "保险期限 保险费合计/（元）\n（小写）RMB86.00（不含税保费：83.25元，税额：2.75元）"
    )
    assert out2["premiumPerPeriod"] == 86.0


def test_accident_death_amount_skips_small_sub_limit():
    """「意外身故及伤残（扩展…身故10万/人） 200000/人」要取 200000，不是 10。"""
    text = """家庭共享保额意外险
保险责任 保险金额
意外身故及伤残（扩展法定传染病身故10万/人） 200000/人
意外医疗费用 20000
"""
    out = parse_policy(text)
    assert out["insuranceType"] == "意外险"
    assert out["insuredAmount"] == 200000.0


def test_product_title_line_beats_label():
    text = """中国平安财产保险股份有限公司
平安小神童少儿意外险(互联网版)
保单号：10565006601165506985
险种名称：平安产险意外伤害保险（互联网版）
"""
    out = parse_policy(text)
    assert out["productName"] == "平安小神童少儿意外险(互联网版)"
    assert out["insuranceType"] == "意外险"


def test_start_time_style_effective_date():
    text = """保险期限 保险费合计/（元）
2026年05月10日00时00分00秒 起 至
2027年05月09日24时00分00秒 止 (北京时间)
"""
    out = parse_policy(text)
    assert out["effectiveDate"] == "2026-05-10"

    out2 = parse_policy("保险期间 自2026年04月17日 00时00分00秒起至2027年04月16日 23时59分59秒止")
    assert out2["effectiveDate"] == "2026-04-17"


def test_company_after_lead_word():
    out = parse_policy("本保险产品由众安在线财产保险股份有限公司承保。")
    assert out["company"] == "众安在线财产保险股份有限公司"


def test_product_name_may_contain_baoe_word():
    """「家庭共享保额意外险」——产品名里的「保额」不能被当成坏词滤掉。"""
    text = """众安在线财产保险股份有限公司
家庭共享保额意外险白银计划
保险单号：PGZZ999260468045085632
保险责任 保险金额
意外身故及伤残（扩展法定传染病身故10万/人） 200000/人
"""
    out = parse_policy(text)
    assert out["productName"] == "家庭共享保额意外险白银计划"
    assert out["insuranceType"] == "意外险"


def test_amount_skips_clause_numbers_and_toc():
    """条款目录里的「基本保险金额 8.5 司法鉴定」不能当成保额（< 1000 一律不认）。"""
    text = """1.6 基本保险金额、当年度保险金额与 8.4 保险金给付
申请减少基本保险金额 8.5 司法鉴定
"""
    out = parse_policy(text)
    assert "insuredAmount" not in out


def test_company_with_junzhi_prefix():
    out = parse_policy("本保险条款中所称本公司均指中意人寿保险有限公司。")
    assert out["company"] == "中意人寿保险有限公司"


def test_product_ignores_bullet_sentence_and_cuts_unit():
    """项目符号开头的句子不能当产品名；「币值单位」之后的要截掉。"""
    text = "\uf06e 分红保险的红利分配是不确定的。\n险种:中英人寿福满佳2.0终身寿险(分红型) 币值单位:人民币元\n"
    out = parse_policy(text)
    assert out["productName"] == "中英人寿福满佳2.0终身寿险(分红型)"


def test_insured_name_not_from_sentence_with_if():
    text = "被保险人如果已\n从其它任何途径获得补偿，本附加险合同不再赔付。\n"
    out = parse_policy(text)
    assert "insuredName" not in out


def test_product_name_may_contain_baoe_word():
    """「家庭共享保额意外险」——产品名里的「保额」不能被当成坏词滤掉。"""
    text = """众安在线财产保险股份有限公司
家庭共享保额意外险白银计划
保险单号：PGZZ999260468045085632
保险责任 保险金额
意外身故及伤残（扩展法定传染病身故10万/人） 200000/人
"""
    out = parse_policy(text)
    assert out["productName"] == "家庭共享保额意外险白银计划"
    assert out["insuranceType"] == "意外险"


def test_amount_skips_clause_numbers_and_toc():
    """条款目录里的「基本保险金额 8.5 司法鉴定」不能当成保额（< 1000 一律不认）。"""
    text = """1.6 基本保险金额、当年度保险金额与 8.4 保险金给付
申请减少基本保险金额 8.5 司法鉴定
"""
    out = parse_policy(text)
    assert "insuredAmount" not in out


def test_company_with_junzhi_prefix():
    out = parse_policy("本保险条款中所称本公司均指中意人寿保险有限公司。")
    assert out["company"] == "中意人寿保险有限公司"


def test_product_ignores_bullet_sentence_and_cuts_unit():
    """项目符号开头的句子不能当产品名；「币值单位」之后的要截掉。"""
    text = "\uf06e 分红保险的红利分配是不确定的。\n险种:中英人寿福满佳2.0终身寿险(分红型) 币值单位:人民币元\n"
    out = parse_policy(text)
    assert out["productName"] == "中英人寿福满佳2.0终身寿险(分红型)"


def test_insured_name_not_from_sentence_with_if():
    text = "被保险人如果已\n从其它任何途径获得补偿，本附加险合同不再赔付。\n"
    out = parse_policy(text)
    assert "insuredName" not in out
