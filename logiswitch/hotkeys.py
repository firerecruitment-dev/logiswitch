"""Global hotkey listener using platform-native APIs.

Windows: Uses RegisterHotKey + dedicated message pump thread.
macOS:   Uses Quartz CGEvent taps (requires root or Input Monitoring permission).
"""

import logging
import platform
import threading
from typing import Callable, Dict, List

logger = logging.getLogger(__name__)

IS_WINDOWS = platform.system() == "Windows"
IS_MAC = platform.system() == "Darwin"


class HotkeyListener:
    def __init__(self, on_switch):
        self.on_switch = on_switch
        self._impl = None

    def start(self):
        if IS_WINDOWS:
            self._impl = _WindowsHotkeyListener(self._on_hotkey)
        else:
            self._impl = _QuartzHotkeyListener(self._on_hotkey)
        self._impl.start()

    def stop(self):
        if self._impl:
            self._impl.stop()
            self._impl = None

    def _on_hotkey(self, channel):
        logger.info("Hotkey triggered: switch to channel %d", channel)
        threading.Thread(target=self.on_switch, args=(channel,), daemon=True).start()


class _WindowsHotkeyListener:
    MOD_CONTROL = 0x0002
    MOD_SHIFT = 0x0004
    MOD_NOREPEAT = 0x4000
    WM_HOTKEY = 0x0312
    WM_QUIT = 0x0012
    HOTKEYS = {1: 0x31, 2: 0x32, 3: 0x33}

    def __init__(self, callback):
        self._callback = callback
        self._thread = None
        self._thread_id = None

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True, name="hotkey-pump")
        self._thread.start()

    def stop(self):
        if self._thread_id is not None:
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(self._thread_id, self.WM_QUIT, 0, 0)
        if self._thread is not None:
            self._thread.join(timeout=3)
            self._thread = None
        logger.info("Windows hotkey listener stopped")

    def _run(self):
        import ctypes
        import ctypes.wintypes as wintypes
        user32 = ctypes.windll.user32
        self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        mods = self.MOD_CONTROL | self.MOD_SHIFT | self.MOD_NOREPEAT
        registered = []
        for channel, vk in self.HOTKEYS.items():
            ok = user32.RegisterHotKey(None, channel, mods, vk)
            if ok:
                registered.append(channel)
            else:
                err = ctypes.get_last_error()
                logger.error("Failed to register Ctrl+Shift+%d (error=%d)", channel, err)
        if registered:
            logger.info("Windows hotkey listener active (Ctrl+Shift+%s)", "/".join(str(c) for c in registered))
        else:
            logger.error("No hotkeys could be registered!")
            return
        msg = wintypes.MSG()
        while True:
            ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if ret <= 0:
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
        for channel in registered:
            user32.UnregisterHotKey(None, channel)


class _QuartzHotkeyListener:
    KEYCODE_MAP = {18: 1, 19: 2, 20: 3}
    kCGEventFlagMaskShift = 0x00020000
    kCGEventFlagMaskCommand = 0x00100000

    def __init__(self, callback):
        self._callback = callback
        self._thread = None
        self._running = False
        self._run_loop_ref = None

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True, name="quartz-hotkey")
        self._thread.start()

    def stop(self):
        self._running = False
        if self._run_loop_ref is not None:
            import Quartz
            Quartz.CFRunLoopStop(self._run_loop_ref)
        if self._thread is not None:
            self._thread.join(timeout=3)
            self._thread = None
        logger.info("Hotkey listener stopped")

    def _run(self):
        import Quartz
        from Quartz import (
            CGEventTapCreate, kCGSessionEventTap, kCGHeadInsertEventTap,
            kCGEventKeyDown, CGEventTapEnable, CFMachPortCreateRunLoopSource,
            CFRunLoopGetCurrent, CFRunLoopAddSource, CFRunLoopRun,
            kCFRunLoopCommonModes, CGEventGetIntegerValueField,
            CGEventGetFlags, kCGKeyboardEventKeycode,
        )

        def tap_callback(proxy, event_type, event, refcon):
            try:
                keycode = CGEventGetIntegerValueField(event, kCGKeyboardEventKeycode)
                flags = CGEventGetFlags(event)
                has_cmd = bool(flags & self.kCGEventFlagMaskCommand)
                has_shift = bool(flags & self.kCGEventFlagMaskShift)
                if has_cmd and has_shift and keycode in self.KEYCODE_MAP:
                    channel = self.KEYCODE_MAP[keycode]
                    logger.info("Quartz hotkey detected: Cmd+Shift+%d (keycode=%d)", channel, keycode)
                    try:
                        self._callback(channel)
                    except Exception as e:
                        logger.error("Hotkey callback error: %s", e)
            except Exception as e:
                logger.error("Event tap callback error: %s", e)
            return event

        tap = CGEventTapCreate(
            kCGSessionEventTap, kCGHeadInsertEventTap, 0,
            Quartz.CGEventMaskBit(kCGEventKeyDown), tap_callback, None,
        )
        if tap is None:
            logger.error("Failed to create CGEvent tap. Run with sudo and grant Input Monitoring.")
            return

        source = CFMachPortCreateRunLoopSource(None, tap, 0)
        self._run_loop_ref = CFRunLoopGetCurrent()
        CFRunLoopAddSource(self._run_loop_ref, source, kCFRunLoopCommonModes)
        CGEventTapEnable(tap, True)
        logger.info("Quartz hotkey listener active (Cmd+Shift+1/2/3)")
        CFRunLoopRun()
