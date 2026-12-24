"""保单收件箱（v1.11）。

场景：用户在 NAS 上把保单 PDF 丢进一个文件夹（默认 ``/app/inbox``，由 compose 挂载），
后台定时扫一遍 → 识别文字（PDF 文字层优先，扫描件走 OCR）→ 抽取候选字段 →
网页「保单收件箱」里带着预填表单出现 → 用户核对、保存 → 生成保单并把这份 PDF 挂成附件。

三条边界
--------
1. **不改动用户的文件**：收件箱里的 PDF 不移动、不删除、不重命名；应用只读取。
   建档时把 PDF 复制进应用自己的附件目录（``attachments_dir``）。
2. **识别结果只是候选**：``extracted_json`` 是「建议值」，必须经人确认才会落成保单；
   没识别出东西也照样入队，用户可手动填。
3. **同一份文件只入队一次**：按内容 sha256 去重（改名 / 复制一份再丢也认得出）。
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import re
import threading
from pathlib import Path
from typing import Any, Optional

from sqlalchemy.orm import Session

from ..config import settings
from ..errors import AppError
from ..models import InboxItem, Policy
from . import attachment_service, policy_parser, policy_service

logger = logging.getLogger(__name__)

#: 存进数据库的识别原文上限（字符）
MAX_RAW_TEXT = 12000
#: 文字层最多读多少页（「保险单」页常在第 3–6 页，前面是客户服务指南 / 目录）
MAX_TEXT_PAGES = 20
#: 文字层为空时，最多 OCR 几页（扫描件首页可能是封面 / 空白，前几页读不到东西很常见）
MAX_OCR_PAGES = 4
#: OCR 累计识别到这么多字符就停（够解析了，不必把整本扫完）
OCR_MIN_CHARS = 150
#: 文字层判定：去空白后至少这么多字符才算「有文字」
MIN_TEXT_CHARS = 20

#: 后台扫描与接口触发可能并发，串行化
_scan_lock = threading.Lock()
#: RapidOCR 引擎较重（模型 ~15MB），懒加载 + 加锁复用
_ocr_lock = threading.Lock()
_ocr_engine: Any = None


# ---------------------------------------------------------------------------
# 目录与文件
# ---------------------------------------------------------------------------
def inbox_dir() -> Path:
    return Path(settings.inbox_dir)


def _iter_pdfs(root: Path) -> list[Path]:
    """递归列出收件箱里的 PDF（跳过隐藏文件与 Office 临时文件），按路径排序保证顺序稳定。"""
    found: list[Path] = []
    try:
        for path in root.rglob("*"):
            try:
                if not path.is_file():
                    continue
            except OSError:
                continue
            if path.suffix.lower() != ".pdf":
                continue
            if path.name.startswith(".") or path.name.startswith("~$"):
                continue
            found.append(path)
    except OSError:
        logger.warning("读取收件箱目录失败：%s", root, exc_info=True)
    return sorted(found, key=lambda p: str(p).lower())


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _inside(root: Path, path: Path) -> bool:
    """防路径穿越：``path`` 必须落在 ``root`` 之内。"""
    try:
        resolved = path.resolve()
        base = root.resolve()
    except OSError:
        return False
    return resolved == base or base in resolved.parents


# ---------------------------------------------------------------------------
# 文字提取（文字层 → OCR）
# ---------------------------------------------------------------------------
def _ocr_engine_instance():
    global _ocr_engine
    if _ocr_engine is None:
        from rapidocr_onnxruntime import RapidOCR  # 延迟导入：不装 OCR 也能启动服务

        _ocr_engine = RapidOCR()
    return _ocr_engine


def _ocr_image(image) -> str:
    """对一张 PIL 图片做 OCR，返回按行拼接的文字。"""
    import numpy as np

    with _ocr_lock:
        result, _ = _ocr_engine_instance()(np.array(image))
    if not result:
        return ""
    return "\n".join(str(item[1]) for item in result)


def extract_text(path: Path) -> tuple[str, str]:
    """提取 PDF 文本。返回 ``(文字, 来源)``，来源 ∈ ``text`` / ``ocr`` / ``none``。

    - 先读文字层（电子保单直接能读）；
    - 文字层为空（扫描件）→ 渲染前两页跑 OCR；
    - 任何失败都返回 ``("", "none")``，不抛异常（单个坏文件不该让整次扫描失败）。
    """
    try:
        import pypdfium2 as pdfium
    except ImportError:  # pragma: no cover - 依赖缺失时降级
        logger.warning("缺少 pypdfium2，无法识别 PDF：%s", path.name)
        return "", "none"

    try:
        document = _open_document(path)
    except Exception:  # noqa: BLE001 - 损坏 / 加密的 PDF
        logger.warning("PDF 打不开（加密或损坏），跳过识别：%s", path.name)
        return "", "none"

    try:
        # 保单的「保险单」页常在第 3–6 页（前几页是客户服务指南 / 目录 / 投保须知），
        # 所以文字层多读几页；文字层读取几乎不花时间，真正的开销在 OCR。
        pages = [document[i] for i in range(min(len(document), MAX_TEXT_PAGES))]

        chunks: list[str] = []
        for page in pages:
            try:
                chunks.append(page.get_textpage().get_text_range())
            except Exception:  # noqa: BLE001
                continue
        text = "\n".join(c for c in chunks if c).strip()
        if len(re.sub(r"\s+", "", text)) >= MIN_TEXT_CHARS:
            return text, "text"

        # 文字层为空 → 当图片做 OCR；前几页可能空白，多试几页，够用了就提前停
        ocr_chunks: list[str] = []
        for page in pages[:MAX_OCR_PAGES]:
            try:
                image = page.render(scale=2.0).to_pil()
            except Exception:  # noqa: BLE001
                continue
            line = _ocr_image(image)
            if line:
                ocr_chunks.append(line)
                if len(re.sub(r"\s+", "", "\n".join(ocr_chunks))) >= OCR_MIN_CHARS:
                    break
        ocr_text = "\n".join(ocr_chunks).strip()
        if re.sub(r"\s+", "", ocr_text):
            return ocr_text, "ocr"
        logger.warning("PDF 未识别出文字（文字层为空，OCR 前 %d 页也无结果）：%s", MAX_OCR_PAGES, path.name)
        return "", "none"
    except ImportError:
        logger.warning("OCR 依赖缺失，%s 仅按文字层处理", path.name)
        return "", "none"
    except Exception:  # noqa: BLE001 - 识别异常不影响扫描流程
        logger.warning("识别失败：%s", path.name, exc_info=True)
        return "", "none"
    finally:
        try:
            document.close()
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------------------
# 扫描
# ---------------------------------------------------------------------------
def _create_item(db: Session, root: Path, path: Path, digest: str) -> InboxItem:
    """为一份新 PDF 建一条待确认记录（尽力识别，失败照样入队）。"""
    rel_path = path.relative_to(root).as_posix()
    try:
        size = path.stat().st_size
    except OSError:
        size = 0

    raw_text = ""
    source_kind = "none"
    error: Optional[str] = None

    if size > settings.max_attachment_size:
        error = f"文件超过 {settings.max_attachment_size // (1024 * 1024)}MB 上限，已跳过识别"
    else:
        try:
            raw_text, source_kind = extract_text(path)
        except Exception as exc:  # noqa: BLE001
            error = f"识别失败：{exc}"[:250]

    extracted = policy_parser.parse_policy(raw_text) if raw_text else {}

    item = InboxItem(
        file_name=path.name,
        rel_path=rel_path,
        file_hash=digest,
        file_size=size,
        status="failed" if error else "pending",
        source_kind=source_kind,
        extracted_json=json.dumps(extracted, ensure_ascii=False),
        raw_text=raw_text[:MAX_RAW_TEXT],
        error=error,
    )
    db.add(item)
    db.flush()
    return item


def scan(db: Session) -> dict[str, Any]:
    """扫描收件箱，把没见过的 PDF 入队。幂等：见过（按 sha256）的跳过。"""
    root = inbox_dir()
    summary: dict[str, Any] = {
        "inboxDir": str(root),
        "exists": root.is_dir(),
        "scanned": 0,
        "added": 0,
        "skipped": 0,
        "failed": 0,
    }
    if not root.is_dir():
        return summary

    with _scan_lock:
        known = {row[0] for row in db.query(InboxItem.file_hash).all()}
        for path in _iter_pdfs(root):
            summary["scanned"] += 1
            try:
                digest = file_sha256(path)
            except OSError:
                summary["failed"] += 1
                continue
            if digest in known:
                summary["skipped"] += 1
                continue
            item = _create_item(db, root, path, digest)
            known.add(digest)
            summary["added"] += 1
            if item.status == "failed":
                summary["failed"] += 1
        db.commit()
    return summary


def run_scan_safe() -> dict[str, Any]:
    """后台线程入口：自己开会话、自己兜异常，绝不外抛。"""
    from ..database import SessionLocal

    db = SessionLocal()
    try:
        return scan(db)
    except Exception:  # noqa: BLE001 - 后台任务不允许把异常抛给循环
        logger.warning("收件箱后台扫描失败", exc_info=True)
        return {}
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 查询 / 序列化
# ---------------------------------------------------------------------------
def _extracted_of(item: InboxItem) -> dict[str, Any]:
    try:
        data = json.loads(item.extracted_json or "{}")
        return data if isinstance(data, dict) else {}
    except (ValueError, TypeError):
        return {}


def to_dict(item: InboxItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "fileName": item.file_name,
        "relPath": item.rel_path,
        "status": item.status,
        "sourceKind": item.source_kind,
        "fileSize": item.file_size,
        "extracted": _extracted_of(item),
        "rawText": item.raw_text or "",
        "policyId": item.policy_id,
        "error": item.error,
        "createdAt": item.created_at,
        "updatedAt": item.updated_at,
    }


def list_items(db: Session, status: Optional[str] = None) -> list[InboxItem]:
    """列出收件箱条目：待确认的排最前，其次按入队时间倒序。"""
    query = db.query(InboxItem)
    if status:
        query = query.filter(InboxItem.status == status)
    rows = list(query.all())
    order = {"pending": 0, "failed": 1, "ignored": 2, "imported": 3}
    return sorted(rows, key=lambda r: (order.get(r.status, 9), -(r.created_at.timestamp() if r.created_at else 0)))


def pending_count(db: Session) -> int:
    return db.query(InboxItem).filter(InboxItem.status == "pending").count()


def _require_item(db: Session, item_id: str) -> InboxItem:
    item = db.get(InboxItem, item_id)
    if item is None:
        raise AppError(404, "NOT_FOUND", "收件箱记录不存在", {"itemId": item_id})
    return item


def resolve_file(db: Session, item_id: str) -> tuple[InboxItem, Path]:
    """返回 (记录, 磁盘路径)。路径必须仍在收件箱内，且文件确实存在。"""
    item = _require_item(db, item_id)
    root = inbox_dir()
    path = root / item.rel_path
    if not _inside(root, path) or not path.is_file():
        raise AppError(
            404,
            "INBOX_FILE_MISSING",
            "收件箱里已找不到这份 PDF（可能被移动或删除）",
            {"itemId": item_id, "relPath": item.rel_path},
        )
    return item, path


def _open_document(path: Path):
    """用 pypdfium2 打开 PDF；失败抛原始异常。

    有些保单 PDF 带权限保护但用户口令为空（打开时弹「已加密」），
    默认不给口令会被拒，所以失败后用空口令再试一次。
    """
    import pypdfium2 as pdfium

    try:
        return pdfium.PdfDocument(str(path))
    except Exception:
        return pdfium.PdfDocument(str(path), password="")


def _open_pdf(path: Path):
    """打开 PDF，失败抛 422（文件在、但已损坏 / 不是 PDF / 打不开）。"""
    try:
        return _open_document(path)
    except Exception as exc:  # noqa: BLE001
        raise AppError(422, "INVALID_FILE_TYPE", "这个文件不是可读的 PDF", {"relPath": str(path)}) from exc


def page_count(db: Session, item_id: str) -> int:
    """PDF 页数（预览分页用；读不出来按 1 页算）。"""
    _, path = resolve_file(db, item_id)
    try:
        document = _open_pdf(path)
    except AppError:
        return 1
    try:
        return max(1, len(document))
    finally:
        try:
            document.close()
        except Exception:  # noqa: BLE001
            pass


def render_page(db: Session, item_id: str, page: int, scale: float = 1.8) -> bytes:
    """把 PDF 的某一页渲染成 PNG。

    为什么不让浏览器用内置 PDF 阅读器预览：手机浏览器 / 无头环境里 iframe 嵌 PDF 经常空白，
    而「对照原文核对」是这个页面的核心动作，必须哪台设备都能看见。
    """
    _, path = resolve_file(db, item_id)
    document = _open_pdf(path)
    try:
        total = len(document)
        if page < 0 or page >= total:
            raise AppError(404, "NOT_FOUND", "页码超出范围", {"page": page, "total": total})
        image = document[page].render(scale=scale).to_pil()
        buffer = io.BytesIO()
        image.save(buffer, format="PNG", optimize=True)
        return buffer.getvalue()
    finally:
        try:
            document.close()
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------------------
# 建档 / 忽略 / 恢复 / 删除
# ---------------------------------------------------------------------------
def import_item(db: Session, item_id: str, payload) -> Any:
    """把一条收件箱记录变成保单，并把原 PDF 挂成该保单的附件。

    ``payload`` 是校验过的 ``PolicyCreate``（用户在预填表单上确认/修改后的结果）。
    顺序：**先校验文件与附件条件 → 再建保单 → 最后挂附件**，避免「保单建了、附件没挂上」。
    """
    item = _require_item(db, item_id)
    if item.status == "imported":
        raise AppError(
            409,
            "CONFLICT",
            "这条附件已经建过档了",
            {"itemId": item_id, "policyId": item.policy_id},
        )

    root = inbox_dir()
    src = root / item.rel_path
    if not _inside(root, src) or not src.is_file():
        raise AppError(
            404,
            "INBOX_FILE_MISSING",
            "收件箱里已找不到这份 PDF，无法挂为附件；请到保单页手动录入",
            {"itemId": item_id, "relPath": item.rel_path},
        )
    if src.stat().st_size > settings.max_attachment_size:
        raise AppError(
            413,
            "FILE_TOO_LARGE",
            f"PDF 超过附件大小上限（{settings.max_attachment_size // (1024 * 1024)}MB），无法挂载",
            {"itemId": item_id},
        )

    policy_out = policy_service.create_policy(db, payload)
    try:
        attachment_service.save_path_as_attachment(
            db, policy_out.id, str(src), item.file_name
        )
    except AppError as exc:
        raise AppError(
            exc.status_code,
            exc.code,
            f"保单已创建（{policy_out.id}），但附件未能挂载：{exc.message}",
            {"itemId": item_id, "policyId": policy_out.id},
        ) from exc

    item.status = "imported"
    item.policy_id = policy_out.id
    item.error = None
    db.commit()
    db.refresh(item)
    # 附件挂上后再取一次，保证返回的 attachmentCount 是最新的
    return policy_service.get_policy(db, policy_out.id)


def set_status(db: Session, item_id: str, status: str) -> InboxItem:
    """忽略 / 恢复（只改状态，不动原文件）。"""
    if status not in {"pending", "ignored"}:
        raise AppError(422, "VALIDATION_ERROR", "状态不合法", {"status": status})
    item = _require_item(db, item_id)
    if item.status == "imported":
        raise AppError(409, "CONFLICT", "已建档的记录不能再改状态", {"itemId": item_id})
    item.status = status
    db.commit()
    db.refresh(item)
    return item


def delete_item(db: Session, item_id: str) -> None:
    """从收件箱列表移除记录（**不删除**用户文件夹里的 PDF）。"""
    item = _require_item(db, item_id)
    db.delete(item)
    db.commit()


__all__ = [
    "delete_item",
    "page_count",
    "render_page",
    "extract_text",
    "file_sha256",
    "import_item",
    "inbox_dir",
    "list_items",
    "pending_count",
    "resolve_file",
    "run_scan_safe",
    "scan",
    "set_status",
    "to_dict",
]
