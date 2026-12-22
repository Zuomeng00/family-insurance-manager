#!/usr/bin/env python3
"""新保单自动跑托管报告（离线脚本，不依赖服务在跑）。

用法（在项目根目录）::

    .venv/Scripts/python.exe scripts/report_auto.py              # 检查一次，有变化才生成
    .venv/Scripts/python.exe scripts/report_auto.py --watch 300  # 常驻：每 5 分钟查一次
    .venv/Scripts/python.exe scripts/report_auto.py --force      # 无视指纹，强制重出
    .venv/Scripts/python.exe scripts/report_auto.py --pdf        # 同时导 PDF（要求服务在跑、未开密码）
    .venv/Scripts/python.exe scripts/report_auto.py --db data/insurance.db --out D:/某目录

判定「要不要跑」不靠数保单，而是对 ``report_service.build_report()`` 的结果取 sha256
（去掉报告编号与生成时间，这俩每次都不一样）。因此下面任意一件事都会让指纹变化：

- 新增 / 删除 / 修改保单；
- 保单过了保障期、快到期（日期跨过去就会变）；
- 退保、补录保障责任、改测算参数、家庭成员变动。

**没变化就跳过**——定时任务每分钟跑也不会刷一堆重复文件。

输出：
- Word：``<输出目录>/<家庭名>-保障检视报告-<YYYYMMDD>.docx``（当天重复生成会覆盖）；
- PDF（``--pdf``）：同名 .pdf，由本机 Chrome/Edge 对 ``/#/report`` 页打印；
- 状态：``<数据库同目录>/<库名>.report_auto_state.json``，记录上次指纹与产物路径，删掉它等于「下次必重出」。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_DB = ROOT / "data" / "insurance.db"
#: 用户约定：成果默认放 D:\wordbuddy 国内\<项目名>\；非 Windows 回退到 data/reports
DEFAULT_OUT = Path(r"D:\wordbuddy 国内\保险整理工具\托管报告")
DEFAULT_URL = "http://127.0.0.1:8000"
STATE_SUFFIX = ".report_auto_state.json"

CHROME_CANDIDATES = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
)


# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------
def log(message: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {message}", flush=True)


def _reconfigure_stdout() -> None:
    """Windows 控制台默认 GBK，中文输出会乱码；有就统一成 UTF-8。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001 - 非 TTY / 老版本 Python 直接跳过
            pass


def default_out_dir() -> Path:
    r"""默认输出目录：优先 D:\wordbuddy 国内\保险整理工具\托管报告。"""
    if os.name == "nt":
        drive = Path(DEFAULT_OUT.drive + "\\") if DEFAULT_OUT.drive else None
        if drive is not None and drive.exists():
            return DEFAULT_OUT
    return ROOT / "data" / "reports"


def resolve_db(raw: str | None) -> Path:
    """数据库路径：--db > 环境变量 DB_PATH > 项目 data/insurance.db。"""
    if raw:
        path = Path(raw)
    elif os.environ.get("DB_PATH"):
        path = Path(os.environ["DB_PATH"])
    else:
        path = DEFAULT_DB
    if not path.is_absolute():
        path = (ROOT / path).resolve() if not path.exists() else path.resolve()
    return path


def safe_filename(text: str, fallback: str = "家庭") -> str:
    """去掉 Windows 文件名里不允许的字符。"""
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", (text or "").strip())
    cleaned = cleaned.strip(" ._")
    return cleaned or fallback


def find_chrome() -> str | None:
    for candidate in CHROME_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    return shutil.which("chrome") or shutil.which("google-chrome") or shutil.which("chromium")


def fingerprint_of(data: dict) -> str:
    """报告内容指纹：剔除每次都变的报告编号与生成时间。"""
    clone = json.loads(json.dumps(data, default=str, ensure_ascii=False))
    meta = clone.get("meta") or {}
    meta.pop("reportNo", None)
    meta.pop("generatedAt", None)
    payload = json.dumps(clone, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# 后端装载（DB_PATH 必须在 import app.* 之前设好）
# ---------------------------------------------------------------------------
def load_backend(db_path: Path):
    """把 app 指向指定数据库，补建缺失的表并跑增量迁移（幂等）。"""
    os.environ["DB_PATH"] = str(db_path)
    from sqlalchemy.orm import sessionmaker

    import app.models  # noqa: F401  # 注册 ORM 模型
    from app.database import Base, engine
    from app.services import report_docx, report_service

    Base.metadata.create_all(bind=engine)
    try:
        from app.main import _backfill_policy_insureds, _run_additive_migrations

        _run_additive_migrations()
        _backfill_policy_insureds()
    except Exception as exc:  # noqa: BLE001 - 旧库兼容问题不阻塞出报告
        log(f"迁移步骤跳过：{exc}")
    return engine, sessionmaker(bind=engine, autoflush=False, autocommit=False), report_service, report_docx


# ---------------------------------------------------------------------------
# 状态文件
# ---------------------------------------------------------------------------
def state_path_for(db_path: Path) -> Path:
    """状态文件按库名走：同目录放两个库（如真实库 + 演示库）也不会互相覆盖指纹。"""
    return db_path.with_name(db_path.name + STATE_SUFFIX)


def read_state(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - 文件不存在 / 损坏 → 当作没跑过
        return {}


def write_state(path: Path, state: dict) -> None:
    try:
        path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as exc:  # pragma: no cover - 状态写不了不影响本次产物
        log(f"写状态文件失败：{exc}")


# ---------------------------------------------------------------------------
# PDF（可选）
# ---------------------------------------------------------------------------
def export_pdf(url: str, target: Path, timeout: int = 120) -> tuple[bool, str]:
    """用本机 Chrome / Edge 对服务里的 ``/#/report`` 页面做一次打印。

    服务没起、或开了访问密码（会被拦到登录页）时返回 False + 原因，不抛异常。
    """
    base = url.rstrip("/")
    try:
        with urllib.request.urlopen(f"{base}/api/report", timeout=5) as resp:
            if resp.status != 200:
                return False, f"服务返回 HTTP {resp.status}"
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            return False, "服务开启了访问密码，自动导出 PDF 会被拦到登录页；请在页面里「打印 / 存为 PDF」"
        return False, f"服务返回 HTTP {exc.code}"
    except Exception as exc:  # noqa: BLE001 - 服务没起算正常情况
        return False, f"服务未启动（{base}）：{exc}"

    chrome = find_chrome()
    if not chrome:
        return False, "未找到 Chrome / Edge，无法导出 PDF"

    try:
        subprocess.run(
            [
                chrome,
                "--headless=new",
                "--disable-gpu",
                "--no-pdf-header-footer",
                f"--print-to-pdf={target}",
                "--virtual-time-budget=10000",
                f"{base}/#/report",
            ],
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"调用浏览器打印失败：{exc}"
    if target.exists() and target.stat().st_size > 1024:
        return True, "ok"
    return False, "浏览器没有产出 PDF（页面可能还没渲染完，稍后重试）"


# ---------------------------------------------------------------------------
# 单次检查 / 生成
# ---------------------------------------------------------------------------
def check_once(args, session_factory, report_service, report_docx, db_path: Path) -> bool:
    """返回是否真的生成了新报告。"""
    out_dir: Path = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    state_path = state_path_for(db_path)

    session = session_factory()
    try:
        data = report_service.build_report(session, date.today())
    finally:
        session.close()

    fingerprint = fingerprint_of(data)
    state = read_state(state_path)
    previous = state.get("fingerprint")
    if fingerprint == previous and not args.force:
        last = state.get("generatedAt", "?")
        log(f"无变化，跳过（上次生成 {last}）")
        return False

    reason = "首次生成" if not previous else ("强制重出" if args.force and fingerprint == previous else "数据有变化")
    family = safe_filename(data["meta"].get("familyName", "家庭"))
    stem = f"{family}-保障检视报告-{date.today():%Y%m%d}"
    target = out_dir / f"{stem}.docx"

    buffer = report_docx.build_document(data)
    payload = buffer.getvalue()
    try:
        target.write_bytes(payload)
    except PermissionError:
        # 文件被 Word 占用 → 换个带时间的名字，不丢这次生成
        fallback = out_dir / f"{stem}-{datetime.now():%H%M%S}.docx"
        fallback.write_bytes(payload)
        log(f"目标文件被占用，改存为：{fallback}")
        target = fallback

    overview = data["overview"]
    log(f"{reason} → 已生成 Word")
    log(f"    {target}（{len(payload) / 1024:.0f} KB）")
    log(f"    成员 {overview['memberCount']} 人 · 保单 {overview['policyCount']} 张 · 年化保费 {overview['annualPremium']:,.2f} 元")

    pdf_target: Path | None = None
    if args.pdf:
        pdf_target = target.with_suffix(".pdf")
        ok, message = export_pdf(args.url, pdf_target)
        if ok:
            log(f"    PDF：{pdf_target}")
        else:
            log(f"    PDF 未生成：{message}")
            pdf_target = None

    write_state(
        state_path,
        {
            "fingerprint": fingerprint,
            "generatedAt": datetime.now().isoformat(timespec="seconds"),
            "reportNo": data["meta"].get("reportNo"),
            "familyName": data["meta"].get("familyName"),
            "file": str(target),
            "pdf": str(pdf_target) if pdf_target else None,
            "policyCount": overview["policyCount"],
        },
    )
    return True


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="新保单自动跑托管报告：报告内容有变化就重新生成 Word（可同时导 PDF）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--db", default=None, help="SQLite 数据库路径（默认 data/insurance.db）")
    parser.add_argument("--out", default=None, help="输出目录（默认 D:\\wordbuddy 国内\\保险整理工具\\托管报告）")
    parser.add_argument("--force", action="store_true", help="无视指纹，强制重新生成")
    parser.add_argument("--pdf", action="store_true", help="同时导出 PDF（需要服务在跑，且未开启访问密码）")
    parser.add_argument("--url", default=DEFAULT_URL, help=f"服务地址（配合 --pdf，默认 {DEFAULT_URL}）")
    parser.add_argument("--watch", type=int, default=0, metavar="秒", help="常驻模式：每 N 秒检查一次（0 = 只跑一次）")
    return parser


def main(argv: list[str] | None = None) -> int:
    _reconfigure_stdout()
    args = build_parser().parse_args(argv)

    db_path = resolve_db(args.db)
    if not db_path.exists():
        log(f"找不到数据库：{db_path}")
        log("请确认路径（或用 --db 指定），或者先启动一次服务让数据库生成。")
        return 2
    args.out = Path(args.out) if args.out else default_out_dir()

    log(f"数据库：{db_path}")
    log(f"输出目录：{args.out}")
    if not args.out.exists():
        log("输出目录不存在，将在首次生成时创建")

    try:
        _engine, session_factory, report_service, report_docx = load_backend(db_path)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        return 1

    if args.watch <= 0:
        try:
            check_once(args, session_factory, report_service, report_docx, db_path)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            return 1
        return 0

    log(f"常驻模式：每 {args.watch} 秒检查一次（Ctrl+C 退出）")
    while True:
        try:
            check_once(args, session_factory, report_service, report_docx, db_path)
        except KeyboardInterrupt:
            log("收到中断，退出。")
            return 0
        except Exception:  # noqa: BLE001 - 常驻模式不能让一次异常把循环打断
            traceback.print_exc()
        try:
            time.sleep(args.watch)
        except KeyboardInterrupt:
            log("收到中断，退出。")
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
