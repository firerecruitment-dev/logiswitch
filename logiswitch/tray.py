"""System tray icon and menu using pystray."""

import logging
import threading
from typing import TYPE_CHECKING

from PIL import Image, ImageDraw, ImageFont
import pystray

if TYPE_CHECKING:
    from .app import App

logger = logging.getLogger(__name__)


def create_icon_image() -> Image.Image:
    """Generate a simple 64x64 tray icon with 'LS' text."""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Background circle
    draw.ellipse([2, 2, size - 2, size - 2], fill=(0, 120, 212), outline=(255, 255, 255), width=2)

    # "LS" text centered
    try:
        font = ImageFont.truetype("arial", 24)
    except (OSError, IOError):
        try:
            font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 24)
        except (OSError, IOError):
            font = ImageFont.load_default()

    text = "LS"
    bbox = draw.textbbox((0, 0), text, font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    x = (size - text_w) / 2
    y = (size - text_h) / 2 - 2
    draw.text((x, y), text, fill="white", font=font)

    return img


class TrayApp:
    """System tray icon with channel switching menu."""

    def __init__(self, app: "App"):
        self.app = app
        self.icon: pystray.Icon = None

    def run(self):
        """Create and run the tray icon. Blocks on the main thread."""
        image = create_icon_image()

        menu = pystray.Menu(
            pystray.MenuItem("Logiswitch", None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Switch to Channel 1",
                lambda _icon, _item: self._switch(1),
            ),
            pystray.MenuItem(
                "Switch to Channel 2",
                lambda _icon, _item: self._switch(2),
            ),
            pystray.MenuItem(
                "Switch to Channel 3",
                lambda _icon, _item: self._switch(3),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Re-scan Devices",
                lambda _icon, _item: self._rescan(),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", lambda _icon, _item: self._quit()),
        )

        self.icon = pystray.Icon("logiswitch", image, "Logiswitch", menu)
        self.icon.run(setup=self._on_ready)

    def _on_ready(self, icon: pystray.Icon):
        """Called when the tray icon is ready. Starts background services."""
        icon.visible = True
        logger.info("Tray icon ready")

        # Start background services in a thread so tray remains responsive
        thread = threading.Thread(
            target=self.app.start_background_services,
            daemon=True,
        )
        thread.start()

    def _switch(self, channel: int):
        """Trigger channel switch from tray menu."""
        threading.Thread(
            target=self.app.switch_channel,
            args=(channel,),
            daemon=True,
        ).start()

    def _rescan(self):
        """Trigger device re-scan from tray menu."""
        threading.Thread(
            target=self.app.rescan_devices,
            daemon=True,
        ).start()

    def _quit(self):
        """Quit the application."""
        logger.info("Quit requested from tray")
        self.app.shutdown()
        if self.icon:
            self.icon.stop()

    def notify(self, message: str):
        """Show a tray notification if supported."""
        if self.icon:
            try:
                self.icon.notify(message, "Logiswitch")
            except Exception:
                pass  # Not all platforms support notifications
