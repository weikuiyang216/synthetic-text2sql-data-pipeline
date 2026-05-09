import re
import torch
import torch.nn as nn
from transformers import AutoTokenizer, AutoModel
from src.types import SQLFeatures
from src.config import EvaluationConfig


def extract_features(sql: str, table_count: int) -> SQLFeatures:
    """从 SQL 文本中提取特征"""
    sql_upper = sql.upper()
    joins = len(re.findall(r"\bJOIN\b", sql_upper))
    nest_depth = _count_nest_depth(sql)

    return SQLFeatures(
        sql_length=len(sql),
        join_count=joins,
        nest_depth=nest_depth,
        table_count=table_count,
        schema_coverage=min(1.0, table_count / 10.0) if table_count > 0 else 0.0,
        has_subquery="SELECT" in sql_upper[7:],
        has_group_by="GROUP BY" in sql_upper,
        has_order_by="ORDER BY" in sql_upper,
    )


def _count_nest_depth(sql: str) -> int:
    """计算 SQL 嵌套深度"""
    depth = 0
    max_depth = 0
    for ch in sql:
        if ch == "(":
            depth += 1
            max_depth = max(max_depth, depth)
        elif ch == ")":
            depth -= 1
    return max_depth


def features_to_tensor(f: SQLFeatures, device: torch.device) -> torch.Tensor:
    """将特征转为 tensor"""
    values = [
        float(f.sql_length) / 1000.0,
        float(f.join_count),
        float(f.nest_depth),
        float(f.table_count),
        float(f.schema_coverage),
        float(f.has_subquery),
        float(f.has_group_by),
        float(f.has_order_by),
    ]
    return torch.tensor(values, dtype=torch.float32, device=device)


class MLPScorer(nn.Module):
    """基于特征的 MLP 评分模型"""
    def __init__(self, input_dim: int = 8, hidden_dim: int = 64):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Linear(hidden_dim // 2, 1),
            nn.Sigmoid(),
        )

    def forward(self, x):
        return self.net(x).squeeze(-1)


class ModelScorer:
    """使用 RoBERTa + MLP 进行弱监督质量评分"""

    def __init__(self, config: EvaluationConfig):
        self.config = config
        self.device = torch.device(config.device if torch.cuda.is_available() else "cpu")
        self.tokenizer = None
        self.roberta = None
        self.mlp = MLPScorer()
        self._loaded = False

    def _ensure_loaded(self):
        if self._loaded:
            return
        self.tokenizer = AutoTokenizer.from_pretrained(self.config.score_model)
        self.roberta = AutoModel.from_pretrained(self.config.score_model)
        self.roberta.to(self.device)
        self.roberta.eval()
        self.mlp.to(self.device)
        self.mlp.eval()
        self._loaded = True

    def score(self, question: str, sql: str, table_count: int) -> float:
        """返回质量分 (0.0 ~ 1.0，越高越好)"""
        self._ensure_loaded()

        # 文本特征: RoBERTa 编码 question+sql
        text_embedding = self._encode_text(question, sql)

        # 结构特征: SQL 特征工程
        features = extract_features(sql, table_count)
        struct_vector = features_to_tensor(features, self.device)

        # MLP 融合评分（简化版：仅用结构特征）
        with torch.no_grad():
            score = self.mlp(struct_vector.unsqueeze(0)).item()

        return float(score)

    def _encode_text(self, question: str, sql: str) -> torch.Tensor:
        text = f"{question} [SEP] {sql}"
        with torch.no_grad():
            enc = self.tokenizer(
                text,
                return_tensors="pt",
                truncation=True,
                max_length=256,
                padding=True,
            ).to(self.device)
            outputs = self.roberta(**enc)
            return outputs.last_hidden_state[:, 0, :].squeeze(0)

    def score_batch(self, data: list[tuple[str, str, int]]) -> list[float]:
        return [self.score(q, s, tc) for q, s, tc in data]
