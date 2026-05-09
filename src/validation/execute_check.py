import sqlite3
import signal
from contextlib import contextmanager
from src.types import SyntheticItem
from utils.db import get_db_path


class TimeoutError(Exception):
    pass


@contextmanager
def _timeout_context(seconds: int):
    """SQL 执行超时控制（Unix only）"""
    if seconds <= 0:
        yield
        return

    def handler(signum, frame):
        raise TimeoutError(f"SQL execution timed out after {seconds}s")

    old = signal.signal(signal.SIGALRM, handler)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


class ExecuteChecker:
    def __init__(self, database_dir: str, timeout_seconds: int = 30):
        self.database_dir = database_dir
        self.timeout_seconds = timeout_seconds

    def check(self, item: SyntheticItem) -> tuple[bool, str]:
        """在 SQLite 中实际执行 SQL，返回 (是否成功, 错误信息)"""
        db_path = get_db_path(item.db_name, self.database_dir)

        try:
            with _timeout_context(self.timeout_seconds):
                conn = sqlite3.connect(db_path)
                conn.row_factory = sqlite3.Row
                try:
                    cursor = conn.execute(item.sql)
                    rows = cursor.fetchall()
                    if not rows:
                        return True, ""  # 空结果不算错误
                    return True, ""
                finally:
                    conn.close()
        except TimeoutError:
            return False, "Execution timed out"
        except sqlite3.OperationalError as e:
            return False, f"SQLite error: {e}"
        except sqlite3.IntegrityError as e:
            return False, f"Integrity error: {e}"
        except Exception as e:
            return False, f"Unexpected error: {e}"
