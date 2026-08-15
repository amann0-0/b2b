"""Pytest fixtures for the DataQualify API."""
from __future__ import annotations

import asyncio
import itertools
import os
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

# Must be set before importing the app so the engine picks up the test DB.
_TMP_DIR = Path(tempfile.mkdtemp(prefix="dq-tests-"))
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_TMP_DIR / 'test.db'}"
os.environ["SEED_DEMO_ORG"] = "false"
os.environ["APP_ENV"] = "test"
os.environ["AI_PROVIDER"] = "mock"
os.environ["JOB_RUNNER"] = "threadpool"

from app.database import dispose_engine, init_db  # noqa: E402
from app.main import app  # noqa: E402
from tests.helpers import register_user  # noqa: E402

_user_counter = itertools.count()


def _unique_email(prefix: str) -> str:
    return f"{prefix}{next(_user_counter)}@example.com"


@pytest.fixture(scope="session")
def event_loop_policy():
    return asyncio.WindowsSelectorEventLoopPolicy() if os.name == "nt" else None


@pytest.fixture(scope="session", autouse=True)
async def prepare_db():
    await init_db()
    yield
    await dispose_engine()


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
async def org_a(client: AsyncClient) -> dict:
    return await register_user(client, _unique_email("a"), org_name="Org A")


@pytest.fixture
async def org_b(client: AsyncClient) -> dict:
    return await register_user(client, _unique_email("b"), org_name="Org B")
