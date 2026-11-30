"""ResolveDock backend configuration loaded from environment variables."""

from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings. All secrets stay out of source control."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "ResolveDock API"
    app_version: str = "0.1.0"
    environment: str = Field(default="development", description="development | staging | production")
    log_level: str = "INFO"
    log_json: bool = False

    # HTTP / CORS
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Google Cloud Platform (uses local ADC locally, attached SA on Cloud Run)
    gcp_project_id: str = "resolvedock-hackathon"
    gcp_region: str = "asia-south1"
    firestore_database: str = "(default)"
    gcs_evidence_bucket: str = "resolvedock-hackathon-evidence"

    # Gemini Live configuration (verified and wired in Phase 6)
    gemini_live_model: str = "gemini-3.8-live"
    ws_auth_timeout_seconds: int = 10

    # Private GCS evidence upload limits
    evidence_max_bytes: int = 10 * 1024 * 1024  # 10 MB

    # Non-production local/test identity header opt-in (strictly ignored in production)
    allow_test_identity_headers: bool = False

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
