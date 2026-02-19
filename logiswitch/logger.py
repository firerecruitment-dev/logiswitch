"""Logging configuration for Logiswitch."""

import logging
import os
import sys


def setup_logging(level: str = "INFO"):
    """Configure logging to both console and file.

    Log file is stored at ~/.logiswitch/logiswitch.log
    """
    log_level = getattr(logging, level.upper(), logging.INFO)

    # Create log directory
    home = os.path.expanduser("~")
    log_dir = os.path.join(home, ".logiswitch")
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "logiswitch.log")

    # Format
    fmt = "%(asctime)s [%(levelname)-7s] %(name)s: %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"

    # Root logger
    root = logging.getLogger()
    root.setLevel(log_level)

    # Console handler
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(log_level)
    console.setFormatter(logging.Formatter(fmt, datefmt))
    root.addHandler(console)

    # File handler (rotating would be nice but keep it simple)
    try:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)  # Always log debug to file
        file_handler.setFormatter(logging.Formatter(fmt, datefmt))
        root.addHandler(file_handler)
    except Exception:
        logging.warning("Could not create log file at %s", log_file)

    logging.info("Logging initialized (level=%s, file=%s)", level, log_file)
