"""保单文本 → 候选字段（v1.11 收件箱用，纯函数、无 IO）。

输入是 **PDF 文字层** 或 **OCR 识别结果**，输出是一组「候选」字段：
直接喂给前端「新增保单」表单做预填，**必须经用户确认才会变成保单**。

为什么不直接入库
----------------
保单版式各家不同、OCR 还会认错字，字段级错误（保额少一位、日期差一天）一旦静默落库，
后面所有统计和缺口分析都跟着错。所以这里的定位永远是「帮用户少打字」，不是「替用户决定」。

抽取策略
--------
- 先做 ``normalize``：全角转半角、去掉汉字之间被 OCR 插入的空格、去掉数字之间的空格（**保留换行**）；
- 公司名：匹配后截掉「对 / 向 / 由 / 感谢」之类引导语（真实文本里常见
  「衷心地感谢您对众安在线财产保险股份有限公司」这种整句），只留机构名本体；
- 险种：先看产品名（优先取正文标题行，其次「险种名称：」标签），再看去掉公司名后的正文；
  **正文先删掉所有公司名**，否则「财产保险股份有限公司」会把医疗险判成财产险；
- 姓名：按「投保人 / 被保险人」角色分别收集候选——支持「标签：值」「表头换行」「上下文就近」
  三种版式，并过滤「信息 / 申请 / 批单号码」这类把栏目名当名字的误抓；
- 金额：保额优先「基本保险金额 / 保险金额」，意外险可退回「意外身故 … 金额」；
  保费优先「保险费合计 / 保费合计」（容忍「（小写）RMB」这类中间文字）；
- 日期：除「生效日期：」外，也认「保险期限 … 2026年05月10日 … 起」这种起保写法。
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
    t = (text or "").replace("\r\n", "\n").replace("\r", "\n").translate(_FULLWIDTH)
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
#: 公司名匹配里常见的引导语：取**最后一次**出现之后的片段（避免把整句当公司名）
_COMPANY_LEAD_CHARS = "对向由于感谢指"
_COMPANY_LEAD_WORDS = (
    "衷心地", "均指", "统称", "简称", "系指", "以下", "本", "该", "此", "贵", "上述", "经", "系", "是", "的",
)

_PRODUCT_LABEL_RE = re.compile(
    r"(?:险种名称|保险名称|产品名称|主险名称|计划名称|险种)[:：]\s*([^\n]{2,60})"
)
_PRODUCT_LABEL_PREFIXES = (
    "险种名称", "保险名称", "产品名称", "主险名称", "计划名称", "险种", "投保人", "被保险人",
    "被保人", "受益人", "保险期间", "保险期限", "交费期间", "缴费期间", "保险金额", "保险费",
    "保单号", "保险单号", "合同生效",
)
#: 标题行里出现这些词，说明不是产品名（是保单/条款/说明性文字）
_PRODUCT_BAD_WORDS = (
    "保单", "条款", "须知", "指南", "目录", "服务", "公司", "告知", "声明", "提示", "电子",
    "合同", "协议", "凭证", "回执", "发票", "批单", "申请书", "委托", "账户", "银行", "附页",
    "明细", "表格", "说明", "简介", "流程", "介绍", "电话", "传真", "网址", "www", "http",
    "投保单", "保全", "理赔", "退保", "签章", "签名", "签收", "保险人", "被保险人", "投保人",
    "受益人", "本栏", "空白", "机构", "分公司", "营销", "服务部", "业务",
    "app", "APP", "扫描", "二维码", "下载", "退还", "交纳", "支付", "咨询", "热线", "客服",
    "登录", "网站", "地址", "邮箱", "电话", "保险费", "保费", "保险金额", "保险期间",
    "保险期限", "生效", "合计", "首期", "每期", "费率", "非投资", "该项", "终止", "即告",
    "本条", "本款", "约定", "犹豫期", "退保", "给付", "投资连结", "应为", "是指",
)
#: 标题行里出现句读标点，说明是句子不是产品名
_PRODUCT_SENTENCE_PUNCT = ("。", "；", "，", ",", "、", "！", "？", "!", "?")
_PRODUCT_STOP_RE = re.compile(
    r"(?:保险期间|保障期限|交费期间|缴费期间|保险金额|保险费|合同生效|生效日期|"
    r"被保险人|投保人|保单号|保险单号|币值|币种|保单年度|缴费|交费)"
)
_POLICY_NO_RE = re.compile(
    r"(?:保险单号|保单号|保险合同编号|合同编号|保单号码|保险单编号)[:：]?\s*([A-Za-z0-9*_\-]{6,40})"
)
_EFFECTIVE_RE = re.compile(
    r"(?:合同生效日|生效日期|保单生效日|保险期间自|生效日|承保日期|起保日期)[:：]?\s*" + _DATE
)
#: 「2026年05月10日00时00分00秒 起」这类起保写法（常见于保险期限表）
_START_TIME_RE = re.compile(_DATE + r"[^\n]{0,12}?起")
_INSURED_AMOUNT_RE = re.compile(
    r"(?:基本保险金额|保险金额)[:：]?[ \t]*" + _MAYBE_IS + r"[ \t]*" + _CUR + r"?[ \t]*"
    + _AMOUNT + r"[ \t]*(万)?"
)
#: 意外险没有「保险金额」字样时，退回「意外身故 … 金额」
_ACCIDENT_DEATH_RE = re.compile(r"意外身故[^\n]{0,40}?(\d[\d,]{3,}(?:\.\d{1,2})?)(?!万)")
_BAO_E_RE = re.compile(
    r"保额[:：]?[ \t]*" + _MAYBE_IS + r"[ \t]*" + _CUR + r"?[ \t]*" + _AMOUNT + r"[ \t]*(万)?"
)
#: 医疗险：从「最高保险金额」表里取最大值（报销限额取 max，与托管报告口径一致）
_MEDICAL_HEADER = "最高保险金额"
#: 「保额」前面若出现这些词，多半是某项子责任的限额，不是主险保额
_BAO_E_BAD_BEFORE = (
    "医疗", "烧烫伤", "误食", "美容", "津贴", "骨折", "住院", "自费", "救护车", "接种",
    "风险", "减额", "付清", "现金价值",
)
_PREMIUM_TOTAL_RE = re.compile(
    r"(?:保险费合计|保费合计)[\s\S]{0,20}?" + _AMOUNT
)
_PREMIUM_RE = re.compile(
    r"(?:年交保险费|首年保险费|首期保险费|年缴保险费|保险费(?!率)|保费)"
    r"[:：]?\s*(?:为|是)?\s*(?:" + _CUR + r")?[^\d\n]{0,30}?" + _AMOUNT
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
    r"(?=被保险人|投保人|被保人|受益人|险种|保险|合同|身份|证件|性别|出生|年龄|联系|地址|"
    r"电话|手机|保费|保额|保险期间|交费|缴费|中国|户口|国籍|民族|婚姻|电子|邮箱|银行|账号|"
    r"账户|签名|签章|日期|关系|姓名|名称|信息|号码|申请|批单|职业|工作|单位|$|[\s,，。；;:：/\\|])"
)
_NAME = rf"([{_CJK}·]{{2,4}}?)"
#: 带冒号的标签式：「投保人：张三」「被保险人：李四」——冒号必须存在，否则会把句子里的词当人名
_HOLDER_RE = re.compile(r"(?:投保人姓名|投保人名称|投保人)[:：]\s*" + _NAME + _NAME_STOP)
_INSURED_NAME_RE = re.compile(r"(?:被保险人姓名|被保险人|被保人)[:：]\s*" + _NAME + _NAME_STOP)
#: 带「姓名」字样的无冒号式：「投保人姓名 赵子璇 性别 女」
_HOLDER_NAME_RE = re.compile(r"(?:投保人姓名|投保人名称)[:：]?\s*" + _NAME + _NAME_STOP)
_INSURED_NAME_LABEL_RE = re.compile(r"(?:被保险人姓名|被保人姓名|被保险人名称)[:：]?\s*" + _NAME + _NAME_STOP)
#: 无冒号式：「投保人 赵子璇 性别 女」——后面必须紧跟身份类关键词才认
_HOLDER_LOOSE_RE = re.compile(r"(?:投保人)\s*" + _NAME + r"(?=性别|出生|证件|身份证|中国|户口|$)")
_INSURED_LOOSE_RE = re.compile(r"(?:被保险人|被保人)\s*" + _NAME + r"(?=性别|出生|证件|身份证|中国|户口|$)")
#: 「姓名/名称：张三」「中文姓名：李四」——角色要看前面的上下文
_PLAIN_NAME_RE = re.compile(r"(?:中文姓名|姓名/名称|姓名)[:：]?\s*" + _NAME + _NAME_STOP)
#: 表头换行：「投保人姓名 证件类型 证件号码 手机号码\n张三 身份证 …」（姓名在下一行）
_TABLE_NAME_RE = re.compile(
    rf"(投保人|被保险人|被保人)姓名[^\n]{{0,40}}\n\s*(?:\d{{1,3}}[.、\s]+)?"
    rf"([{_CJK}·]{{2,4}}?)(?=身份证|证件|中国|户口|性别|出生|$|\s)"
)

#: 把栏目名 / 字段名当成人名的误抓，一律拒绝
_NAME_BAD_WORDS = (
    "信息", "姓名", "名称", "申请", "批单", "号码", "证件", "身份", "日期", "性别", "职业",
    "年龄", "关系", "法定", "指定", "有效", "期间", "金额", "保费", "保额", "电话", "手机",
    "地址", "合同", "保险", "保单", "投保", "被保", "受益", "客户", "本人", "其他", "详情",
    "表格", "签名", "盖章", "签章", "确认", "同意", "声明", "提示", "告知", "说明", "附件",
    "资料", "公司", "单位", "机构", "银行", "账号", "账户", "方式", "类型", "范围", "项目",
    "内容", "备注", "特别", "约定", "标准", "责任", "免除", "价值", "现金", "人民币", "电子",
    "中文", "英文", "拼音", "出生", "工作", "国籍", "民族", "婚姻", "选项", "代码", "编号",
    "有权", "可以", "变更", "处理", "承担", "缴纳", "交纳", "交付", "签字", "日期", "生效",
    "清单", "详见", "列表", "附件", "名单", "全体", "所有", "为准", "如为", "以下",
    "义务", "权利", "健康", "告知", "情况", "记录", "条款", "产品", "投保单", "保险金",
    "应为", "是指", "即告", "该项", "本条", "本款", "如果", "假如", "应当", "应该",
    "有权", "可以", "承担", "约定",
)

_SINGLE_RE = re.compile(r"一次性交清|一次性交纳|一次性缴费|一次交清|一次交费|趸交(?!额外|保险费|保费|费)")
_SINGLE_LABEL_RE = re.compile(
    r"(?:交费方式|缴费方式|交费类型|缴费类型|交费期间|缴费期间|交费年限|缴费年限|交费期|缴费期)"
    r"[:：]?\s*(?:为|是)?\s*趸交"
)
_MONTHLY_RE = re.compile(r"月交|月缴|按月交|按月缴")
_YEARLY_RE = re.compile(r"年交|年缴|按年交|按年缴")

#: 险种判断：顺序有意义（「意外医疗」算意外险、「重疾医疗」算重疾相关）
_TYPE_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("意外险", ("意外伤害", "意外险", "意外医疗", "意外")),
    ("重疾险", ("重大疾病", "重疾")),
    ("医疗险", ("百万医疗", "医疗保险", "医疗", "住院", "门急诊", "健康险")),
    ("寿险", ("定期寿险", "终身寿险", "寿险", "两全保险", "两全")),
    ("年金险", ("年金",)),
    ("分红险", ("分红",)),
    ("教育金", ("教育金", "教育保险", "少儿教育")),
    ("车险", ("机动车", "车险", "车辆")),
    ("财产险", ("家财", "家庭财产", "企业财产", "企财", "雇主责任", "公众责任", "财产一切险", "机器损坏")),
)
#: 正文兜底用的**强特征**词（避免「意外伤害医疗费用」把百万医疗险判成意外险）
_BODY_TYPE_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("意外险", ("意外伤害保险", "意外险", "意外伤害险")),
    ("重疾险", ("重大疾病保险", "重大疾病", "重疾险")),
    ("医疗险", ("医疗保险", "百万医疗", "住院医疗", "门急诊医疗")),
    ("寿险", ("定期寿险", "终身寿险", "寿险")),
    ("年金险", ("年金保险", "养老年金", "年金险")),
    ("分红险", ("分红险", "分红保险", "分红型")),
    ("教育金", ("教育金", "教育保险", "少儿教育")),
    ("车险", ("机动车保险", "车险", "机动车辆保险")),
    ("财产险", ("家庭财产保险", "家财险", "企业财产保险")),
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


def _clean_company(raw: str) -> str:
    """把「…对众安在线财产保险股份有限公司」这类整句截成机构名本体。"""
    name = raw.strip()
    cut = max(name.rfind(ch) for ch in _COMPANY_LEAD_CHARS)
    if cut >= 0:
        name = name[cut + 1:]
    changed = True
    while changed:
        changed = False
        for word in _COMPANY_LEAD_WORDS:
            if name.startswith(word) and len(name) - len(word) >= 8:
                name = name[len(word):]
                changed = True
    return name


def _company(text: str) -> Optional[str]:
    for match in _COMPANY_RE.findall(text):
        name = _clean_company(match)
        if not name or len(name) > 24 or len(name) < 6:
            continue
        if name.startswith(_INSURER_PREFIX):
            continue
        return name
    return None


def _strip_companies(text: str) -> str:
    """把所有「XX保险股份有限公司」整段删掉（判险种前用，防「财产保险」误判）。"""
    return _COMPANY_RE.sub(" ", text)


def _product(text: str) -> Optional[str]:
    """产品名：优先取正文前部的标题行，其次「险种名称：」之类的标签。"""
    for line in text.split("\n")[:150]:
        # 去掉私用区符号（Wingdings 项目符号  之类），保留句末标点供下面的句读判断
        s = re.sub(r"[\ue000-\uf8ff]", "", line).strip().lstrip("-—–·•* ").strip()
        for suffix in ("电子保险合同", "保险合同", "电子保单", "保险单", "保单"):
            if s.endswith(suffix) and len(s) - len(suffix) >= 4:
                s = s[: -len(suffix)].strip()
                break
        if not (6 <= len(s) <= 40):
            continue
        if "险" not in s:
            continue
        if s.startswith(_PRODUCT_LABEL_PREFIXES):
            continue
        if any(word in s for word in _PRODUCT_BAD_WORDS):
            continue
        if any(ch in s for ch in _PRODUCT_SENTENCE_PUNCT):
            continue
        if ":" in s or "：" in s:
            continue
        if s.count("(") != s.count(")"):
            continue
        if s.count("(") != s.count(")"):
            continue
        if re.match(r"^[\d(（的]", s) or re.search(r"\d+日", s):
            continue
        return s[:40]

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
    """先看产品名，再退回正文强特征词（公司名已剔除，避免「财产保险」误判成财产险）。

    正文兜底按**命中次数**打分而不是「先到先得」：医疗险的条款里也满是「重大疾病」，
    先到先得会把百万医疗判成重疾险。
    """
    if product:
        for type_name, keywords in _TYPE_RULES:
            if any(word in product for word in keywords):
                return type_name
    best: Optional[str] = None
    best_score = 0
    for type_name, keywords in _BODY_TYPE_RULES:
        score = sum(text_without_company.count(word) for word in keywords)
        if score > best_score:
            best, best_score = type_name, score
    return best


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


def _valid_name(name: str) -> bool:
    if not name or not re.fullmatch(rf"[{_CJK}·]{{2,4}}", name):
        return False
    return not any(word in name for word in _NAME_BAD_WORDS)


def _names(text: str) -> tuple[Optional[str], Optional[str]]:
    """分别取投保人 / 被保险人姓名；取不到返回 None。"""
    holder: Optional[str] = None
    insured: Optional[str] = None

    # 1) 直接标签：「投保人：张三」「被保险人：李四」；以及「投保人姓名 赵子璇 性别 女」
    for pattern, role in (
        (_HOLDER_RE, "holder"),
        (_HOLDER_NAME_RE, "holder"),
        (_INSURED_NAME_RE, "insured"),
        (_INSURED_NAME_LABEL_RE, "insured"),
        (_HOLDER_LOOSE_RE, "holder"),
        (_INSURED_LOOSE_RE, "insured"),
    ):
        for m in pattern.finditer(text):
            name = m.group(1)
            if not _valid_name(name):
                continue
            if role == "holder" and not holder:
                holder = name
            elif role == "insured" and not insured:
                insured = name
            if holder and insured:
                break

    # 2) 「姓名/名称：张三」「中文姓名：李四」——按上下文判断属于谁
    for m in _PLAIN_NAME_RE.finditer(text):
        name = m.group(1)
        if not _valid_name(name):
            continue
        ctx = text[max(0, m.start() - 160):m.start()]
        pos_h = max(ctx.rfind("投保人"), ctx.rfind("投保人信息"))
        pos_i = max(ctx.rfind("被保险人"), ctx.rfind("被保人"))
        if pos_i > pos_h and not insured:
            insured = name
        elif pos_h > pos_i and not holder:
            holder = name

    # 3) 表头换行：「投保人姓名 证件类型 …\n张三 身份证 …」
    for m in _TABLE_NAME_RE.finditer(text):
        role = "holder" if m.group(1) == "投保人" else "insured"
        name = m.group(2)
        if not _valid_name(name):
            continue
        if role == "holder" and not holder:
            holder = name
        elif role == "insured" and not insured:
            insured = name

    return holder, insured


def _with_wan(value: Optional[float], wan: Optional[str]) -> Optional[float]:
    if value is None:
        return None
    return value * 10000 if wan else value


def _medical_amount(text: str) -> Optional[float]:
    """医疗险：取「最高保险金额」表里最大的那个数（报销限额取 max）。"""
    idx = text.find(_MEDICAL_HEADER)
    if idx < 0:
        return None
    window = text[idx: idx + 6000]
    best: Optional[float] = None
    for raw in re.findall(r"\d[\d,]{4,}(?:\.\d{1,2})?", window):
        value = _amount(raw)
        if value is None or value < 10000:
            continue
        if best is None or value > best:
            best = value
    return best


def _insured_amount(text: str, insurance_type: Optional[str]) -> Optional[float]:
    """保额：医疗险取限额表最大值 → 基本保险金额 / 保险金额 → 意外险退回「意外身故 …」
    → 最后才认「保额」（前面带医疗/津贴等词的子责任限额不算）。"""
    if insurance_type == "医疗险":
        value = _medical_amount(text)
        if value is not None:
            return value
    m = _INSURED_AMOUNT_RE.search(text)
    if m:
        value = _with_wan(_amount(m.group(1)), m.group(2))
        if value is not None and value >= 1000:
            return value
    if insurance_type == "意外险":
        m = _ACCIDENT_DEATH_RE.search(text)
        if m:
            value = _amount(m.group(1))
            if value is not None:
                return value
    for m in _BAO_E_RE.finditer(text):
        before = text[max(0, m.start() - 14):m.start()]
        if any(word in before for word in _BAO_E_BAD_BEFORE):
            continue
        value = _with_wan(_amount(m.group(1)), m.group(2))
        if value is not None and value >= 1000:
            return value
    return None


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

    product = _product(t)
    if product:
        result["productName"] = product

    insurance_type = _insurance_type(product, _strip_companies(t))
    if insurance_type:
        result["insuranceType"] = insurance_type

    policy_no = _POLICY_NO_RE.search(t)
    if policy_no:
        result["policyNo"] = policy_no.group(1)

    effective = _EFFECTIVE_RE.search(t) or _START_TIME_RE.search(t)
    if effective:
        value = _date_text(effective.group(1), effective.group(2), effective.group(3))
        if value:
            result["effectiveDate"] = value

    amount = _insured_amount(t, insurance_type)
    if amount is not None:
        result["insuredAmount"] = amount

    premium_match = _PREMIUM_TOTAL_RE.search(t) or _PREMIUM_RE.search(t)
    if premium_match:
        value = _amount(premium_match.group(1))
        if value is not None:
            result["premiumPerPeriod"] = value

    # 缴费方式：带「趸交 / 一次性交清」字样才算趸交（不再全文扫「趸交」两字，避免条款里的假设句误判）
    if _SINGLE_LABEL_RE.search(t) or _SINGLE_RE.search(t):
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

    holder, insured = _names(t)
    if holder:
        result["policyholderName"] = holder
    if insured:
        result["insuredName"] = insured

    if policy_no:
        result["remark"] = f"保单号：{policy_no.group(1)}"

    return result


__all__ = ["normalize", "parse_policy"]
