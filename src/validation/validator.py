import json
from pathlib import Path
from src.types import SyntheticItem, ValidatedItem
from src.config import Config
from src.validation.syntax_check import SyntaxChecker, verify_tables_exist
from src.validation.execute_check import ExecuteChecker


class Validator:
    def __init__(self, config: Config):
        self.config = config
        self.syntax_checker = SyntaxChecker(config.data.database_dir)
        self.execute_checker = ExecuteChecker(
            config.data.database_dir,
            config.validation.timeout_seconds,
        )

    def run(self):
        """从 synthetic.json 加载数据，执行双阶段校验，输出 validated.json"""
        input_path = Path(self.config.data.output_dir) / "synthetic.json"
        output_path = Path(self.config.data.output_dir) / "validated.json"

        if not input_path.exists():
            print(f"[Validator] Input not found: {input_path}")
            return []

        with open(input_path, "r", encoding="utf-8") as f:
            raw_items = json.load(f)

        validated = []
        for raw in raw_items:
            item = SyntheticItem(**{
                k: v for k, v in raw.items()
                if k in SyntheticItem.__dataclass_fields__
            })

            # 阶段 1: 语法校验
            valid, error_msg = self.syntax_checker.check(item)
            error_type = ""
            if not valid:
                error_type = "syntax"
            else:
                # 阶段 1b: 表存在性验证
                valid, error_msg = verify_tables_exist(
                    item.sql, item.db_name, self.config.data.database_dir
                )
                if not valid:
                    error_type = "syntax"

            # 阶段 2: 执行校验（仅语法通过后才执行）
            if valid:
                valid, error_msg = self.execute_checker.check(item)
                if not valid:
                    error_type = "execution"

            validated.append(ValidatedItem(
                id=item.id,
                db_name=item.db_name,
                question=item.question,
                sql=item.sql,
                difficulty=item.difficulty,
                round=item.round,
                valid=valid,
                error_msg=error_msg,
                error_type=error_type,
            ))

        # 保存
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump([{**v.__dict__} for v in validated], f, ensure_ascii=False, indent=2)

        valid_count = sum(1 for v in validated if v.valid)
        print(f"[Validator] {valid_count}/{len(validated)} items passed validation")
        return validated
