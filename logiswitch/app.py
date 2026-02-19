"""Application orchestrator - ties together all components."""

import logging

from .config import Config
from .device_manager import DeviceManager
from .hotkeys import HotkeyListener
from .platform_utils import check_platform_permissions, get_modifier_name
from .tray import TrayApp

logger = logging.getLogger(__name__)


class App:
    """Main application orchestrator.

    Manages the lifecycle of device discovery, hotkey listening,
    and system tray integration.
    """

    def __init__(self):
        self.config = Config.load()
        self.device_manager = DeviceManager()
        self.hotkey_listener = HotkeyListener(self.switch_channel)
        self.tray = TrayApp(self)
        self._running = False

    def run(self):
        """Main entry point. Runs the tray on the main thread (blocks)."""
        logger.info("Logiswitch starting...")
        check_platform_permissions()

        mod = get_modifier_name()
        logger.info("Hotkeys: %s+Shift+1/2/3 to switch channels", mod)

        self._running = True
        # tray.run() blocks on the main thread (required for macOS)
        # Background services are started via the tray setup callback
        self.tray.run()

    def start_background_services(self):
        """Called from the tray setup thread after the icon is ready."""
        logger.info("Starting background services...")

        # Discover devices
        try:
            self.device_manager.discover_devices()
        except Exception as e:
            logger.error("Device discovery failed: %s", e)

        if not self.device_manager.devices:
            logger.warning(
                "No Logitech devices with CHANGE_HOST support found. "
                "Make sure your devices are connected and try Re-scan from the tray."
            )
            self.tray.notify(
                "No compatible devices found. Try Re-scan from the tray menu."
            )
        else:
            count = len(self.device_manager.devices)
            logger.info("Found %d device(s). Opening HID handles...", count)
            self.device_manager.open_all()
            self.tray.notify(
                f"Ready! {count} device(s) found. "
                f"Use {get_modifier_name()}+Shift+1/2/3 to switch."
            )

        # Start hotkey listener
        self.hotkey_listener.start()
        logger.info("Logiswitch is running.")

    def switch_channel(self, channel: int):
        """Switch all devices to the given channel (1-based).

        Converts to 0-based host index for the HID++ protocol.
        """
        if channel < 1 or channel > 3:
            logger.error("Invalid channel: %d (must be 1-3)", channel)
            return

        host_index = channel - 1
        logger.info("Switching all devices to channel %d (host_index=%d)", channel, host_index)

        try:
            self.device_manager.switch_all_devices(host_index)
            logger.info("Switch command sent for channel %d", channel)
        except Exception as e:
            logger.error("Failed to switch to channel %d: %s", channel, e)

    def rescan_devices(self):
        """Re-enumerate and discover devices."""
        logger.info("Re-scanning devices...")
        self.device_manager.close_all()

        try:
            self.device_manager.discover_devices()
            self.device_manager.open_all()

            count = len(self.device_manager.devices)
            if count > 0:
                self.tray.notify(f"Re-scan complete: {count} device(s) found.")
            else:
                self.tray.notify("Re-scan complete: no compatible devices found.")
        except Exception as e:
            logger.error("Re-scan failed: %s", e)
            self.tray.notify("Re-scan failed. Check logs.")

    def shutdown(self):
        """Clean shutdown of all components."""
        logger.info("Shutting down...")
        self._running = False
        self.hotkey_listener.stop()
        self.device_manager.close_all()
        logger.info("Shutdown complete.")
