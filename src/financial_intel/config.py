"""Application configuration via pydantic-settings (12-factor)."""

from enum import Enum
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class LLMProvider(str, Enum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    OLLAMA = "ollama"


class AppEnv(str, Enum):
    DEVELOPMENT = "development"
    PRODUCTION = "production"
    TEST = "test"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # LLM
    llm_provider: LLMProvider = LLMProvider.OLLAMA
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    llm_model: str = "qwen3.5:4b"
    # OpenAI-compatible base URL (used by openai + ollama providers)
    openai_base_url: str = ""
    # Ollama defaults — no API key required for local inference
    ollama_base_url: str = "http://localhost:11434/v1"

    # App
    app_env: AppEnv = AppEnv.DEVELOPMENT
    log_level: str = "INFO"

    # Cache
    redis_url: str = ""

    # Rate limiting
    rate_limit_per_minute: int = 20

    @property
    def is_production(self) -> bool:
        return self.app_env == AppEnv.PRODUCTION

    @property
    def active_api_key(self) -> str:
        if self.llm_provider == LLMProvider.ANTHROPIC:
            return self.anthropic_api_key
        if self.llm_provider == LLMProvider.OLLAMA:
            return "ollama"
        return self.openai_api_key


@lru_cache
def get_settings() -> Settings:
    return Settings()
