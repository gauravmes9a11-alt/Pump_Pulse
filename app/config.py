from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Runtime configuration for PumpPulse AI."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "PumpPulse AI"
    app_env: str = "production"
    port: int = int(os.environ.get("PORT", "8080"))

    # Gemini API models
    gemini_api_key: str = ""
    gemini_api_base: str = "https://generativelanguage.googleapis.com/v1beta"
    decisions_model: str = "gemini-decision-1"
    fast_model: str = "gemini-4-hydrogen"
    reasoning_model: str = "gemini-4-neon"

    # Guardrail threshold: predictions below this confidence escalate to station supervisor
    confidence_threshold: float = 0.82

    # Storage backend: Firestore if google_cloud_project is set & SDK available, else local JSON
    google_cloud_project: str = ""
    firestore_collection_prefix: str = "pumppulse"
    local_store_path: str = str(BASE_DIR / "data" / "pumppulse_store.json")
    sops_path: str = str(BASE_DIR / "sops" / "forecourt_sops.json")

    # Autonomous health-check trigger cadence (seconds)
    health_check_interval_seconds: int = 45
    enable_background_health_checks: bool = True

    @property
    def live_gemini_enabled(self) -> bool:
        return bool(self.gemini_api_key.strip())

    @property
    def firestore_enabled(self) -> bool:
        return bool(self.google_cloud_project.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
