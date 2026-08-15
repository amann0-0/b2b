"""OpenAI provider via REST (no SDK dependency)."""
from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from app.ai.base import AIError, AIProvider, AIResult
from app.config import settings

log = logging.getLogger(__name__)

PRICING = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1-mini": (0.40, 1.60),
}
DEFAULT_PRICE = (1.00, 3.00)


class OpenAIProvider(AIProvider):
    name = "openai"

    def __init__(self) -> None:
        self.model = settings.openai_model
        self.api_key = settings.openai_api_key
        self._base = "https://api.openai.com/v1"

    def _estimate_cost(self, tokens_in: int, tokens_out: int) -> float:
        in_price, out_price = PRICING.get(self.model, DEFAULT_PRICE)
        return (tokens_in / 1_000_000 * in_price) + (tokens_out / 1_000_000 * out_price)

    async def classify(
        self,
        *,
        prompt: str,
        system: str,
        json_schema: dict[str, Any],
        prompt_version: str,
        temperature: float = 0.0,
    ) -> AIResult:
        url = f"{self._base}/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
        }
        # Ask the model to emit JSON matching the schema.
        payload["response_format"] = {"type": "json_object"}
        schema_desc = json.dumps(json_schema, sort_keys=True)
        payload["messages"][0]["content"] += (
            f"\n\nYou MUST respond with a single JSON object conforming to this schema: {schema_desc}"
        )

        async with httpx.AsyncClient(timeout=settings.ai_timeout_seconds) as client:
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code != 200:
                raise AIError(
                    f"OpenAI HTTP {resp.status_code}: {resp.text[:500]}", self.name, self.model
                )
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            usage = data.get("usage", {})
            tokens_in = usage.get("prompt_tokens", 0)
            tokens_out = usage.get("completion_tokens", 0)
            try:
                parsed = json.loads(content)
            except json.JSONDecodeError:
                parsed = self._try_extract_json(content)

        return AIResult(
            content=parsed,
            raw=content,
            provider=self.name,
            model=self.model,
            prompt_version=prompt_version,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            estimated_cost_usd=self._estimate_cost(tokens_in, tokens_out),
        )

    @staticmethod
    def _try_extract_json(content: str) -> dict[str, Any]:
        start = content.find("{")
        end = content.rfind("}")
        if start >= 0 and end > start:
            return json.loads(content[start : end + 1])
        raise ValueError("Model did not return valid JSON")
