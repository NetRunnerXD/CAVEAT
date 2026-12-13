"""Central configuration (Pydantic BaseSettings, .env loader)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # --- LLM verifier -----------------------------------------------------
    # Gemini is the default provider; ollama stays available behind the switch.
    LLM_PROVIDER: Literal["gemini", "ollama", "none"] = "gemini"
    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.1"
    LLM_TIMEOUT_S: float = 30.0

    # --- Data -------------------------------------------------------------
    DATA_DIR: Path = REPO_DIR / "data"

    # --- API --------------------------------------------------------------
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    @property
    def raw_dir(self) -> Path:
        return self.DATA_DIR / "raw"

    @property
    def processed_dir(self) -> Path:
        return self.DATA_DIR / "processed"

    @property
    def kg_path(self) -> Path:
        return self.processed_dir / "safety_kg.pkl"

    @property
    def kg_summary_path(self) -> Path:
        return self.processed_dir / "safety_kg_summary.json"

    @property
    def models_dir(self) -> Path:
        return self.processed_dir / "cyp450_models"

    @property
    def duckdb_path(self) -> Path:
        return self.processed_dir / "safety.duckdb"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    s = Settings()
    s.DATA_DIR = s.DATA_DIR.resolve()
    s.raw_dir.mkdir(parents=True, exist_ok=True)
    s.processed_dir.mkdir(parents=True, exist_ok=True)
    return s


settings = get_settings()
