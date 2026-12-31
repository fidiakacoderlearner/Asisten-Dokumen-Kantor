"""Application configuration. Environment variables from docs."""

import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Core
    DATABASE_URL: str = "postgresql+psycopg://user:password@localhost:5432/app_db"
    JWT_SECRET: str = "placeholder_secret_never_use_in_prod"
    LLM_MODEL: str = "gemini-3.1-flash-lite"
    GOOGLE_API_KEY: str = "placeholder_key"

    # Project path
    BASE_DIR: Path = Path(__file__).resolve().parent.parent


settings = Settings()
