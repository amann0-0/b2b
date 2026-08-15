"""Anthropic provider via REST."""
from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from app.ai.base import AIError, AIProvider, AIResult
from app.config import settings

log = logging.getLogger(__name__)

PRICING = {
    "claude-3-5-haiku-latest": (0.80, 4.00),
    "claude-3-5-sonnet-latest": (3.00, 15.00),
    "claude-3-7-sonnet-latest": (3.00, 15.00),
}
DEFAULT_PRICE = (3.00, 15.00)


class AnthropicProvider(AIProvider):
    name = "anthropic"

    def __init__(self) -> None:
        self.model = settings.anthropic_model
        self.api_key = settings.anthropic_api_key
        self._base = "https://api.anthropic.com/v1"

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
        url = f"{self._base}/messages"
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        schema_desc = json.dumps(json_schema, sort_keys=True)
        full_system = system + (
            f"\n\nYou MUST respond with a single JSON object conforming to this schema: {schema_desc}"
        )
        payload = {
            "model": self.model,
            "max_tokens": 1024,
            "temperature": temperature,
            "system": full_system,
            "messages": [{"role": "user", "content": prompt}],
        }
        async with httpx.AsyncClient(timeout=settings.ai_timeout_seconds) as client:
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code != 200:
                raise AIError(
                    f"Anthropic HTTP {resp.status_code}: {resp.text[:500]}", self.name, self.model
                )
            data = resp.json()
            content = "".join(block.get("text", "") for block in data.get("content", []))
            usage = data.get("usage", {})
            tokens_in = usage.get("input_tokens", 0)
            tokens_out = usage.get("output_tokens", 0)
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
