"""执行集中迭代升级的数据库迁移（读取 sql/upgrade_iteration.sql）。

迁移脚本全部使用可重复执行写法：不删除、不重建任何表，不覆盖已有业务数据。
运行方式：python migrate.py
"""

import os
import sys

from db import get_connection


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MIGRATION_FILE = os.path.join(BASE_DIR, "sql", "upgrade_iteration.sql")


def _split_statements(sql_text):
    """把迁移脚本按分号拆分为单条语句；忽略 -- 注释行与空语句。"""
    lines = []
    for line in sql_text.splitlines():
        if line.strip().startswith("--"):
            continue
        lines.append(line)
    cleaned = "\n".join(lines)
    return [statement.strip() for statement in cleaned.split(";") if statement.strip()]


def run_migration():
    with open(MIGRATION_FILE, "r", encoding="utf-8") as migration_file:
        statements = _split_statements(migration_file.read())

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            for statement in statements:
                cursor.execute(statement)
                # 兼容 PREPARE / SELECT 之类可能返回结果集的语句，取走结果避免干扰后续执行。
                if cursor.description:
                    cursor.fetchall()
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return len(statements)


if __name__ == "__main__":
    try:
        count = run_migration()
    except Exception as exc:  # noqa: BLE001 - 迁移失败时给出清晰提示并以非零码退出
        print(f"数据库迁移失败：{exc}", file=sys.stderr)
        sys.exit(1)
    print(f"数据库迁移完成，共执行 {count} 条语句（可重复执行）。")
