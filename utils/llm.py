import json
import re
from openai import OpenAI, AsyncOpenAI
from src.config import ApiConfig


class LLMClient:
    def __init__(self, config: ApiConfig):
        self.config = config
        self.client = OpenAI(base_url=config.base_url, api_key=config.api_key)
        self.async_client = AsyncOpenAI(base_url=config.base_url, api_key=config.api_key)

    def chat(self, system_prompt: str, user_prompt: str) -> str:
        response = self.client.chat.completions.create(
            model=self.config.model,
            temperature=self.config.temperature,
            max_tokens=self.config.max_tokens,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        return response.choices[0].message.content or ""

    async def chat_async(self, system_prompt: str, user_prompt: str) -> str:
        response = await self.async_client.chat.completions.create(
            model=self.config.model,
            temperature=self.config.temperature,
            max_tokens=self.config.max_tokens,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        return response.choices[0].message.content or ""

    def generate_json(self, system_prompt: str, user_prompt: str) -> list[dict]:
        raw = self.chat(system_prompt, user_prompt)
        return self._parse_json(raw)

    async def generate_json_async(self, system_prompt: str, user_prompt: str) -> list[dict]:
        raw = await self.chat_async(system_prompt, user_prompt)
        return self._parse_json(raw)

    def _parse_json(self, raw: str) -> list[dict]:
        # 尝试直接解析
        try:
            result = json.loads(raw)
            if isinstance(result, list):
                return result
            return [result]
        except json.JSONDecodeError:
            pass

        # 尝试提取 ```json ... ``` 代码块
        match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", raw)
        if match:
            try:
                result = json.loads(match.group(1))
                if isinstance(result, list):
                    return result
                return [result]
            except json.JSONDecodeError:
                pass

        # 尝试提取 [ ... ] 数组
        match = re.search(r"\[[\s\S]*\]", raw)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass

        raise ValueError(f"Failed to parse LLM response as JSON: {raw[:500]}")
