from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # App
    app_name: str = "dbt Cost Radar"
    app_version: str = "0.1.0"
    debug: bool = False

    # Database (Supabase PostgreSQL)
    database_url: str = "postgresql+asyncpg://postgres:password@localhost:5432/costradar"

    # Auth
    api_key_salt: str = "change-this-to-a-random-string"

    # Anthropic (Claude API for recommendations)
    anthropic_api_key: str = ""

    # Slack (for alert delivery)
    # Users configure their own webhook URLs per tenant

    # Email (Resend)
    resend_api_key: str = ""
    from_email: str = "alerts@dbtcostradar.dev"

    # Anomaly detection
    anomaly_threshold_sigma: float = 2.0  # flag if cost > 2 standard deviations above baseline

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
