"""AI provider abstraction — structured outputs, retries, timeouts."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

log = logging.getLogger(__name__)


@dataclass
class AIResult:
    content: dict[str, Any]
    raw: str
    provider: str
    model: str
    prompt_version: str
    confidence: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    estimated_cost_usd: float = 0.0
    cached: bool = False
    error: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class AIError(Exception):
    def __init__(self, message: str, provider: str, model: str):
        self.provider = provider
        self.model = model
        super().__init__(message)


class AIProvider(ABC):
    name: str = "base"
    model: str = ""

    @abstractmethod
    async def classify(
        self,
        *,
        prompt: str,
        system: str,
        json_schema: dict[str, Any],
        prompt_version: str,
        temperature: float = 0.0,
    ) -> AIResult:
        """Send a classification prompt expecting a JSON object matching json_schema."""

    async def classify_with_retry(
        self,
        *,
        prompt: str,
        system: str,
        json_schema: dict[str, Any],
        prompt_version: str,
        max_retries: int = 2,
        timeout: float = 45.0,
    ) -> AIResult:

        last_error: Exception | None = None
        for attempt in range(max_retries + 1):
            try:
                return await asyncio.wait_for(
                    self.classify(
                        prompt=prompt,
                        system=system,
                        json_schema=json_schema,
                        prompt_version=prompt_version,
                    ),
                    timeout=timeout,
                )
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                if attempt < max_retries:
                    backoff = 1.5 * (2**attempt)
                    log.warning(
                        "AI call failed (attempt %s/%s): %s; retrying in %.1fs",
                        attempt + 1,
                        max_retries + 1,
                        exc,
                        backoff,
                    )
                    await asyncio.sleep(backoff)
        raise AIError(str(last_error or "unknown"), self.name, self.model)


def content_hash(data: Any) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()
