"""
Configuration for the project.
"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """
    Project settings.
    """

    # Example setting
    PROJECT_NAME: str = "Crease Capital: Sharp NHL Market Intelligence"


settings = Settings()
