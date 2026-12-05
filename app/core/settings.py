"""Application settings loaded from the project-root .env and process env."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str
    jwt_secret: SecretStr
    access_token_expire_minutes: int = 60
    cors_allowed_origins: str = "http://localhost:5173,http://localhost:8080"
    spacetrack_username: str = ""
    spacetrack_password: SecretStr = SecretStr("")
    n2yo_api_key: SecretStr = SecretStr("")
    seed_admin_username: str = "admin"
    seed_admin_password: SecretStr = SecretStr("")

    @field_validator("database_url")
    @classmethod
    def database_url_must_be_explicit_and_supported(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("DATABASE_URL must be set explicitly")
        if not value.startswith(("postgresql+psycopg://", "sqlite://")):
            raise ValueError("DATABASE_URL must use postgresql+psycopg or sqlite")
        return value

    @field_validator("jwt_secret")
    @classmethod
    def jwt_secret_must_be_stable_and_long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("JWT_SECRET must contain at least 32 characters")
        return value

    @field_validator("access_token_expire_minutes")
    @classmethod
    def token_expiry_must_be_positive(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES must be positive")
        return value

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
