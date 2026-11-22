from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    app_name: str = "FDIQ"
    environment: Literal["development", "test", "staging", "production"] = "development"
    log_level: str = "INFO"
    database_url: str = (
        "postgresql+asyncpg://fdiq_runtime:fdiq-runtime-password@localhost:5433/fdiq"
    )
    migration_database_url: str | None = None
    redis_url: str = "redis://localhost:6379/0"
    keycloak_url: str = "http://localhost:8080"
    keycloak_public_url: str = "http://localhost:8080"
    keycloak_realm: str = "fdiq"
    keycloak_audience: str = "fdiq-api"
    keycloak_admin_username: str = "admin"
    keycloak_admin_password: SecretStr = SecretStr("admin-local-password")
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    microsoft_client_id: str | None = None
    microsoft_client_secret: SecretStr | None = None
    microsoft_tenant_id: str = "common"
    web_url: str = "http://localhost:3000"
    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: SecretStr = SecretStr("minio-local-password")
    s3_bucket: str = "fdiq-local"
    s3_region: str = "us-east-1"
    smtp_host: str = "localhost"
    smtp_port: int = Field(default=1025, ge=1, le=65535)
    ai_provider: Literal["anthropic", "ollama", "fake"] = "fake"
    ai_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("ANTHROPIC_API_KEY", "anthropic_api_key", "AI_API_KEY"),
    )
    ai_model: str = "claude-3-5-sonnet-latest"
    embeddings_provider: Literal["fastembed", "fake", "remote"] = "fake"
    embeddings_api_url: str | None = None
    embeddings_api_key: SecretStr | None = None
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    ollama_base_url: str = "http://localhost:11434"
    otel_exporter_otlp_endpoint: str | None = None

    @model_validator(mode="after")
    def validate_provider_config(self) -> "Settings":
        if self.embeddings_provider == "remote" and not self.embeddings_api_url:
            raise ValueError(
                "EMBEDDINGS_PROVIDER=remote requires EMBEDDINGS_API_URL; "
                "use EMBEDDINGS_PROVIDER=fake for offline mode."
            )
        if self.google_client_id and not self.google_client_secret:
            raise ValueError("GOOGLE_CLIENT_ID requires GOOGLE_CLIENT_SECRET.")
        if self.microsoft_client_id and not self.microsoft_client_secret:
            raise ValueError("MICROSOFT_CLIENT_ID requires MICROSOFT_CLIENT_SECRET.")
        return self

    @property
    def effective_anthropic_api_key(self) -> SecretStr | None:
        return self.anthropic_api_key or self.ai_api_key


@lru_cache
def get_settings() -> Settings:
    return Settings()
