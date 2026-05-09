import json
from pathlib import Path
from src.types import ScoredItem, SelectedItem
from src.config import Config
from src.selection.strategies import combine


class Selector:
    def __init__(self, config: Config):
        self.config = config

    def run(self):
        """从 scored.json 加载，执行选择策略，输出 selected.json"""
        input_path = Path(self.config.data.output_dir) / "scored.json"
        output_path = Path(self.config.data.output_dir) / "selected.json"

        if not input_path.exists():
            print(f"[Selector] Input not found: {input_path}")
            return []

        with open(input_path, "r", encoding="utf-8") as f:
            raw_items = json.load(f)

        scored = [
            ScoredItem(**{k: v for k, v in raw.items() if k in ScoredItem.__dataclass_fields__})
            for raw in raw_items
        ]

        selected = combine(
            items=scored,
            top_k_val=self.config.selection.top_k,
            threshold=self.config.selection.threshold,
            ratio=self.config.selection.difficulty_ratio,
            total=self.config.selection.top_k,
            seed=self.config.seed,
        )

        result = []
        for item in selected:
            result.append(SelectedItem(
                id=item.id,
                db_name=item.db_name,
                question=item.question,
                sql=item.sql,
                difficulty=item.difficulty,
                round=item.round,
                valid=item.valid,
                error_msg=item.error_msg,
                error_type=item.error_type,
                ppl_score=item.ppl_score,
                model_score=item.model_score,
                final_score=item.final_score,
                selection_strategy="combine",
            ))

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump([{**r.__dict__} for r in result], f, ensure_ascii=False, indent=2)

        print(f"[Selector] Selected {len(result)} items from {len(scored)} candidates")
        return result
