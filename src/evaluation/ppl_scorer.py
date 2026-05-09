import torch
from transformers import AutoTokenizer, AutoModelForCausalLM
from src.config import EvaluationConfig


class PPLScorer:
    """使用 Qwen2.5-Coder 计算自然语言问题的困惑度"""

    def __init__(self, config: EvaluationConfig):
        self.config = config
        self.device = torch.device(config.device if torch.cuda.is_available() else "cpu")
        self.tokenizer = None
        self.model = None
        self._loaded = False

    def _ensure_loaded(self):
        if self._loaded:
            return
        self.tokenizer = AutoTokenizer.from_pretrained(
            self.config.ppl_model,
            trust_remote_code=True,
        )
        if self.tokenizer.pad_token is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token
        self.model = AutoModelForCausalLM.from_pretrained(
            self.config.ppl_model,
            trust_remote_code=True,
            torch_dtype=torch.float32,
        )
        self.model.to(self.device)
        self.model.eval()
        self._loaded = True

    def score(self, question: str) -> float:
        """返回 perplexity 分数（越低越好）"""
        self._ensure_loaded()
        with torch.no_grad():
            encodings = self.tokenizer(
                question,
                return_tensors="pt",
                truncation=True,
                max_length=512,
            ).to(self.device)

            outputs = self.model(**encodings, labels=encodings["input_ids"])
            loss = outputs.loss

            if loss is None:
                return float("inf")

            ppl = torch.exp(loss).item()
            return ppl

    def score_batch(self, questions: list[str]) -> list[float]:
        """批量计算困惑度"""
        return [self.score(q) for q in questions]
