#!/usr/bin/env python3
"""Logiswitch Simple - reliable Ctrl+Shift+1/2/3 device switcher."""
import hid
import time
import threading
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
log = logging.getLogger('logiswitch')

DEVICES = [
    (0xB35B, 'MX Keys', 0x09),
    (0xB023, 'MX Master 3', 0x0A),
]

def switch_to_host(host_index):
    """Open devices fresh each time and send switch command."""
    log.info('Switching to host %d (channel %d)', host_index, host_index + 1)
    for pid, name, feat_idx in DEVICES:
        devs = hid.enumerate(0x046D, pid)
        path = None
        for d in devs:
            if d.get('usage_page', 0) == 0xFF43:
                path = d['path']
                break
        if not path:
            log.warning('%s: no FF43 interface', name)
            continue
        try:
            h = hid.device()
            h.open_path(path)
            h.set_nonblocking(1)
            func_byte = (0x01 << 4) | 0x0E
            msg = [0x11, 0xFF, feat_idx, func_byte, host_index] + [0] * 15
            h.write(msg)
            log.info('%s: switched to host %d', name, host_index)
            h.close()
        except Exception as e:
            log.error('%s: %s', name, e)
        time.sleep(0.1)

def start_hotkey_listener():
    """Listen for Ctrl+Shift+1/2/3 using Quartz event tap."""
    import Quartz
    from Quartz import (
        CGEventTapCreate, kCGSessionEventTap, kCGHeadInsertEventTap,
        kCGEventKeyDown, CGEventTapEnable, CFMachPortCreateRunLoopSource,
        CFRunLoopGetCurrent, CFRunLoopAddSource, CFRunLoopRun,
        kCFRunLoopCommonModes, CGEventGetIntegerValueField,
        CGEventGetFlags, kCGKeyboardEventKeycode,
    )

    KEYCODE_MAP = {18: 0, 19: 1, 20: 2}
    MASK_CMD = 0x00040000
    MASK_SHIFT = 0x00020000

    def callback(proxy, event_type, event, refcon):
        try:
            keycode = CGEventGetIntegerValueField(event, kCGKeyboardEventKeycode)
            flags = CGEventGetFlags(event)
            if (flags & MASK_CMD) and (flags & MASK_SHIFT) and keycode in KEYCODE_MAP:
                host = KEYCODE_MAP[keycode]
                log.info('Hotkey: Ctrl+Shift+%d', host + 1)
                threading.Thread(target=switch_to_host, args=(host,), daemon=True).start()
        except Exception as e:
            log.error('Callback error: %s', e)
        return event

    tap = CGEventTapCreate(
        kCGSessionEventTap, kCGHeadInsertEventTap, 0,
        Quartz.CGEventMaskBit(kCGEventKeyDown), callback, None,
    )
    if tap is None:
        log.error('Failed to create event tap. Run with sudo.')
        return

    source = CFMachPortCreateRunLoopSource(None, tap, 0)
    loop = CFRunLoopGetCurrent()
    CFRunLoopAddSource(loop, source, kCFRunLoopCommonModes)
    CGEventTapEnable(tap, True)
    log.info('Hotkey listener active: Ctrl+Shift+1/2/3')
    CFRunLoopRun()

if __name__ == '__main__':
    log.info('Logiswitch Simple starting...')
    for pid, name, feat_idx in DEVICES:
        devs = hid.enumerate(0x046D, pid)
        found = any(d.get('usage_page', 0) == 0xFF43 for d in devs)
        log.info('%s: %s', name, 'found' if found else 'NOT FOUND')
    log.info('Starting hotkey listener (Ctrl+Shift+1/2/3)...')
    start_hotkey_listener()
