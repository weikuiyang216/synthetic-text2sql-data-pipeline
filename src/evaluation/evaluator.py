import json
from pathlib import Path
from src.types import ValidatedItem, ScoredItem
from src.config import Config
from src.evaluation.ppl_scorer import PPLScorer
from src.evaluation.model_scorer import ModelScorer
from utils.db import get_table_names


class Evaluator:
    def __init__(self, config: Config):
        self.config = config
        self.ppl_scorer = PPLScorer(config.evaluation)
        self.model_scorer = ModelScorer(config.evaluation)

    def run(self):
        """从 validated.json 加载，评分后输出 scored.json"""
        input_path = Path(self.config.data.output_dir) / "validated.json"
        output_path = Path(self.config.data.output_dir) / "scored.json"

        if not input_path.exists():
            print(f"[Evaluator] Input not found: {input_path}")
            return []

        with open(input_path, "r", encoding="utf-8") as f:
            raw_items = json.load(f)

        valid_items = [item for item in raw_items if item.get("valid", True)]

        scored = []
        for raw in raw_items:
            base_kwargs = {k: v for k, v in raw.items() if k in ValidatedItem.__dataclass_fields__}
            item = ValidatedItem(**base_kwargs)

            if not item.valid:
                scored.append(ScoredItem(
                    **base_kwargs,
                    ppl_score=float("inf"),
                    model_score=0.0,
                    final_score=0.0,
                ))
                continue

            # PPL 评分
            ppl = self.ppl_scorer.score(item.question)

            # 模型评分
            table_names = get_table_names(item.db_name, self.config.data.database_dir)
            model_score = self.model_scorer.score(item.question, item.sql, len(table_names))

            # 融合
            ppl_norm = min(1.0, max(0.0, 1.0 / max(ppl, 1.0)))
            alpha = self.config.evaluation.alpha
            beta = self.config.evaluation.beta
            final = alpha * ppl_norm + beta * model_score

            scored.append(ScoredItem(
                **base_kwargs,
                ppl_score=ppl,
                model_score=model_score,
                final_score=final,
            ))

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump([{**s.__dict__} for s in scored], f, ensure_ascii=False, indent=2)

        print(f"[Evaluator] Scored {len(valid_items)} valid items, {len(raw_items) - len(valid_items)} skipped")
        return scored
