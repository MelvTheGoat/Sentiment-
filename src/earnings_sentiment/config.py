"""App settings, read from environment variables (or a local .env file)."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """All settings in one place. Every field maps to an env variable of the same name."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Storage
    database_url: str = "sqlite:///data/earnings_sentiment.db"
    data_dir: Path = Path("data")

    # SEC asks every automated client to say who it is, with a contact email.
    # Example: "earnings-sentiment yourname@example.com"
    sec_user_agent: str = ""
    # SEC allows at most 10 requests per second. We stay well below that.
    sec_max_requests_per_second: float = Field(default=5.0, gt=0, le=10)

    # Which history to collect
    history_start: str = "2021-01-01"

    # Scoring
    finbert_model: str = "ProsusAI/finbert"
    finbert_batch_size: int = 32
    # Where downloaded model weights are kept.
    model_dir: Path = Path("models")
    lm_dictionary_url: str = (
        "https://drive.usercontent.google.com/download"
        "?id=1iq2RUf8qGFEAk1g8wQntP3habOnR3fXF&export=download&confirm=t"
    )
    # Optional LLM scorer. Off by default because it costs money per call.
    # The API key is read from ANTHROPIC_API_KEY by the client library.
    llm_scorer_enabled: bool = False
    llm_model: str = "claude-opus-5-5"
    llm_effort: str = "low"
    llm_max_documents: int = 50

    # Evaluation
    trading_cost_bps: float = 10.0

    # API
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://localhost:5173",
    ]
    port: int = 8000

    # Worker: time of day (US Eastern) for the daily run, as HH:MM
    worker_run_at: str = "18:30"

    log_level: str = "INFO"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """Allow a plain comma-separated string, e.g. "https://a.com,https://b.com"."""
        if isinstance(value, str):
            if value.strip().startswith("["):
                return json.loads(value)
            return [part.strip() for part in value.split(",") if part.strip()]
        return value

    @field_validator("llm_model", mode="before")
    @classmethod
    def _default_model_when_blank(cls, value: object) -> object:
        return value or "claude-opus-5-5"

    @field_validator("database_url")
    @classmethod
    def _fix_postgres_scheme(cls, value: str) -> str:
        """Hosts often give "postgres://" URLs. SQLAlchemy needs a driver name."""
        if value.startswith("postgres://"):
            value = "postgresql://" + value.removeprefix("postgres://")
        if value.startswith("postgresql://"):
            value = "postgresql+psycopg://" + value.removeprefix("postgresql://")
        return value

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "http_cache"


@lru_cache
def get_settings() -> Settings:
    return Settings()
