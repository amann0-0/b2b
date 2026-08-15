"""Application configuration via environment variables."""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_secret: str = "change-me-to-a-long-random-string-min-32-chars"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    web_port: int = 3000
    cors_origins: str = "http://localhost:3000"
    public_base_url: str = "http://localhost:8000"

    database_url: str = "sqlite+aiosqlite:///./data/dataqualify.db"
    database_echo: bool = False

    redis_url: str = ""
    job_runner: str = "threadpool"  # threadpool | celery
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    storage_backend: str = "local"  # local | s3
    storage_local_dir: str = "./data/uploads"
    s3_endpoint_url: str = ""
    s3_region: str = "us-east-1"
    s3_bucket: str = "dataqualify-uploads"
    s3_access_key: str = ""
    s3_secret_key: str = ""

    ai_provider: str = "mock"  # openai | anthropic | mock
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-3-5-haiku-latest"
    ai_timeout_seconds: int = 45
    ai_max_retries: int = 2

    access_token_ttl_minutes: int = 60
    rate_limit_auth_per_minute: int = 10
    rate_limit_api_per_minute: int = 120

    max_upload_size_mb: int = 200
    max_chunk_rows: int = 5000

    seed_admin_email: str = "admin@dataqualify.dev"
    seed_admin_password: str = "ChangeMe123!"
    seed_demo_org: bool = True

    webhook_signing_secret: str = "change-me-webhook-signing-secret"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in ("production", "prod")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
