"""
Test cases for the core configuration.
"""

from crease_capital.core.config import settings


def test_project_name():
    assert settings.PROJECT_NAME == "Crease Capital: Sharp NHL Market Intelligence"
