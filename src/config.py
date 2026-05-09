import os
import yaml
from dataclasses import dataclass, field


@dataclass
class ApiConfig:
    base_url: str = "https://api.openai.com/v1"
    api_key: str = ""
    model: str = "gpt-4"
    temperature: float = 0.7
    max_tokens: int = 2048


@dataclass
class DataConfig:
    database_dir: str = "database/spider_data/spider_data/database"
    tables_file: str = "database/spider_data/spider_data/tables.json"
    output_dir: str = "output"


@dataclass
class SynthesisConfig:
    rounds: int = 3
    samples_per_round: int = 100
    difficulty_distribution: dict = field(default_factory=lambda: {"easy": 0.4, "medium": 0.4, "hard": 0.2})


@dataclass
class ValidationConfig:
    timeout_seconds: int = 30


@dataclass
class EvaluationConfig:
    ppl_model: str = "models/Qwen2.5-Coder-0.5B-Instruct"
    score_model: str = "models/roberta-base"
    alpha: float = 0.5
    beta: float = 0.5
    device: str = "cpu"


@dataclass
class SelectionConfig:
    top_k: int = 1000
    threshold: float = 0.3
    difficulty_ratio: dict = field(default_factory=lambda: {"easy": 0.3, "medium": 0.5, "hard": 0.2})


@dataclass
class Config:
    api: ApiConfig = field(default_factory=ApiConfig)
    data: DataConfig = field(default_factory=DataConfig)
    synthesis: SynthesisConfig = field(default_factory=SynthesisConfig)
    validation: ValidationConfig = field(default_factory=ValidationConfig)
    evaluation: EvaluationConfig = field(default_factory=EvaluationConfig)
    selection: SelectionConfig = field(default_factory=SelectionConfig)
    seed: int = 42
    log_level: str = "INFO"


def _resolve_env(value: str) -> str:
    """Resolve ${ENV_VAR} placeholders in string values."""
    if isinstance(value, str) and value.startswith("${") and value.endswith("}"):
        return os.environ.get(value[2:-1], value)
    return value


def load_config(path: str = "config.yaml") -> Config:
    with open(path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    api_raw = raw.get("api", {})
    api_raw["api_key"] = _resolve_env(api_raw.get("api_key", ""))

    return Config(
        api=ApiConfig(**api_raw),
        data=DataConfig(**raw.get("data", {})),
        synthesis=SynthesisConfig(**raw.get("synthesis", {})),
        validation=ValidationConfig(**raw.get("validation", {})),
        evaluation=EvaluationConfig(**raw.get("evaluation", {})),
        selection=SelectionConfig(**raw.get("selection", {})),
        seed=raw.get("seed", 42),
        log_level=raw.get("log_level", "INFO"),
    )
