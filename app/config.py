"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for AutoFlow AI."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AutoFlow AI"
    app_env: str = "development"
    log_level: str = "INFO"
    api_host: str = "127.0.0.1"
    api_port: int = 8000

    # Supports both PostgreSQL and SQLite out of the box
    database_url: str = "sqlite:///./data/autoflow.db"

    # File storage & attachment safety limits
    upload_dir: str = "./data/resumes"
    max_upload_size_mb: int = 5

    # Semantic matching configuration
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    use_local_transformer: bool = True

    # Optional LLM configuration ("none" | "openai" | "gemini" | "ollama")
    llm_provider: str = "none"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    ollama_base_url: str = "http://localhost:11434"

    # Gmail API credentials
    gmail_credentials_file: str = "./credentials.json"
    gmail_token_file: str = "./token.json"
    gmail_poll_query: str = "is:unread label:INBOX"

    # n8n integration
    n8n_webhook_secret: str = "change-me-in-production"
    n8n_approval_callback_url: str = ""

    @property
    def upload_path(self) -> Path:
        path = Path(self.upload_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
