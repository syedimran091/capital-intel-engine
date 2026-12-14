from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./cie.db"
    redis_url: str = "redis://localhost:6379/0"
    kafka_bootstrap: str = "localhost:9092"
    kafka_enabled: bool = False  # off by default so the API runs without a broker

    # llm_provider: openai | anthropic | google | ollama | fake
    llm_provider: str = "fake"
    llm_model: str = "gpt-4o-mini"
    ollama_base_url: str = "http://localhost:11434"

    # embedding_provider: hf | fake
    embedding_provider: str = "fake"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dim: int = 384

    http_timeout_s: float = 15.0
    user_agent: str = "capital-intel-engine/0.1 (+https://github.com/imran9289)"


@lru_cache
def get_settings() -> Settings:
    return Settings()
