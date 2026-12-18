"""数据库连接配置：本地默认 MySQL，云端优先读取环境变量。"""

import os
from urllib.parse import urlparse, unquote
import pymysql


def _build_db_config():
    url = os.environ.get("DATABASE_URL") or os.environ.get("MYSQL_URL")
    if url:
        if url.startswith("mysql+pymysql://"):
            url = "mysql://" + url[len("mysql+pymysql://"):]
        parsed = urlparse(url)
        return {
            "host": parsed.hostname or "localhost",
            "port": parsed.port or 3306,
            "user": unquote(parsed.username) if parsed.username else "root",
            "password": unquote(parsed.password) if parsed.password else "",
            "database": (parsed.path or "/").lstrip("/") or "campus_market",
            "charset": "utf8mb4",
            "cursorclass": pymysql.cursors.DictCursor,
            "autocommit": False,
        }

    config = {
        "host": os.environ.get("MYSQL_HOST", "localhost"),
        "port": int(os.environ.get("MYSQL_PORT", "3306")),
        "user": os.environ.get("MYSQL_USER", "root"),
        "password": os.environ.get("MYSQL_PASSWORD", "123456"),
        "database": os.environ.get(
            "MYSQL_DATABASE",
            os.environ.get("MYSQL_DB", "campus_market"),
        ),
        "charset": "utf8mb4",
        "cursorclass": pymysql.cursors.DictCursor,
        "autocommit": False,
    }

    ssl_ca = os.environ.get("MYSQL_SSL_CA")
    if ssl_ca:
        config["ssl_ca"] = ssl_ca
        config["ssl_verify_cert"] = False
        config["ssl_verify_identity"] = False

    return config


DB_CONFIG = _build_db_config()


def get_connection():
    """创建一条新的 PyMySQL 连接，查询结果以字典返回。"""
    return pymysql.connect(**DB_CONFIG)
