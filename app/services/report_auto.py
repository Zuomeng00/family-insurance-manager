"""自动生成托管报告（v1.11，容器内后台任务）。

容器里没有浏览器，所以这里只自动产出 **Word**；想存 PDF 仍到报告页点「打印 / 存为 PDF」。

触发条件与 ``scripts/report_auto.py`` 一致：对 ``build_report()`` 的结果取指纹
（剔除每次都变的报告编号与生成时间），**内容有变化才写文件**；
新增保单、到期、退保、补录责任、改测算参数都会让指纹变化。无变化直接跳过。
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, Optional

from sqlalchemy.orm import Session

from ..config import settings
from ..models import AppSetting
from . import report_docx, report_service

logger = logging.getLogger(__name__)

KEY_FP = "report.auto.fingerprint"
KEY_AT = "report.auto.generated_at"
KEY_FILE = "report.auto.file"
KEY_PATH = "report.auto.path"


def fingerprint_of(data: dict[str, Any]) -> str:
    """报告内容指纹：剔除报告编号与生成时间（这两个每次都不一样）。"""
    clone = json.loads(json.dumps(data, default=str, ensure_ascii=False))
    meta = clone.get("meta") or {}
    meta.pop("reportNo", None)
    meta.pop("generatedAt", None)
    payload = json.dumps(clone, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _safe_name(text: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", (text or "").strip()).strip(" ._")
    return cleaned or "家庭"


def _get(db: Session, key: str) -> Optional[str]:
    row = db.get(AppSetting, key)
    return row.value if row is not None else None


def _put(db: Session, key: str, value: str) -> None:
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=value))
    else:
        row.value = value


def run_once(db: Session, today: Optional[date] = None) -> Optional[str]:
    """检查并生成。返回生成的文件名；无变化返回 ``None``。

    只写 ``report_dir`` 下的一个 Word 文件（当天同名覆盖），不改其它任何数据。
    """
    data = report_service.build_report(db, today)
    fingerprint = fingerprint_of(data)
    if _get(db, KEY_FP) == fingerprint:
        return None

    out_dir = Path(settings.report_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    family = _safe_name(data["meta"].get("familyName", "家庭"))
    file_name = f"{family}-保障检视报告-{date.today():%Y%m%d}.docx"
    target = out_dir / file_name

    buffer = report_docx.build_document(data)
    target.write_bytes(buffer.getvalue())

    _put(db, KEY_FP, fingerprint)
    _put(db, KEY_AT, datetime.now().isoformat(timespec="seconds"))
    _put(db, KEY_FILE, file_name)
    _put(db, KEY_PATH, str(target))
    db.commit()
    logger.info("托管报告已自动生成：%s", target)
    return file_name


def run_once_safe() -> Optional[str]:
    """后台线程入口：自己开会话、吞异常。"""
    from ..database import SessionLocal

    db = SessionLocal()
    try:
        return run_once(db)
    except Exception:  # noqa: BLE001 - 后台任务不允许抛给循环
        logger.warning("自动生成托管报告失败", exc_info=True)
        return None
    finally:
        db.close()


def get_status(db: Session) -> dict[str, Any]:
    """给报告页展示的状态：是否开启、输出目录、最近一次生成的文件与时间。"""
    return {
        "enabled": bool(settings.report_auto),
        "reportDir": str(settings.report_dir),
        "fileName": _get(db, KEY_FILE),
        "generatedAt": _get(db, KEY_AT),
        "intervalSeconds": int(settings.report_auto_seconds),
    }


__all__ = [
    "fingerprint_of",
    "get_status",
    "run_once",
    "run_once_safe",
]
