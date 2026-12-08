"""Environment-based configuration."""
from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", extra="ignore")

    database_url: str = "postgresql+psycopg://paperwise@127.0.0.1:5433/paperwise"
    test_database_url: str = "postgresql+psycopg://paperwise@127.0.0.1:5433/paperwise_test"

    llm_provider_order: str = "gemini,groq,openrouter,ollama"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-flash-latest"
    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = "openai/gpt-oss-120b"
    openrouter_api_key: SecretStr = SecretStr("")
    openrouter_model: str = "openrouter/free"
    ollama_model: str = ""
    ollama_base_url: str = "http://127.0.0.1:11434/v1"
    llm_timeout_seconds: float = 60.0
    # No new provider is tried once one question has used this long in total.
    llm_total_seconds: float = 90.0

    embedding_model: str = "BAAI/bge-small-en-v1.5"
    reranker_model: str = ""
    ocr_engine: str = "rapidocr"

    data_dir: Path = ROOT_DIR / "data"
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    max_upload_mb: int = 8
    log_level: str = "INFO"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def curated_dir(self) -> Path:
        return self.data_dir / "curated"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"

    @property
    def index_dir(self) -> Path:
        return self.data_dir / "index"


@lru_cache
def get_settings() -> Settings:
    return Settings()
