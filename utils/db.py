import sqlite3
import os
from contextlib import contextmanager


def get_db_path(db_name: str, database_dir: str) -> str:
    """获取数据库 SQLite 文件路径"""
    db_file = os.path.join(database_dir, db_name, f"{db_name}.sqlite")
    if not os.path.exists(db_file):
        raise FileNotFoundError(f"Database file not found: {db_file}")
    return db_file


@contextmanager
def connect(db_name: str, database_dir: str):
    """创建 SQLite 连接上下文管理器"""
    db_path = get_db_path(db_name, database_dir)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def get_table_names(db_name: str, database_dir: str) -> list[str]:
    """获取数据库所有表名"""
    with connect(db_name, database_dir) as conn:
        cursor = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
        return [row[0] for row in cursor.fetchall()]


def get_column_info(db_name: str, database_dir: str, table_name: str) -> list[dict]:
    """获取表的列信息"""
    with connect(db_name, database_dir) as conn:
        cursor = conn.execute(f"PRAGMA table_info('{table_name}')")
        return [dict(row) for row in cursor.fetchall()]


def get_foreign_keys(db_name: str, database_dir: str, table_name: str) -> list[dict]:
    """获取表的外键信息"""
    with connect(db_name, database_dir) as conn:
        cursor = conn.execute(f"PRAGMA foreign_key_list('{table_name}')")
        return [dict(row) for row in cursor.fetchall()]
