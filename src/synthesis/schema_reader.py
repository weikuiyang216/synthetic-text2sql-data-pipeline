import json
from pathlib import Path
from src.types import SchemaInfo, TableInfo, ColumnInfo
from utils.db import get_table_names, get_column_info, get_foreign_keys


def _load_tables_json(path: str) -> dict:
    """加载 Spider tables.json，构建 db_name -> column_info 的索引"""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    db_index = {}
    for entry in data:
        db_name = entry.get("db_id", "")
        if db_name not in db_index:
            db_index[db_name] = []
        db_index[db_name].append(entry)
    return db_index


def read_schema(db_name: str, database_dir: str, tables_path: str | None = None) -> SchemaInfo:
    """读取指定数据库的完整 Schema"""
    schema = SchemaInfo(db_name=db_name)

    # 加载 tables.json 索引（含主键/外键标注）
    tables_json_index = {}
    if tables_path and Path(tables_path).exists():
        tables_json_index = _load_tables_json(tables_path)

    table_names = get_table_names(db_name, database_dir)
    # 获取 Spider 标注信息
    spider_entries = tables_json_index.get(db_name, [])

    for tname in table_names:
        columns = []
        raw_columns = get_column_info(db_name, database_dir, tname)
        raw_fks = get_foreign_keys(db_name, database_dir, tname)

        # 构建外键映射
        fk_map = {}
        for fk in raw_fks:
            fk_map[fk.get("from", "")] = (fk.get("table", ""), fk.get("to", ""))

        # 查找 Spider 标注中的列类型信息
        spider_cols = {}
        for entry in spider_entries:
            if entry.get("table_name", "").lower() == tname.lower():
                for cname, ctype in zip(
                    entry.get("column_names", []),
                    entry.get("column_types", [])
                ):
                    spider_cols[cname] = ctype

        for col in raw_columns:
            cname = col.get("name", "")
            ctype = col.get("type", "text")
            is_pk = bool(col.get("pk", 0))
            fk_info = fk_map.get(cname, (None, None))

            columns.append(ColumnInfo(
                name=cname,
                type=ctype,
                is_primary_key=is_pk,
                is_foreign_key=bool(fk_info[0]),
                foreign_table=fk_info[0],
                foreign_column=fk_info[1],
            ))

        schema.tables[tname] = TableInfo(name=tname, columns=columns)

    return schema


def schema_to_prompt_text(schema: SchemaInfo) -> str:
    """将 Schema 转为 LLM prompt 可用的文本描述"""
    lines = [f"Database: {schema.db_name}\n"]
    for table in schema.tables.values():
        lines.append(f"TABLE {table.name}:")
        for col in table.columns:
            flags = []
            if col.is_primary_key:
                flags.append("PRIMARY KEY")
            if col.is_foreign_key:
                flags.append(f"FK -> {col.foreign_table}.{col.foreign_column}")
            flag_str = f"  -- {' '.join(flags)}" if flags else ""
            lines.append(f"  {col.name} ({col.type}){flag_str}")
        lines.append("")
    return "\n".join(lines)
