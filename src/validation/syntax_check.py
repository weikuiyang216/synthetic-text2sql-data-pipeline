import sqlparse
from sqlparse.sql import Identifier, IdentifierList
from sqlparse.tokens import Keyword, DML, Name
from src.types import SyntheticItem, SchemaInfo
from utils.db import get_table_names, get_column_info


class SyntaxChecker:
    def __init__(self, database_dir: str):
        self.database_dir = database_dir

    def check(self, item: SyntheticItem) -> tuple[bool, str]:
        """返回 (是否通过, 错误信息)"""
        # 1. 非空检查
        if not item.sql or not item.sql.strip():
            return False, "Empty SQL"

        # 2. sqlparse 解析
        try:
            parsed = sqlparse.parse(item.sql)
            if not parsed:
                return False, "SQL parse returned empty"
            statement = parsed[0]
        except Exception as e:
            return False, f"Parse error: {e}"

        # 3. 检查是否有有效 token
        if not statement.tokens:
            return False, "No SQL tokens found"

        # 4. 检查是否以 DML 语句开头（SELECT）
        dml_found = False
        for token in statement.tokens:
            if token.ttype in (DML, Keyword) or (
                hasattr(token, 'value') and token.value.upper().startswith("SELECT")
            ):
                dml_found = True
                break

        if not dml_found:
            return False, "Not a SELECT statement"

        return True, ""


def extract_table_names(sql: str) -> list[str]:
    """从 SQL 中提取引用的表名"""
    parsed = sqlparse.parse(sql)
    if not parsed:
        return []
    statement = parsed[0]
    tables = []
    _walk_tables(statement, tables)
    return list(set(tables))


def _walk_tables(token, tables: list[str]):
    """递归遍历 token 树提取表名"""
    if token.is_group:
        for child in token.tokens:
            _walk_tables(child, tables)

    if isinstance(token, Identifier):
        tables.append(token.get_real_name())
    elif isinstance(token, IdentifierList):
        for ident in token.get_identifiers():
            if hasattr(ident, 'get_real_name'):
                tables.append(ident.get_real_name())


def verify_tables_exist(sql: str, db_name: str, database_dir: str) -> tuple[bool, str]:
    """验证 SQL 中引用的表是否在数据库中存在"""
    try:
        sql_tables = extract_table_names(sql)
        db_tables = get_table_names(db_name, database_dir)
        db_tables_lower = {t.lower() for t in db_tables}

        for t in sql_tables:
            if t and t.lower() not in db_tables_lower:
                return False, f"Table not found: {t}"

        return True, ""
    except Exception as e:
        return False, f"Table verification error: {e}"
