"""AI provider factory and result cache."""
from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

from app.ai.base import AIProvider, AIResult, content_hash
from app.ai.mock import DeterministicMockProvider
from app.config import settings

log = logging.getLogger(__name__)


class AICache:
    """In-memory + (optionally Redis-backed) cache keyed by content hash.

    Content hashes are used so we never re-send duplicate website content to a
    paid model. AI results are cached per prompt version.
    """

    def __init__(self) -> None:
        self._memory: dict[str, AIResult] = {}
        self._redis = None

    async def get(self, key: str) -> AIResult | None:
        if key in self._memory:
            result = self._memory[key]
            result.cached = True
            return result
        return None

    async def set(self, key: str, result: AIResult) -> None:
        self._memory[key] = result

    async def cache_classify(
        self,
        provider: AIProvider,
        *,
        prompt: str,
        system: str,
        json_schema: dict[str, Any],
        prompt_version: str,
        max_retries: int = 2,
        timeout: float = 45.0,
    ) -> AIResult:
        key = content_hash({"p": prompt, "s": system, "v": prompt_version})
        cached = await self.get(key)
        if cached:
            return cached
        result = await provider.classify_with_retry(
            prompt=prompt,
            system=system,
            json_schema=json_schema,
            prompt_version=prompt_version,
            max_retries=max_retries,
            timeout=timeout,
        )
        await self.set(key, result)
        return result


_cache = AICache()


def get_ai_cache() -> AICache:
    return _cache


@lru_cache(maxsize=1)
def get_ai_provider() -> AIProvider:
    name = settings.ai_provider.lower()
    if name == "openai":
        from app.ai.openai import OpenAIProvider

        if not settings.openai_api_key:
            raise RuntimeError("AI_PROVIDER=openai but OPENAI_API_KEY is not set.")
        return OpenAIProvider()
    if name == "anthropic":
        from app.ai.anthropic import AnthropicProvider

        if not settings.anthropic_api_key:
            raise RuntimeError("AI_PROVIDER=anthropic but ANTHROPIC_API_KEY is not set.")
        return AnthropicProvider()
    return DeterministicMockProvider()


def ai_provider_is_mock() -> bool:
    return settings.ai_provider.lower() == "mock"
