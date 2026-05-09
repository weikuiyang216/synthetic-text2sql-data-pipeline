import asyncio
import json
import logging
import os
import signal
import uuid
from pathlib import Path

from src.types import SyntheticItem
from src.config import Config
from src.synthesis.schema_reader import read_schema, schema_to_prompt_text
from src.synthesis.prompt_builder import (
    SYSTEM_PROMPT, SYSTEM_PROMPT_EVOLVE,
    build_user_prompt, build_evolve_prompt, build_failure_analysis,
)
from utils.llm import LLMClient

logger = logging.getLogger(__name__)

SAVE_INTERVAL = 100

# 每轮对应的难度等级
ROUND_DIFFICULTY = {1: "easy", 2: "medium", 3: "hard"}


class Synthesizer:
    def __init__(self, config: Config):
        self.config = config
        self.llm = LLMClient(config.api)
        self.synthetic_path = Path(config.data.output_dir) / "synthetic.json"
        self.validated_path = Path(config.data.output_dir) / "validated.json"
        self.failure_cache: list[dict] = []
        self._buffer: list[SyntheticItem] = []
        self._interrupted = False
        self._saved_ids: set[str] = set()
        self._flush_lock = asyncio.Lock()

    # ---- public API ----

    def run(self, round_num: int):
        """同步入口"""
        asyncio.run(self.run_async(round_num))

    async def run_async(self, round_num: int):
        """执行第 round_num 轮异步合成。Round 1 从零生成，Round 2+ 基于已验证 SQL 演进。"""
        os.makedirs(self.config.data.output_dir, exist_ok=True)
        self._interrupted = False
        self._buffer = []
        self._saved_ids = self._load_existing_ids()

        loop = asyncio.get_running_loop()
        loop.add_signal_handler(signal.SIGINT, self._handle_interrupt)
        loop.add_signal_handler(signal.SIGTERM, self._handle_interrupt)

        try:
            if round_num == 1:
                await self._generate_from_scratch(round_num)
            else:
                await self._evolve_from_seeds(round_num)

        except Exception as e:
            logger.error(f"Synthesis error, saving buffered data: {e}")

        finally:
            loop.remove_signal_handler(signal.SIGINT)
            loop.remove_signal_handler(signal.SIGTERM)
            await self._flush_buffer()

    def analyze_failure(self):
        """从 validated.json 加载失败记录"""
        if not self.validated_path.exists():
            return
        with open(self.validated_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.failure_cache = [
            {"error_type": item.get("error_type", ""),
             "error_msg": item.get("error_msg", ""),
             "sql": item.get("sql", ""),
             "difficulty": item.get("difficulty", "")}
            for item in data if not item.get("valid", True)
        ]
        logger.info(f"Loaded {len(self.failure_cache)} failure records for prompt adjustment")

    def adjust_prompt(self):
        pass

    # ---- Round 1: 从零生成 ----

    async def _generate_from_scratch(self, round_num: int):
        """Round 1: 从 Schema 直接生成 easy SQL"""
        difficulty = ROUND_DIFFICULTY.get(round_num, "easy")
        target = self.config.synthesis.samples_per_round
        db_names = self._get_db_names()

        logger.info(f"Round {round_num}: generating {target} {difficulty} samples from scratch")
        await self._generate_batch(db_names, difficulty, target, round_num)

    # ---- Round 2+: 基于已验证 SQL 演进 ----

    async def _evolve_from_seeds(self, round_num: int):
        """Round 2+: 加载上一轮已验证的 SQL，演进到更高复杂度"""
        target_difficulty = ROUND_DIFFICULTY.get(round_num, "medium")
        seeds = self._load_valid_seeds(round_num - 1)

        if not seeds:
            logger.warning(f"No valid seeds from round {round_num - 1}, falling back to scratch generation")
            await self._generate_from_scratch(round_num)
            return

        target = self.config.synthesis.samples_per_round
        logger.info(f"Round {round_num}: evolving {len(seeds)} valid seeds to {target_difficulty} (target: {target})")

        seed_index = 0
        target_difficulty = ROUND_DIFFICULTY.get(round_num, "medium")

        while len(self._buffer) < target and not self._interrupted:
            seed = seeds[seed_index % len(seeds)]
            seed_index += 1

            # 读取种子对应数据库的 schema
            db_name = seed["db_name"]
            schema = read_schema(db_name, self.config.data.database_dir, self.config.data.tables_file)
            schema_text = schema_to_prompt_text(schema)

            failure_text = build_failure_analysis([
                f for f in self.failure_cache if f.get("difficulty") == target_difficulty
            ])

            user_prompt = build_evolve_prompt(
                seed_question=seed["question"],
                seed_sql=seed["sql"],
                target_difficulty=target_difficulty,
                schema_text=schema_text,
                failure_analysis=failure_text,
            )

            try:
                results = await self.llm.generate_json_async(SYSTEM_PROMPT_EVOLVE, user_prompt)
                for r in results:
                    if self._interrupted or len(self._buffer) >= target:
                        break
                    item = SyntheticItem(
                        id=str(uuid.uuid4())[:8],
                        db_name=db_name,
                        question=r.get("question", ""),
                        sql=r.get("sql", ""),
                        difficulty=target_difficulty,
                        round=round_num,
                    )
                    self._buffer.append(item)

                    if len(self._buffer) >= SAVE_INTERVAL:
                        await self._flush_buffer()

            except Exception as e:
                logger.warning(f"LLM error evolving seed {seed['id']}/{db_name}: {e}")
                continue

    def _load_valid_seeds(self, round_num: int) -> list[dict]:
        """从 validated.json 加载指定轮次的通过项，作为演进种子"""
        if not self.validated_path.exists():
            return []
        with open(self.validated_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        seeds = [
            {"id": item.get("id"), "db_name": item.get("db_name"),
             "question": item.get("question"), "sql": item.get("sql"),
             "difficulty": item.get("difficulty")}
            for item in data
            if item.get("round") == round_num and item.get("valid", False)
        ]
        logger.info(f"Found {len(seeds)} valid seeds from round {round_num}")
        return seeds

    # ---- 通用批次生成（Round 1 用） ----

    async def _generate_batch(self, db_names: list[str], difficulty: str, num: int, round_num: int):
        db_index = 0
        batch_size = 10

        while len(self._buffer) < num and not self._interrupted:
            db_name = db_names[db_index % len(db_names)]
            db_index += 1

            schema = read_schema(db_name, self.config.data.database_dir, self.config.data.tables_file)
            schema_text = schema_to_prompt_text(schema)
            failure_text = build_failure_analysis([
                f for f in self.failure_cache if f.get("difficulty") == difficulty
            ])

            user_prompt = build_user_prompt(
                difficulty=difficulty,
                schema_text=schema_text,
                num_samples=min(batch_size, num - len(self._buffer)),
                failure_analysis=failure_text,
            )

            try:
                results = await self.llm.generate_json_async(SYSTEM_PROMPT, user_prompt)
                for r in results:
                    if self._interrupted or len(self._buffer) >= num:
                        break
                    item = SyntheticItem(
                        id=str(uuid.uuid4())[:8],
                        db_name=db_name,
                        question=r.get("question", ""),
                        sql=r.get("sql", ""),
                        difficulty=difficulty,
                        round=round_num,
                    )
                    self._buffer.append(item)

                    if len(self._buffer) >= SAVE_INTERVAL:
                        await self._flush_buffer()

            except Exception as e:
                logger.warning(f"LLM error for {db_name}/{difficulty}: {e}")
                continue

    # ---- 基础设施 ----

    def _handle_interrupt(self):
        logger.warning("Interrupt received, will save buffered data and exit")
        self._interrupted = True

    async def _flush_buffer(self):
        async with self._flush_lock:
            if not self._buffer:
                return

            new_items = [item for item in self._buffer if item.id not in self._saved_ids]
            if not new_items:
                self._buffer.clear()
                return

            existing = []
            if self.synthetic_path.exists():
                with open(self.synthetic_path, "r", encoding="utf-8") as f:
                    existing = json.load(f)

            existing.extend([{**item.__dict__} for item in new_items])

            with open(self.synthetic_path, "w", encoding="utf-8") as f:
                json.dump(existing, f, ensure_ascii=False, indent=2)

            for item in new_items:
                self._saved_ids.add(item.id)

            logger.info(f"Flushed {len(new_items)} items to {self.synthetic_path} (total: {len(existing)})")
            self._buffer.clear()

    def _load_existing_ids(self) -> set[str]:
        if not self.synthetic_path.exists():
            return set()
        with open(self.synthetic_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {item["id"] for item in data if "id" in item}

    def _get_db_names(self) -> list[str]:
        path = Path(self.config.data.database_dir)
        return sorted([d.name for d in path.iterdir() if d.is_dir()])
