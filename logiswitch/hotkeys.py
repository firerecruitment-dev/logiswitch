"""Global hotkey listener using platform-native APIs.

Windows: Uses RegisterHotKey + dedicated message pump thread.
         This is the most reliable approach — it's the official Windows API
         for global hotkeys and works from any process context.

macOS:   Falls back to the `keyboard` package (requires root).
"""

import logging
import platform
import threading
from typing import Callable, Dict, List

logger = logging.getLogger(__name__)

IS_WINDOWS = platform.system() == "Windows"
IS_MAC = platform.system() == "Darwin"


class HotkeyListener:
    """Listens for Ctrl+Shift+1/2/3 (Windows) or Cmd+Shift+1/2/3 (macOS)
    and triggers a callback to switch device channels.
    """

    def __init__(self, on_switch: Callable[[int], None]):
        """
        Args:
            on_switch: Callback receiving target channel (1, 2, or 3).
        """
        self.on_switch = on_switch
        self._impl = None

    def start(self):
        """Register global hotkeys using the platform-native API."""
        if IS_WINDOWS:
            self._impl = _WindowsHotkeyListener(self._on_hotkey)
        else:
            self._impl = _KeyboardPackageListener(self._on_hotkey)
        self._impl.start()

    def stop(self):
        """Unregister all hotkeys."""
        if self._impl:
            self._impl.stop()
            self._impl = None

    def _on_hotkey(self, channel: int):
        """Called when a hotkey is triggered."""
        logger.info("Hotkey triggered: switch to channel %d", channel)
        threading.Thread(
            target=self.on_switch,
            args=(channel,),
            daemon=True,
        ).start()


class _WindowsHotkeyListener:
    """Windows implementation using RegisterHotKey + message pump thread."""

    # Windows constants
    MOD_CONTROL = 0x0002
    MOD_SHIFT = 0x0004
    MOD_NOREPEAT = 0x4000
    WM_HOTKEY = 0x0312
    WM_QUIT = 0x0012

    # Virtual key codes for 1, 2, 3
    HOTKEYS: Dict[int, int] = {
        1: 0x31,  # '1'
        2: 0x32,  # '2'
        3: 0x33,  # '3'
    }

    def __init__(self, callback: Callable[[int], None]):
        self._callback = callback
        self._thread = None
        self._thread_id = None

    def start(self):
        """Start the hotkey listener in a dedicated thread with its own
        message pump (required for RegisterHotKey to work)."""
        self._thread = threading.Thread(
            target=self._run, daemon=True, name="hotkey-pump"
        )
        self._thread.start()

    def stop(self):
        """Stop the message pump and unregister hotkeys."""
        if self._thread_id is not None:
            import ctypes
            # Post WM_QUIT to the message pump thread to make it exit
            ctypes.windll.user32.PostThreadMessageW(
                self._thread_id, self.WM_QUIT, 0, 0
            )
        if self._thread is not None:
            self._thread.join(timeout=3)
            self._thread = None
        logger.info("Windows hotkey listener stopped")

    def _run(self):
        """Thread entry: register hotkeys, run message pump, then cleanup."""
        import ctypes
        import ctypes.wintypes as wintypes

        user32 = ctypes.windll.user32

        # Save thread ID so stop() can post WM_QUIT to us
        self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()

        # Register hotkeys on THIS thread (message pump thread)
        mods = self.MOD_CONTROL | self.MOD_SHIFT | self.MOD_NOREPEAT
        registered = []
        for channel, vk in self.HOTKEYS.items():
            ok = user32.RegisterHotKey(None, channel, mods, vk)
            if ok:
                registered.append(channel)
                logger.debug("Registered Ctrl+Shift+%d (vk=0x%02X)", channel, vk)
            else:
                err = ctypes.get_last_error()
                logger.error(
                    "Failed to register Ctrl+Shift+%d (error=%d). "
                    "Another program may have claimed this hotkey.",
                    channel, err,
                )

        if registered:
            logger.info(
                "Windows hotkey listener active (Ctrl+Shift+%s)",
                "/".join(str(c) for c in registered),
            )
        else:
            logger.error("No hotkeys could be registered!")
            return

        # Message pump — runs until WM_QUIT is received
        msg = wintypes.MSG()
        while True:
            ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if ret <= 0:
                # 0 = WM_QUIT, -1 = error
                break
            if msg.message == self.WM_HOTKEY:
                channel = msg.wParam
                if channel in self.HOTKEYS:
                    try:
                        self._callback(channel)
                    except Exception as e:
                        logger.error("Hotkey callback error: %s", e)
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        # Cleanup: unregister hotkeys
        for channel in registered:
            user32.UnregisterHotKey(None, channel)

        logger.debug("Hotkey message pump exited")


class _KeyboardPackageListener:
    """macOS/Linux fallback using the `keyboard` package."""

    def __init__(self, callback: Callable[[int], None]):
        self._callback = callback
        self._hotkeys: List = []

    def start(self):
        import keyboard

        mod = "command" if IS_MAC else "ctrl"
        mod_display = "Cmd" if IS_MAC else "Ctrl"

        for channel in (1, 2, 3):
            combo = f"{mod}+shift+{channel}"
            handle = keyboard.add_hotkey(
                combo,
                self._callback,
                args=(channel,),
                suppress=False,
            )
            self._hotkeys.append(handle)
            logger.debug("Registered hotkey: %s", combo)

        logger.info("Hotkey listener active (%s+Shift+1/2/3)", mod_display)

    def stop(self):
        import keyboard

        for handle in self._hotkeys:
            try:
                keyboard.remove_hotkey(handle)
            except Exception:
                pass
        self._hotkeys.clear()
        logger.info("Hotkey listener stopped")
