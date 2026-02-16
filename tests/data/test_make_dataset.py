"""
Test cases for make_dataset.py
"""

from unittest.mock import patch

from crease_capital.data.make_dataset import main


def test_make_dataset_main(caplog):
    with patch("crease_capital.data.make_dataset.logger.info") as mock_logger_info:
        main()
        mock_logger_info.assert_any_call("Generating dataset...")
        mock_logger_info.assert_any_call("Dataset generated successfully.")
