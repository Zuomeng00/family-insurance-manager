"""保单文本 → 候选字段（v1.11 收件箱用，纯函数、无 IO）。

输入是 **PDF 文字层** 或 **OCR 识别结果**，输出是一组「候选」字段：
直接喂给前端「新增保单」表单做预填，**必须经用户确认才会变成保单**。

为什么不直接入库
----------------
保单版式各家不同、OCR 还会认错字，字段级错误（保额少一位、日期差一天）一旦静默落库，
后面所有统计和缺口分析都跟着错。所以这里的定位永远是「帮用户少打字」，不是「替用户决定」。

抽取策略
--------
- 先做 ``normalize``：全角转半角、去掉汉字之间被 OCR 插入的空格、去掉数字之间的空格；
- 再按「标签 + 值」的正则匹配；同一个字段有多个候选时取第一个通过合理性校验的；
- 金额只接受纯数字（含千分位），拒绝把「保险费率」当「保险费」；
- 日期必须能构成合法日期；险种类型看产品名关键词。
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Optional

# ---------------------------------------------------------------------------
# 归一化
# ---------------------------------------------------------------------------
_FULLWIDTH = str.maketrans(
    "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ"
    "ａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ：；，（）－．／￥％",
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "abcdefghijklmnopqrstuvwxyz:;,()-./¥%",
)

_CJK = r"\u4e00-\u9fa5"


def normalize(text: str) -> str:
    """把 OCR / 文字层原样文本整理成便于正则匹配的形态。"""
    t = (text or "").translate(_FULLWIDTH)
    t = t.replace("\u00a0", " ").replace("\u3000", " ")
    # 只处理空格 / 制表符，**保留换行**——行结构是识别「标签: 值」的重要依据
    # OCR 常把汉字逐字断开：「保 险 金 额」→「保险金额」
    t = re.sub(rf"(?<=[{_CJK}])[ \t]+(?=[{_CJK}])", "", t)
    # 数字被空格断开：「12 000」→「12000」
    t = re.sub(r"(?<=\d)[ \t]+(?=\d)", "", t)
    # 数字与单位之间：「1 年」→「1年」、「856.00 元」→「856.00元」
    t = re.sub(r"(?<=\d)[ \t]+(?=[年月日岁元万份期天])", "", t)
    # 冒号两侧不留空格：「保险单号 : RBX」→「保险单号:RBX」
    t = re.sub(r"[ \t]*[:：][ \t]*", ":", t)
    t = re.sub(r"[ \t]+", " ", t)
    return t


# ---------------------------------------------------------------------------
# 正则素材
# ---------------------------------------------------------------------------
_DATE = r"(\d{4})\s*[年./\-]\s*(\d{1,2})\s*[月./\-]\s*(\d{1,2})\s*日?"
_AMOUNT = r"([0-9][0-9,]*(?:\.\d{1,2})?)"
_CUR = r"(?:人民币|RMB|¥|￥)"
_MAYBE_IS = r"(?:为|是)?"

_COMPANY_RE = re.compile(
    rf"[{_CJK}]{{2,18}}?(?:人寿|财产|健康|养老|再保险|保险)(?:股份|集团)?有限(?:责任)?公司"
)
_PRODUCT_LABEL_RE = re.compile(
    r"(?:险种名称|保险名称|产品名称|主险名称|险种)[:：]\s*([^\n]{2,60})"
)
_PRODUCT_STOP_RE = re.compile(
    r"(?:保险期间|保障期限|交费期间|缴费期间|保险金额|保险费|合同生效|生效日期|"
    r"被保险人|投保人|保单号|保险单号)"
)
_POLICY_NO_RE = re.compile(
    r"(?:保险单号|保单号|保险合同编号|合同编号|保单号码|保险单编号)[:：]?\s*([A-Za-z0-9*_\-]{6,30})"
)
_EFFECTIVE_RE = re.compile(
    r"(?:合同生效日|生效日期|保单生效日|保险期间自|生效日)[:：]?\s*" + _DATE
)
_INSURED_AMOUNT_RE = re.compile(
    r"(?:基本保险金额|保险金额|保额)[:：]?\s*" + _MAYBE_IS + r"\s*" + _CUR + r"?\s*" + _AMOUNT
)
_PREMIUM_RE = re.compile(
    r"(?:年交保险费|首年保险费|保险费合计|保险费(?!率)|保费合计|保费)"
    r"[:：]?\s*" + _MAYBE_IS + r"\s*" + _CUR + r"?\s*" + _AMOUNT
)
_COVER_TERM_RE = re.compile(
    r"(?:保险期间|保障期限|保险期限)[:：]?\s*(?:为|是)?\s*"
    r"(终身|至(\d{1,3})周岁?|至(\d{1,3})岁|(\d{1,2})年)"
)
_PAY_TERM_RE = re.compile(
    r"(?:交费期间|缴费期间|交费年限|缴费年限|交费期|缴费期)[:：]?\s*"
    r"(趸交|至(\d{1,3})周岁?|至(\d{1,3})岁|(\d{1,2})年)"
)

_NAME_STOP = (
    r"(?=被保险人|投保人|受益人|险种|保险|合同|身份|证件|性别|出生|年龄|联系|地址|"
    r"电话|手机|保费|保额|保险期间|交费|缴费|$|[\s,，。；;:：])"
)
_NAME = rf"([{_CJK}·]{{2,4}}?)"
_HOLDER_RE = re.compile(r"(?:投保人姓名|投保人)[:：]?\s*" + _NAME + _NAME_STOP)
_INSURED_NAME_RE = re.compile(r"(?:被保险人姓名|被保险人|被保人)[:：]?\s*" + _NAME + _NAME_STOP)

_SINGLE_RE = re.compile(r"趸交|一次性交清|一次性交纳|一次性缴费|一次交清|一次交费")
_MONTHLY_RE = re.compile(r"月交|月缴|按月交|按月缴")
_YEARLY_RE = re.compile(r"年交|年缴|按年交|按年缴")

#: 险种判断：顺序有意义（「意外医疗」算意外险、「重疾医疗」算重疾相关）
_TYPE_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("意外险", ("意外伤害", "意外险", "意外医疗", "意外")),
    ("重疾险", ("重大疾病", "重疾")),
    ("医疗险", ("百万医疗", "医疗", "住院", "门急诊")),
    ("寿险", ("定期寿险", "终身寿险", "寿险")),
    ("年金险", ("年金",)),
    ("分红险", ("分红",)),
    ("教育金", ("教育金", "教育保险", "少儿教育")),
    ("车险", ("机动车", "车险", "车辆")),
    ("财产险", ("家财", "家庭财产", "财产保险")),
)

_INSURER_PREFIX = ("本", "该", "此", "贵", "上述")


# ---------------------------------------------------------------------------
# 小解析器
# ---------------------------------------------------------------------------
def _amount(raw: str) -> Optional[float]:
    """千分位金额 → float；非法 / 不合理返回 None。"""
    try:
        value = float(raw.replace(",", ""))
    except (TypeError, ValueError):
        return None
    if value <= 0 or value > 1e10:
        return None
    return round(value, 2)


def _date_text(year: str, month: str, day: str) -> Optional[str]:
    try:
        return date(int(year), int(month), int(day)).isoformat()
    except ValueError:
        return None


def _company(text: str) -> Optional[str]:
    for match in _COMPANY_RE.findall(text):
        name = match.strip()
        if len(name) > 24 or name.startswith(_INSURER_PREFIX):
            continue
        return name
    return None


def _product(text: str) -> Optional[str]:
    match = _PRODUCT_LABEL_RE.search(text)
    if not match:
        return None
    value = match.group(1).strip()
    stop = _PRODUCT_STOP_RE.search(value)
    if stop:
        value = value[: stop.start()]
    value = value.strip(" ：:，,。;；\t")
    return value[:40] or None


def _insurance_type(product: Optional[str], text_without_company: str) -> Optional[str]:
    """先看产品名，再退回正文（已去掉公司名，避免「财产保险」误判成财产险）。"""
    for haystack in (product or "", text_without_company):
        if not haystack:
            continue
        for type_name, keywords in _TYPE_RULES:
            if any(word in haystack for word in keywords):
                return type_name
    return None


def _term(value: Optional[str], kind_hint: str) -> tuple[Optional[str], Optional[int]]:
    """把「终身 / 20年 / 至60岁」映射成 (枚举值, 数值)。

    ``kind_hint``：``coverage`` → 终身/固定年限/至某年龄；``payment`` → 趸交/固定年限/交至某年龄。
    """
    if not value:
        return None, None
    if value == "终身":
        return "终身", None
    if value.startswith("趸交"):
        return "趸交", None
    digits = re.search(r"(\d{1,3})", value)
    if not digits:
        return None, None
    number = int(digits.group(1))
    if "岁" in value or "周岁" in value:
        return ("至某年龄" if kind_hint == "coverage" else "交至某年龄"), number
    if "年" in value:
        return "固定年限", number
    return None, None


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------
def parse_policy(text: str) -> dict[str, Any]:
    """从一段文本里抽取保单候选字段（camelCase，与前端表单字段一致）。

    只返回**抽取到且通过校验**的字段；没抽到的键不出现（前端保持表单默认值）。
    """
    raw = text or ""
    if not raw.strip():
        return {}
    t = normalize(raw)

    result: dict[str, Any] = {}

    company = _company(t)
    if company:
        result["company"] = company
    text_without_company = t.replace(company, " ") if company else t

    product = _product(t)
    if product:
        result["productName"] = product

    insurance_type = _insurance_type(product, text_without_company)
    if insurance_type:
        result["insuranceType"] = insurance_type

    policy_no = _POLICY_NO_RE.search(t)
    if policy_no:
        result["policyNo"] = policy_no.group(1)

    effective = _EFFECTIVE_RE.search(t)
    if effective:
        value = _date_text(effective.group(1), effective.group(2), effective.group(3))
        if value:
            result["effectiveDate"] = value

    sum_match = _INSURED_AMOUNT_RE.search(t)
    if sum_match:
        value = _amount(sum_match.group(1))
        if value is not None:
            result["insuredAmount"] = value

    premium_match = _PREMIUM_RE.search(t)
    if premium_match:
        value = _amount(premium_match.group(1))
        if value is not None:
            result["premiumPerPeriod"] = value

    # 缴费方式：趸交优先
    if _SINGLE_RE.search(t):
        result["paymentTermType"] = "趸交"
        result["paymentFrequency"] = "年缴"
        result["paymentTermValue"] = None
    else:
        if _MONTHLY_RE.search(t):
            result["paymentFrequency"] = "月缴"
        elif _YEARLY_RE.search(t):
            result["paymentFrequency"] = "年缴"

    coverage = _COVER_TERM_RE.search(t)
    if coverage:
        term_type, term_value = _term(coverage.group(1), "coverage")
        if term_type:
            result["coverageTermType"] = term_type
            if term_value is not None:
                result["coverageTermValue"] = term_value

    payment = _PAY_TERM_RE.search(t)
    if payment:
        term_type, term_value = _term(payment.group(1), "payment")
        if term_type:
            result["paymentTermType"] = term_type
            if term_value is not None:
                result["paymentTermValue"] = term_value

    holder = _HOLDER_RE.search(t)
    if holder:
        result["policyholderName"] = holder.group(1)
    insured = _INSURED_NAME_RE.search(t)
    if insured:
        result["insuredName"] = insured.group(1)

    if policy_no:
        result["remark"] = f"保单号：{policy_no.group(1)}"

    return result


__all__ = ["normalize", "parse_policy"]
