"""Configuration loading, saving, and management."""

import json
import logging
import os
from dataclasses import asdict, dataclass, field
from typing import List, Optional

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_NAME = "logiswitch_config.json"


@dataclass
class DeviceConfig:
    """Saved configuration for a single device."""
    name: str = ""
    transport: str = ""               # "receiver" or "bluetooth"
    vid: int = 0
    pid: int = 0
    device_index: int = 0
    change_host_index: Optional[int] = None  # Pin feature index to skip discovery
    hid_path: Optional[str] = None           # Pin specific HID path


@dataclass
class Config:
    """Application configuration."""
    auto_discover: bool = True
    log_level: str = "INFO"
    switch_delay_ms: int = 50
    devices: List[DeviceConfig] = field(default_factory=list)

    @classmethod
    def load(cls, path: Optional[str] = None) -> "Config":
        """Load config from JSON file. Returns defaults if file doesn't exist."""
        if path is None:
            path = cls._default_path()

        if not os.path.exists(path):
            logger.info("No config file found at %s, using defaults", path)
            return cls()

        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)

            devices = [
                DeviceConfig(**d) for d in data.get("devices", [])
            ]
            return cls(
                auto_discover=data.get("auto_discover", True),
                log_level=data.get("log_level", "INFO"),
                switch_delay_ms=data.get("switch_delay_ms", 50),
                devices=devices,
            )
        except Exception as e:
            logger.warning("Failed to load config from %s: %s", path, e)
            return cls()

    def save(self, path: Optional[str] = None):
        """Save config to JSON file."""
        if path is None:
            path = self._default_path()

        data = {
            "auto_discover": self.auto_discover,
            "log_level": self.log_level,
            "switch_delay_ms": self.switch_delay_ms,
            "devices": [asdict(d) for d in self.devices],
        }

        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            logger.info("Config saved to %s", path)
        except Exception as e:
            logger.error("Failed to save config to %s: %s", path, e)

    @staticmethod
    def _default_path() -> str:
        """Get the default config file path (next to the package)."""
        # Store config in user's home directory under .logiswitch/
        home = os.path.expanduser("~")
        config_dir = os.path.join(home, ".logiswitch")
        return os.path.join(config_dir, DEFAULT_CONFIG_NAME)
