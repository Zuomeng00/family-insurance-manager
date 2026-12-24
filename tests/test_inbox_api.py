"""保单收件箱 API 测试（v1.11）。

流程覆盖：扫描入队 → 幂等 / 按内容去重 → 预览 → 建档（保单 + 附件）→ 忽略 / 恢复 / 删除。
OCR / 真实 PDF 解析用 monkeypatch 替身，避免测试依赖 OCR 模型与大文件。
"""

from __future__ import annotations

import pytest

from app.config import settings
from app.enums import Gender, Relation
from app.models import InboxItem, PolicyAttachment
from app.services import inbox_service, policy_parser

PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
SAMPLE_TEXT = """中国平安人寿保险股份有限公司
保险合同编号：P090000012345678
投保人：张三
被保险人：张三
险种名称：平安福终身寿险（2023）
保险期间：终身
交费期间：20年
保险金额：人民币 300,000.00 元
保险费：人民币 12,000.00 元（年交）
合同生效日：2023年06月01日
"""

PAYLOAD = {
    "company": "中国平安人寿保险股份有限公司",
    "insuranceType": "寿险",
    "productName": "平安福终身寿险（2023）",
    "policyholderId": "m1",
    "insuredIds": ["m1"],
    "primaryInsuredId": "m1",
    "effectiveDate": "2023-06-01",
    "coverageTermType": "终身",
    "paymentTermType": "固定年限",
    "paymentTermValue": 20,
    "paymentFrequency": "年缴",
    "premiumPerPeriod": 12000,
    "insuredAmount": 300000,
}


@pytest.fixture()
def inbox_dir(tmp_path, monkeypatch):
    target = tmp_path / "inbox"
    target.mkdir()
    monkeypatch.setattr(settings, "inbox_dir", str(target), raising=False)
    return target


@pytest.fixture()
def member(member_factory):
    member_factory(
        id="m1", name="张三", relation=Relation.self_,
        birth_date=__import__("datetime").date(1985, 1, 1), gender=Gender.male,
    )


@pytest.fixture()
def fake_text(monkeypatch):
    """让扫描直接读到固定文本，不走真实 PDF/OCR。"""

    def _extract(path):
        return SAMPLE_TEXT, "text"

    monkeypatch.setattr(inbox_service, "extract_text", _extract)


def _put_pdf(root, name="policy.pdf", content=PDF_BYTES):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


# ---------------------------------------------------------------------------
# 扫描
# ---------------------------------------------------------------------------
def test_scan_missing_dir_is_not_an_error(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "inbox_dir", str(tmp_path / "not-exist"), raising=False)
    response = client.post("/api/inbox/scan")
    assert response.status_code == 200
    body = response.json()
    assert body["exists"] is False
    assert body["scanned"] == 0


def test_scan_creates_pending_item_with_extracted_fields(client, inbox_dir, fake_text, member):
    _put_pdf(inbox_dir, "平安福.pdf")
    summary = client.post("/api/inbox/scan").json()
    assert summary["added"] == 1 and summary["failed"] == 0

    listing = client.get("/api/inbox/items").json()
    assert listing["pendingCount"] == 1
    item = listing["items"][0]
    assert item["fileName"] == "平安福.pdf"
    assert item["status"] == "pending"
    assert item["sourceKind"] == "text"
    assert item["extracted"]["company"] == "中国平安人寿保险股份有限公司"
    assert item["extracted"]["premiumPerPeriod"] == 12000.0
    assert item["extracted"]["insuredName"] == "张三"
    assert "平安福" in item["rawText"]


def test_scan_is_idempotent_and_dedupes_by_content(client, inbox_dir, fake_text, member):
    _put_pdf(inbox_dir, "a.pdf")
    assert client.post("/api/inbox/scan").json()["added"] == 1

    second = client.post("/api/inbox/scan").json()
    assert second["added"] == 0 and second["skipped"] == 1

    # 同样的内容换个文件名再丢一份 → 仍然跳过（按内容 sha256 去重）
    _put_pdf(inbox_dir, "b.pdf")
    third = client.post("/api/inbox/scan").json()
    assert third["added"] == 0 and third["skipped"] == 2
    assert len(client.get("/api/inbox/items").json()["items"]) == 1


def test_scan_recurses_subfolders_and_ignores_non_pdf(client, inbox_dir, fake_text, member):
    _put_pdf(inbox_dir, "2026/平安.pdf")
    (inbox_dir / "说明.txt").write_text("不是 PDF", encoding="utf-8")
    (inbox_dir / "~$临时.pdf").write_bytes(PDF_BYTES)
    summary = client.post("/api/inbox/scan").json()
    assert summary["scanned"] == 1 and summary["added"] == 1
    item = client.get("/api/inbox/items").json()["items"][0]
    assert item["relPath"] == "2026/平安.pdf"


def test_scan_without_recognized_text_still_pending(client, inbox_dir, member, monkeypatch):
    monkeypatch.setattr(inbox_service, "extract_text", lambda p: ("", "none"))
    _put_pdf(inbox_dir, "scan.pdf")
    client.post("/api/inbox/scan")
    item = client.get("/api/inbox/items").json()["items"][0]
    assert item["status"] == "pending"
    assert item["sourceKind"] == "none"
    assert item["extracted"] == {}


def test_scan_oversize_marks_failed(client, inbox_dir, member, monkeypatch):
    monkeypatch.setattr(settings, "max_attachment_size", 10, raising=False)
    monkeypatch.setattr(inbox_service, "extract_text", lambda p: (SAMPLE_TEXT, "text"))
    _put_pdf(inbox_dir, "big.pdf")
    summary = client.post("/api/inbox/scan").json()
    assert summary["added"] == 1 and summary["failed"] == 1
    item = client.get("/api/inbox/items").json()["items"][0]
    assert item["status"] == "failed"
    assert item["error"] and "超过" in item["error"]


# ---------------------------------------------------------------------------
# 预览 / 建档
# ---------------------------------------------------------------------------
def test_file_endpoint_returns_pdf(client, inbox_dir, fake_text, member):
    _put_pdf(inbox_dir, "p.pdf")
    client.post("/api/inbox/scan")
    item_id = client.get("/api/inbox/items").json()["items"][0]["id"]

    response = client.get(f"/api/inbox/items/{item_id}/file")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")


def test_import_creates_policy_and_attaches_pdf(client, inbox_dir, fake_text, member, attachments_dir, db_session):
    _put_pdf(inbox_dir, "平安福.pdf")
    client.post("/api/inbox/scan")
    item_id = client.get("/api/inbox/items").json()["items"][0]["id"]

    response = client.post(f"/api/inbox/items/{item_id}/import", json=PAYLOAD)
    assert response.status_code == 200, response.text
    policy = response.json()
    assert policy["productName"] == "平安福终身寿险（2023）"
    assert policy["company"] == "中国平安人寿保险股份有限公司"
    assert policy["annualizedPremium"] == 12000.0
    assert policy["attachmentCount"] == 1

    # 附件行 + 磁盘文件都在
    rows = db_session.query(PolicyAttachment).all()
    assert len(rows) == 1 and rows[0].file_name == "平安福.pdf"
    assert (attachments_dir / rows[0].stored_name).is_file()

    # 记录状态变成已建档并指向新保单
    item = client.get("/api/inbox/items").json()["items"][0]
    assert item["status"] == "imported"
    assert item["policyId"] == policy["id"]
    assert client.get("/api/inbox/items").json()["pendingCount"] == 0

    # 源文件还在（不移动用户文件）
    assert (inbox_dir / "平安福.pdf").is_file()


def test_import_twice_returns_409(client, inbox_dir, fake_text, member, attachments_dir):
    _put_pdf(inbox_dir, "p.pdf")
    client.post("/api/inbox/scan")
    item_id = client.get("/api/inbox/items").json()["items"][0]["id"]
    assert client.post(f"/api/inbox/items/{item_id}/import", json=PAYLOAD).status_code == 200

    again = client.post(f"/api/inbox/items/{item_id}/import", json=PAYLOAD)
    assert again.status_code == 409
    assert again.json()["code"] == "CONFLICT"


def test_import_rejects_invalid_payload(client, inbox_dir, fake_text, member):
    _put_pdf(inbox_dir, "p.pdf")
    client.post("/api/inbox/scan")
    item_id = client.get("/api/inbox/items").json()["items"][0]["id"]

    bad = dict(PAYLOAD, premiumPerPeriod=0)
    response = client.post(f"/api/inbox/items/{item_id}/import", json=bad)
    assert response.status_code == 422
    # 校验失败不应留下任何记录
    item = client.get("/api/inbox/items").json()["items"][0]
    assert item["status"] == "pending"


def test_import_when_source_file_gone(client, inbox_dir, fake_text, member):
    path = _put_pdf(inbox_dir, "p.pdf")
    client.post("/api/inbox/scan")
    item_id = client.get("/api/inbox/items").json()["items"][0]["id"]
    path.unlink()

    response = client.post(f"/api/inbox/items/{item_id}/import", json=PAYLOAD)
    assert response.status_code == 404
    assert response.json()["code"] == "INBOX_FILE_MISSING"
    assert client.get("/api/inbox/items").json()["items"][0]["status"] == "pending"


# ---------------------------------------------------------------------------
# 忽略 / 恢复 / 删除
# ---------------------------------------------------------------------------
def test_ignore_restore_delete(client, inbox_dir, fake_text, member):
    _put_pdf(inbox_dir, "p.pdf")
    client.post("/api/inbox/scan")
    item_id = client.get("/api/inbox/items").json()["items"][0]["id"]

    ignored = client.post(f"/api/inbox/items/{item_id}/ignore")
    assert ignored.status_code == 200 and ignored.json()["status"] == "ignored"
    assert client.get("/api/inbox/items").json()["pendingCount"] == 0

    restored = client.post(f"/api/inbox/items/{item_id}/restore")
    assert restored.json()["status"] == "pending"

    deleted = client.delete(f"/api/inbox/items/{item_id}")
    assert deleted.status_code == 200
    assert client.get("/api/inbox/items").json()["items"] == []
    # 删除记录不影响原文件
    assert (inbox_dir / "p.pdf").is_file()


def test_unknown_item_returns_404(client):
    assert client.get("/api/inbox/items/inb_nope/file").status_code == 404
    assert client.post("/api/inbox/items/inb_nope/ignore").status_code == 404


# ---------------------------------------------------------------------------
# 鉴权
# ---------------------------------------------------------------------------
def test_inbox_requires_password(client, db_session):
    from app.services import auth_service

    auth_service.set_password(db_session, "secret123")
    auth_service.set_enabled(db_session, True)
    db_session.commit()

    assert client.get("/api/inbox/items").status_code == 401
    assert client.post("/api/inbox/scan").status_code == 401


# ---------------------------------------------------------------------------
# 页面预览（后端渲染 PNG）
# ---------------------------------------------------------------------------
def _write_image_pdf(path):
    """用 Pillow 造一份真实可渲染的 PDF（1 页）。"""
    from PIL import Image

    Image.new("RGB", (220, 140), "white").save(path, "PDF")


def test_preview_meta_and_page_image(client, inbox_dir, member, monkeypatch):
    monkeypatch.setattr(inbox_service, "extract_text", lambda p: ("", "none"))
    _write_image_pdf(inbox_dir / "doc.pdf")
    client.post("/api/inbox/scan")
    item_id = client.get("/api/inbox/items").json()["items"][0]["id"]

    meta = client.get(f"/api/inbox/items/{item_id}/meta")
    assert meta.status_code == 200 and meta.json()["pageCount"] == 1

    page = client.get(f"/api/inbox/items/{item_id}/pages/0")
    assert page.status_code == 200
    assert page.headers["content-type"] == "image/png"
    assert page.content[:8] == b"\x89PNG\r\n\x1a\n"

    beyond = client.get(f"/api/inbox/items/{item_id}/pages/3")
    assert beyond.status_code == 404


def test_preview_page_for_broken_pdf_returns_422(client, inbox_dir, member, monkeypatch):
    monkeypatch.setattr(inbox_service, "extract_text", lambda p: ("", "none"))
    _put_pdf(inbox_dir, "broken.pdf")  # 只有 %PDF 头，不是有效 PDF
    client.post("/api/inbox/scan")
    item_id = client.get("/api/inbox/items").json()["items"][0]["id"]
    response = client.get(f"/api/inbox/items/{item_id}/pages/0")
    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_FILE_TYPE"
