import random
import logging
from src.config import Config
from src.synthesis.synthesizer import Synthesizer
from src.validation.validator import Validator
from src.evaluation.evaluator import Evaluator
from src.selection.selector import Selector


class PipelineRunner:
    def __init__(self, config: Config):
        self.config = config
        self.synthesizer = Synthesizer(config)
        self.validator = Validator(config)
        self.evaluator = Evaluator(config)
        self.selector = Selector(config)
        self._setup()

    def _setup(self):
        random.seed(self.config.seed)
        logging.basicConfig(
            level=getattr(logging, self.config.log_level.upper(), logging.INFO),
            format="%(asctime)s [%(levelname)s] %(message)s",
        )

    def run_full(self):
        """运行完整流水线：渐进式合成 → 校验 → 评估 → 选择"""
        for round_num in range(1, self.config.synthesis.rounds + 1):
            logging.info(f"=== Round {round_num}/{self.config.synthesis.rounds} ===")

            # 0. 加载上一轮失败记录（用于修正本轮 Prompt）
            if round_num > 1:
                logging.info("Loading failure analysis from previous round")
                self.synthesizer.analyze_failure()

            # 1. 合成：Round 1 从零生成 easy SQL，Round 2+ 基于已验证 SQL 演进
            logging.info(f"Step 1: Synthesis (round {round_num})")
            self.synthesizer.run(round_num)

            # 2. 校验
            logging.info("Step 2: Validation")
            self.validator.run()

            # 3. 评估
            logging.info("Step 3: Evaluation")
            self.evaluator.run()

            # 4. 选择
            logging.info("Step 4: Selection")
            self.selector.run()

            logging.info(f"Round {round_num} complete")

        logging.info("Pipeline complete")

    def run_module(self, module_name: str):
        """运行单个模块"""
        modules = {
            "synthesis": lambda: self.synthesizer.run(1),
            "validation": self.validator.run,
            "evaluation": self.evaluator.run,
            "selection": self.selector.run,
        }
        if module_name in modules:
            logging.info(f"Running module: {module_name}")
            modules[module_name]()
        else:
            raise ValueError(f"Unknown module: {module_name}. Options: {list(modules.keys())}")
