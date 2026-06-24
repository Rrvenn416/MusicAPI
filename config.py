"""应用配置文件

所有敏感信息通过环境变量读取，生产环境请勿硬编码。

支持 .env 文件（需要 python-dotenv）和环境变量。
"""

import os

# 尝试加载 .env 文件
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))
except ImportError:
    pass


class Config:
    """应用配置"""

    # ===== 数据库配置 =====
    DB_HOST = os.environ.get("DB_HOST", "localhost")
    DB_USER = os.environ.get("DB_USER", "root")
    DB_PASSWORD = os.environ.get("DB_PASSWORD", "")
    DB_NAME = os.environ.get("DB_NAME", "musicapi")
    DB_CHARSET = os.environ.get("DB_CHARSET", "utf8mb4")

    # ===== Flask 配置 =====
    SECRET_KEY = os.environ.get("SECRET_KEY", "change-me-in-production")
    HOST = os.environ.get("HOST", "0.0.0.0")
    PORT = int(os.environ.get("PORT", "5000"))
    DEBUG = os.environ.get("DEBUG", "false").lower() == "true"

    # ===== 管理员配置 =====
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")

    # ===== SMTP 邮件配置 =====
    SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.qq.com")
    SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
    SMTP_USER = os.environ.get("SMTP_USER", "")
    SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
    SMTP_FROM_NAME = os.environ.get("SMTP_FROM_NAME", "MusicAPI")

    # ===== Cookie 文件路径 =====
    COOKIE_FILE = os.environ.get("COOKIE_FILE", "cookie.txt")

    # ===== 下载目录 =====
    DOWNLOADS_DIR = os.environ.get("DOWNLOADS_DIR", "downloads")

    # ===== CORS 配置 =====
    CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "*")

    # ===== KukeChat Bot 配置（可选） =====
    KUKE_BOT_KEY = os.environ.get("KUKE_BOT_KEY", "")


# 全局配置实例
config = Config()