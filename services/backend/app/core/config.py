from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # URLs & CORS
    next_public_app_url: str = "http://localhost:3000"
    next_public_api_url: str = "http://localhost:8000"
    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Security & JWT
    internal_jwt_secret: str = "change-me-to-another-32-plus-char-random-secret"
    jwt_algorithm: str = "HS256"

    # Database & Redis
    database_url: str = "postgresql+psycopg://clipforge:clipforge_dev_password@postgres:5432/clipforge"
    redis_url: str = "redis://redis:6379/0"

    # S3 / MinIO
    s3_endpoint_url: str = "http://minio:9000"
    s3_public_endpoint_url: str = "http://localhost:9000"
    s3_region: str = "us-east-1"
    s3_bucket: str = "clipforge"
    s3_access_key_id: str = "minioadmin"
    s3_secret_access_key: str = "minioadmin"
    s3_use_ssl: bool = False
    media_retention_days: int = 7

    # AI / LLM
    llm_provider: Literal["openai", "anthropic"] = "openai"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-3-5-sonnet-20241022"

    # Speech-to-Text
    stt_provider: Literal["faster-whisper", "openai", "deepgram"] = "faster-whisper"
    whisper_model: str = "small"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    deepgram_api_key: str = ""
    hf_token: str = ""

    # Processing & Local Standalone Fallback
    local_mode: bool = False
    local_storage_dir: str = "/tmp/clipforge/storage"
    max_source_duration_seconds: int = 10800  # 3 hours
    max_upload_bytes: int = 2147483648  # 2 GB
    free_tier_videos_per_month: int = 3
    pro_tier_minutes_per_month: int = 600
    temp_work_dir: str = "/tmp/clipforge"
    allow_private_media_urls: bool = False

    # Stripe
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_pro_price_id: str = ""

    # Observability & Notifications
    sentry_dsn: str = ""
    webhook_signing_secret: str = "change-me-webhook-hmac-secret"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = "noreply@clipforge.local"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
