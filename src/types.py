from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ColumnInfo:
    name: str
    type: str
    is_primary_key: bool = False
    is_foreign_key: bool = False
    foreign_table: Optional[str] = None
    foreign_column: Optional[str] = None


@dataclass
class TableInfo:
    name: str
    columns: list[ColumnInfo] = field(default_factory=list)


@dataclass
class SchemaInfo:
    db_name: str
    tables: dict[str, TableInfo] = field(default_factory=dict)


@dataclass
class SyntheticItem:
    id: str
    db_name: str
    question: str
    sql: str
    difficulty: str  # easy / medium / hard
    round: int = 1


@dataclass
class ValidatedItem(SyntheticItem):
    valid: bool = True
    error_msg: str = ""
    error_type: str = ""  # syntax / execution / timeout


@dataclass
class ScoredItem(ValidatedItem):
    ppl_score: float = 0.0
    model_score: float = 0.0
    final_score: float = 0.0


@dataclass
class SelectedItem(ScoredItem):
    selection_strategy: str = ""


@dataclass
class SQLFeatures:
    """用于模型评分的特征向量"""
    sql_length: int = 0
    join_count: int = 0
    nest_depth: int = 0
    table_count: int = 0
    schema_coverage: float = 0.0
    has_subquery: bool = False
    has_group_by: bool = False
    has_order_by: bool = False


def item_to_dict(item: SyntheticItem) -> dict:
    """将任意阶段的 item 转为 dict，用于 JSON 序列化"""
    result = {}
    for field_name in item.__dataclass_fields__:
        result[field_name] = getattr(item, field_name)
    return result


def dict_to_item(data: dict, stage: str = "synthetic") -> SyntheticItem:
    """从 dict 恢复对应阶段的 item"""
    if stage == "synthetic":
        return SyntheticItem(**{k: v for k, v in data.items() if k in SyntheticItem.__dataclass_fields__})
    elif stage == "validated":
        return ValidatedItem(**{k: v for k, v in data.items() if k in ValidatedItem.__dataclass_fields__})
    elif stage == "scored":
        return ScoredItem(**{k: v for k, v in data.items() if k in ScoredItem.__dataclass_fields__})
    else:
        return SelectedItem(**{k: v for k, v in data.items() if k in SelectedItem.__dataclass_fields__})
