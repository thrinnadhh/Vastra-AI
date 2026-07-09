"""Unit tests for structured logging setup."""

import logging

from app.core.config import Settings
from app.core.logging import get_logger, setup_logging


def test_setup_logging_console_mode() -> None:
    settings = Settings(log_json=False, log_level="DEBUG")
    setup_logging(settings)
    logger = get_logger("test")
    assert logger is not None
    root = logging.getLogger()
    assert root.level == logging.DEBUG


def test_setup_logging_json_mode() -> None:
    settings = Settings(log_json=True, log_level="INFO")
    setup_logging(settings)
    root = logging.getLogger()
    assert root.level == logging.INFO
