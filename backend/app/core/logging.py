"""Centralized logging configuration for MockSarthi."""

import logging
import sys


def configure_logging(log_level: str = "INFO") -> logging.Logger:
    """Configure root logging and return the application logger."""
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)

    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )

    logger = logging.getLogger("mocksarthi")
    logger.setLevel(numeric_level)
    return logger


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced logger under mocksarthi."""
    return logging.getLogger(f"mocksarthi.{name}")
