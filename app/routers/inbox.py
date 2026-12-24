"""保单收件箱路由（``/api/inbox``，v1.11）。

流程：用户在 NAS 文件夹里丢 PDF → 后台定时扫描（或点「立即扫描」）→ 这里列出待确认条目 →
用户在网页上核对预填表单 → ``POST /items/{id}/import`` 建档并挂附件。

所有端点都挂在 ``_PROTECTED`` 下（访问密码守卫）。
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from ..deps import get_db
from ..schemas import InboxItemOut, InboxListOut, InboxScanOut, PolicyCreate, PolicyOut
from ..services import inbox_service

router = APIRouter(prefix="/api/inbox", tags=["inbox"])


@router.get("/items", response_model=InboxListOut)
def list_items(
    status: Optional[str] = Query(None, description="pending / imported / ignored / failed"),
    db: Session = Depends(get_db),
) -> InboxListOut:
    """列出收件箱条目（待确认排最前）。"""
    items = inbox_service.list_items(db, status)
    root = inbox_service.inbox_dir()
    return InboxListOut(
        items=[InboxItemOut(**inbox_service.to_dict(item)) for item in items],
        pending_count=inbox_service.pending_count(db),
        inbox_dir=str(root),
        inbox_exists=root.is_dir(),
    )


@router.post("/scan", response_model=InboxScanOut)
def scan(db: Session = Depends(get_db)) -> InboxScanOut:
    """立即扫描收件箱目录（同步执行，幂等）。识别 OCR 时可能需要几秒。"""
    return InboxScanOut(**inbox_service.scan(db))


@router.get("/items/{item_id}/file")
def item_file(item_id: str, db: Session = Depends(get_db)) -> FileResponse:
    """预览收件箱里的原 PDF（inline）。"""
    item, path = inbox_service.resolve_file(db, item_id)
    return FileResponse(
        str(path),
        media_type="application/pdf",
        filename=item.file_name,
        content_disposition_type="inline",
    )


@router.get("/items/{item_id}/meta")
def item_meta(item_id: str, db: Session = Depends(get_db)) -> dict[str, int]:
    """预览元信息：页数。"""
    return {"pageCount": inbox_service.page_count(db, item_id)}


@router.get("/items/{item_id}/pages/{page}")
def item_page(
    item_id: str,
    page: int,
    db: Session = Depends(get_db),
) -> Response:
    """把 PDF 第 ``page`` 页（0 基）渲染成 PNG，供页面内预览。"""
    image = inbox_service.render_page(db, item_id, page)
    return Response(content=image, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.post("/items/{item_id}/import", response_model=PolicyOut)
def import_item(
    item_id: str, payload: PolicyCreate, db: Session = Depends(get_db)
) -> PolicyOut:
    """按用户确认后的字段建档，并把原 PDF 挂成该保单的附件。"""
    return inbox_service.import_item(db, item_id, payload)


@router.post("/items/{item_id}/ignore", response_model=InboxItemOut)
def ignore_item(item_id: str, db: Session = Depends(get_db)) -> InboxItemOut:
    """忽略这条（不再提示，但保留记录、不动原文件）。"""
    item = inbox_service.set_status(db, item_id, "ignored")
    return InboxItemOut(**inbox_service.to_dict(item))


@router.post("/items/{item_id}/restore", response_model=InboxItemOut)
def restore_item(item_id: str, db: Session = Depends(get_db)) -> InboxItemOut:
    """把已忽略的条目恢复为待确认。"""
    item = inbox_service.set_status(db, item_id, "pending")
    return InboxItemOut(**inbox_service.to_dict(item))


@router.delete("/items/{item_id}")
def delete_item(item_id: str, db: Session = Depends(get_db)) -> dict[str, object]:
    """从收件箱列表移除记录（**不删除** NAS 文件夹里的 PDF）。"""
    inbox_service.delete_item(db, item_id)
    return {"ok": True}


__all__ = ["router"]
