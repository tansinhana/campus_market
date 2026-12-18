"""数据库连接配置。"""

import pymysql


DB_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "123456",
    "database": "campus_market",
    "charset": "utf8mb4",
    "cursorclass": pymysql.cursors.DictCursor,
    "autocommit": False,
}


def get_connection():
    """创建一条新的 PyMySQL 连接，查询结果以字典返回。"""
    return pymysql.connect(**DB_CONFIG)
