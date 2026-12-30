"""Application configuration loaded from environment variables."""

from __future__ import annotations

import secrets
from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Single required variable: Supabase/Postgres connection string
    database_url: str = ""

    # JWT signing secret (auto-generated ephemerally if unset; set a fixed value in .env to persist logins across restarts)
    jwt_secret: str = ""
    jwt_expire_hours: int = 168  # 7 days

    # Optional: Gemini API key for ambiguous UPI merchant categorization fallback.
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    max_upload_mb: int = 10

    def model_post_init(self, __context) -> None:
        if not self.jwt_secret.strip():
            # Stable dev fallback derived from database_url or random if empty
            import hashlib
            seed = self.database_url.strip() or secrets.token_hex(32)
            object.__setattr__(self, "jwt_secret", hashlib.sha256(f"spendwise-jwt:{seed}".encode()).hexdigest())

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def ai_enabled(self) -> bool:
        return bool(self.gemini_api_key.strip())

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def db_configured(self) -> bool:
        url = self.database_url.strip()
        return bool(url) and "[YOUR-DATABASE-PASSWORD]" not in url


@lru_cache
def get_settings() -> Settings:
    return Settings()
