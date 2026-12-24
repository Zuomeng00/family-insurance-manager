"""应用配置层。

从环境变量读取运行期配置（``DB_PATH`` / ``PORT``），并提供静态资源目录与
应用版本号等常量。使用 ``pydantic-settings`` 统一管理，便于本地与 Docker
两种运行方式共用同一套代码。
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

from . import __version__


class Settings(BaseSettings):
    """应用运行配置。

    字段与环境变量的映射关系（大小写不敏感）：

    - ``db_path``     ← ``DB_PATH``    （默认 ``./data/insurance.db``）
    - ``port``        ← ``PORT``       （默认 ``8000``）
    - ``static_dir``  ← ``STATIC_DIR`` （默认 ``static``）
    - ``attachments_dir``             ← ``ATTACHMENTS_DIR``              （默认 ``./data/attachments``）
    - ``max_attachment_size``         ← ``MAX_ATTACHMENT_SIZE``          （默认 ``20971520``，即 20MB）
    - ``max_attachments_per_policy``  ← ``MAX_ATTACHMENTS_PER_POLICY``   （默认 ``10``）
    - ``notification_scheduler``      ← ``NOTIFICATION_SCHEDULER``       （默认 ``true``）
    - ``auth_session_days``           ← ``AUTH_SESSION_DAYS``            （默认 ``30``）
    - ``auth_disabled``               ← ``AUTH_DISABLED``                （默认 ``false``；忘记密码的兜底开关）
    - ``inbox_dir`` / ``inbox_scheduler`` / ``inbox_scan_seconds``  ← ``INBOX_DIR`` 等（v1.11 收件箱）
    - ``report_auto`` / ``report_dir`` / ``report_auto_seconds``    ← ``REPORT_AUTO`` 等（v1.11 自动报告）
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # 应用元信息
    app_name: str = "家庭保险整理工具"
    app_version: str = __version__

    # SQLite 数据库文件路径（相对项目根目录或绝对路径）
    db_path: str = "./data/insurance.db"

    # uvicorn 监听端口
    port: int = 8000

    # 前端静态资源目录
    static_dir: str = "static"

    # ---- v1.2 电子保单附件 ----
    # 附件落盘目录（默认与 SQLite 同源落在 ./data/ 下，Docker 只需挂一个卷即可持久化）
    attachments_dir: str = "./data/attachments"
    # 单个附件大小上限（字节），默认 20MB
    max_attachment_size: int = 20 * 1024 * 1024
    # 单张保单的附件数量上限，默认 10
    max_attachments_per_policy: int = 10

    # ---- v1.8 消息通知 ----
    # 是否启用「每日提醒」后台任务（关掉后仍可手动点「发送测试」，便于排障）
    notification_scheduler: bool = True

    # ---- v1.11 保单收件箱（NAS 文件夹自动扫描）----
    # 挂载到容器里的保单文件夹（只读即可）；不存在时扫描直接跳过、不报错
    inbox_dir: str = "./inbox"
    # 是否启用后台定时扫描（关掉后仍可在收件箱页点「立即扫描」）
    inbox_scheduler: bool = True
    # 后台扫描间隔（秒）
    inbox_scan_seconds: int = 60

    # ---- v1.11 自动出托管报告 ----
    # 报告内容有变化时自动生成 Word（写到 report_dir），无变化跳过
    report_auto: bool = True
    # 自动报告产出目录（默认与数据库同在 /app/data 下，挂载一个卷就能在 NAS 上看到）
    report_dir: str = "./data/reports"
    # 自动检查间隔（秒）
    report_auto_seconds: int = 300

    # ---- v1.9 访问密码 ----
    # 登录态有效期（天）：Cookie 与 token 同时生效，每次登录重新计算
    auth_session_days: int = 30
    # 兜底开关：设为 true 时**忽略**已设置的密码（忘了密码时改一行重启即可进入）
    auth_disabled: bool = False

    @property
    def database_url(self) -> str:
        """返回 SQLAlchemy 使用的数据库连接串。"""
        return f"sqlite:///{self.db_path}"


# 全局单例配置对象
settings = Settings()
