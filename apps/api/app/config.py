from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    secret_key: str = Field(..., min_length=32)
    database_url: str
    redis_url: str = "redis://localhost:6379/0"

    access_token_minutes: int = 15
    refresh_token_days: int = 14
    jwt_algorithm: str = "HS256"

    local_storage_path: str = "./data/documents"

    s3_endpoint_url: str | None = None
    s3_bucket: str = "workloom-documents"
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_region: str = "us-east-1"

    oidc_issuer: str | None = None
    oidc_client_id: str | None = None
    oidc_client_secret: str | None = None
    oidc_redirect_uri: str | None = None
    oidc_scopes: str = "openid email profile"

    frontend_base_url: str = "http://localhost:3000"

    github_token: str | None = None  # optional — raises the unauthenticated 60 req/hour rate limit

    @property
    def github_configured(self) -> bool:
        return bool(self.github_token)

    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_chat_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"

    gemini_api_key: str | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    gemini_chat_model: str = "gemini-2.0-flash"
    gemini_embedding_model: str = "text-embedding-004"

    ollama_base_url: str = "http://localhost:11434"
    ollama_embedding_model: str = "nomic-embed-text"
    ollama_chat_model: str = "llama3.2:3b"

    # All document chunk embeddings share one vector column width (see models/document.py
    # EMBEDDING_DIM). Providers are asked to produce vectors of this size so switching the default
    # provider never requires a schema migration.
    embedding_dimensions: int = 768

    default_ai_provider: Literal["ollama", "openai", "gemini"] = "ollama"

    cors_origins: list[str] = ["http://localhost:3000"]

    @property
    def oidc_configured(self) -> bool:
        return bool(self.oidc_issuer and self.oidc_client_id and self.oidc_client_secret)

    @property
    def openai_configured(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def s3_configured(self) -> bool:
        return bool(self.s3_endpoint_url and self.s3_access_key and self.s3_secret_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
