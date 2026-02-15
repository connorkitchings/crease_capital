"""
Test cases for the logging utility.
"""

from crease_capital.utils.logging import logger


def test_logger_name():
    assert logger.name == "Crease Capital: Sharp NHL Market Intelligence"


def test_logger_level():
    assert logger.level == 20  # INFO level
