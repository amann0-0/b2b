"""Job runner abstraction — production uses Celery+Redis, dev uses in-process."""
from __future__ import annotations

from abc import ABC, abstractmethod


class JobRunner(ABC):
    @abstractmethod
    async def submit(self, job_id: str, job_type: str) -> None:
        """Enqueue/start a background job by ID."""

    @abstractmethod
    def supports_background(self) -> bool:
        """Whether jobs run outside the request process."""
