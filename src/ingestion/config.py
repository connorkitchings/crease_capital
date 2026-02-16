"""Configuration for data ingestion."""

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings

# Load environment variables
env_path = Path(__file__).parent.parent.parent / ".env"
if env_path.exists():
    load_dotenv(env_path)


class IngestionSettings(BaseSettings):
    """Settings for data ingestion pipeline."""

    # API Configuration
    odds_api_key: str = ""
    odds_api_base_url: str = "https://api.the-odds-api.com/v4"
    odds_api_timeout: int = 30

    # Sport Configuration
    sport: str = "icehockey_nhl"
    regions: str = "us"  # Comma-separated list
    markets: str = "h2h,spreads"  # h2h = moneyline, spreads = puck line
    odds_format: str = "american"

    # Rate Limiting
    requests_per_month: int = 500  # Free tier
    max_requests_per_day: int = 48  # 30-min polling = 48/day
    covers_enabled: bool = False
    covers_rate_limit_seconds: int = 6
    covers_timeout: int = 30

    # Database
    database_url: str = ""

    # Logging
    log_level: str = "INFO"
    log_dir: str = "logs"

    class Config:
        env_prefix = ""
        case_sensitive = False

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Build database URL if not provided
        if not self.database_url:
            db = os.getenv("POSTGRES_DB", "crease_capital")
            user = os.getenv("POSTGRES_USER", "postgres")
            password = os.getenv("POSTGRES_PASSWORD", "postgres")
            host = os.getenv("POSTGRES_HOST", "127.0.0.1")
            port = os.getenv("POSTGRES_PORT", "5432")
            self.database_url = f"postgresql://{user}:{password}@{host}:{port}/{db}"


# Global settings instance
settings = IngestionSettings()
