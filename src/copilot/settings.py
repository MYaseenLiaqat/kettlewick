"""Settings come from environment variables (or a git-ignored .env file)."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    data_dir: Path = Path("kettlewick")  # holds data/ and policies/
    today: date = date(2026, 11, 30)  # the assessment's "today"
    holidays: str = ""  # comma-separated YYYY-MM-DD; none are supplied with the data

    llm_provider: str = "groq"  # "groq" or "none"
    llm_model: str = "openai/gpt-oss-20b"
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_timeout_s: float = 10.0
    groq_api_key: str = ""

    def holiday_set(self) -> frozenset[date]:
        parts = [p.strip() for p in self.holidays.split(",") if p.strip()]
        return frozenset(date.fromisoformat(p) for p in parts)
