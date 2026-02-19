"""Platform detection and permission utilities."""

import logging
import platform
import sys

logger = logging.getLogger(__name__)


def is_windows() -> bool:
    return platform.system() == "Windows"


def is_mac() -> bool:
    return platform.system() == "Darwin"


def is_linux() -> bool:
    return platform.system() == "Linux"


def check_platform_permissions():
    """Check and warn about platform-specific permission requirements."""
    if is_mac():
        logger.info(
            "macOS detected. The `keyboard` package requires root on macOS "
            "(uses event tapping). Run with: sudo python -m logiswitch"
        )
        logger.info(
            "  Also grant Input Monitoring permission in "
            "System Settings > Privacy & Security."
        )

        if not _has_root():
            logger.warning(
                "Not running as root. Hotkeys and Bluetooth HID may not work. "
                "Try: sudo python -m logiswitch"
            )

    elif is_windows():
        logger.debug("Windows detected. No special permissions needed for HID access.")

    elif is_linux():
        logger.info(
            "Linux detected. Ensure your user has access to /dev/hidraw* devices."
        )
        logger.info(
            "  You may need to add a udev rule or run with sudo."
        )


def _has_root() -> bool:
    """Check if running with elevated privileges."""
    try:
        import os
        return os.geteuid() == 0
    except AttributeError:
        # Windows doesn't have geteuid
        return False


def get_modifier_name() -> str:
    """Get the human-readable modifier key name for the current platform."""
    return "Cmd" if is_mac() else "Ctrl"
