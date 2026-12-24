from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://rosteriq:rosteriq@localhost:5432/rosteriq"
    nfl_season: int = Field(default=2026, ge=2023, le=2100)
    nba_season: int = Field(default=2026, ge=2023, le=2100)
    sleeper_cache: str = "/home/appuser/.cache/rosteriq/sleeper-nfl.json"
    yahoo_client_id: str = ""
    yahoo_client_secret: SecretStr = SecretStr("")
    yahoo_token_key: SecretStr = SecretStr("")
    yahoo_redirect_uri: str = ""
    espn_s2: SecretStr = SecretStr("")
    espn_swid: SecretStr = SecretStr("")


@lru_cache
def get_settings() -> Settings:
    return Settings()
