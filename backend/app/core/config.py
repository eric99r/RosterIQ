from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://rosteriq:rosteriq@localhost:5432/rosteriq"
    nfl_season: int = Field(default=2026, ge=2023, le=2100)
    nba_season: int = Field(default=2026, ge=2023, le=2100)
    sleeper_cache: str = "/home/appuser/.cache/rosteriq/sleeper-nfl.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()
