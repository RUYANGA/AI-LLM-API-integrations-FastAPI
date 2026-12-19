from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field

from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Annotated[
    Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
    BeforeValidator(lambda v: v.upper() if isinstance(v, str) else v),
]


class Settings(BaseSettings):
    """Application settings, loaded from environment variables and .env."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str
    app_version: str
    debug: bool
    log_level: LogLevel
    llm_sdk_log_level: LogLevel
    log_dir: Path
    log_max_size_mb: Annotated[int, Field(ge=1)]
    log_backup_count: Annotated[int, Field(ge=0)]

    groq_api_key: str
    groq_base_url: str
    llm_model: str
    llm_timeout_seconds: Annotated[float, Field(gt=0)]
    llm_max_retries: Annotated[int, Field(ge=0)]
    vision_model: str
    max_image_size_mb: int
    max_document_size_mb: int
    max_document_chars: int
    max_history_messages: Annotated[int, Field(ge=1)]
    system_instructions: str


@lru_cache
def get_settings() -> Settings:
    return Settings()
