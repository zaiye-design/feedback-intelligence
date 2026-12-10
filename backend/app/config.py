"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Feedback Intelligence"
    app_env: str = "development"
    api_prefix: str = "/api"

    database_url: str = (
        "postgresql+psycopg2://feedback:feedback_local_dev@127.0.0.1:5435/feedback_intelligence_release_dev"
    )
    db_pool_size: int = 5
    db_max_overflow: int = 5

    cors_origins: str = "http://127.0.0.1:3202,http://localhost:3202"

    # CSV staging: uploaded files wait here between preview and commit.
    staging_dir: Path = BASE_DIR / ".staging"
    staging_ttl_minutes: int = 120
    max_upload_bytes: int = 20 * 1024 * 1024
    preview_row_limit: int = 20
    max_body_chars: int = 200_000

    default_source_name: str = "Cherry Studio"

    # --- Stage 2: LLM provider configuration -------------------------------
    # Provider is "openai_compat" for any OpenAI-compatible endpoint. "mock"
    # is a deterministic local provider used only for development / tests and
    # is always surfaced as mock in the UI. When LLM_API_KEY is empty the API
    # reports "not_configured" and refuses to call any model.
    llm_provider: str = "openai_compat"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 60.0
    llm_max_retries: int = 2
    llm_max_tokens: int = 8000
    llm_temperature: float = 0.1
    llm_json_mode: bool = True
    prompt_version: str = "stage3.7-v1"
    auto_eval_mock_judge: bool = False
    analysis_batch_limit: int = 20

    @property
    def llm_configured(self) -> bool:
        if self.llm_provider == "mock":
            return True
        return bool(self.llm_api_key.strip())

    @property
    def llm_masked_key(self) -> str:
        key = self.llm_api_key.strip()
        if not key:
            return ""
        if len(key) <= 8:
            return "*" * len(key)
        return f"{key[:4]}***{key[-4:]}"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.staging_dir.mkdir(parents=True, exist_ok=True)
    return settings
