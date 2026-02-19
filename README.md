# Logiswitch

Cross-platform keyboard shortcut to switch Logitech MX devices between paired computers.

Press **Ctrl+Shift+1/2/3** (Windows) or **Cmd+Shift+1/2/3** (macOS) to instantly switch your MX Master 3 mouse and MX Keys keyboard to channel 1, 2, or 3. Both devices switch simultaneously.

## Why?

Logitech's MX Master and MX Keys support multi-device pairing (up to 3 channels), but switching requires pressing tiny buttons on each device. Logi Options+ Flow can auto-switch, but only when computers are on the same network. Logiswitch gives you a single keyboard shortcut that switches both devices at once — no network required.

## How It Works

Logiswitch uses the Logitech HID++ 2.0 protocol to send a `CHANGE_HOST` command directly to your devices via USB (Unifying/Bolt receiver) or Bluetooth. The program runs as a system tray app and listens for global hotkeys.

## Supported Devices

Any Logitech device that supports HID++ 2.0 and multi-host switching, including:

- MX Master 3 / 3S
- MX Keys / Keys S
- MX Anywhere 3
- MX Ergo
- And other multi-host Logitech devices

## Supported Receivers

- Logitech Unifying receiver
- Logitech Bolt receiver
- Logitech Nano receiver
- Direct Bluetooth

## Installation

### Windows

```bash
pip install -r requirements.txt
```

### macOS

```bash
brew install hidapi
pip install -r requirements.txt
```

## Usage

```bash
python -m logiswitch
```

A system tray icon ("LS") will appear. The program auto-discovers your Logitech devices and registers global hotkeys:

| Shortcut | Action |
|----------|--------|
| Ctrl+Shift+1 (Cmd+Shift+1 on Mac) | Switch to Channel 1 |
| Ctrl+Shift+2 (Cmd+Shift+2 on Mac) | Switch to Channel 2 |
| Ctrl+Shift+3 (Cmd+Shift+3 on Mac) | Switch to Channel 3 |

You can also switch channels from the tray menu.

### Run at Startup

**Windows:** Create a shortcut to `pythonw -m logiswitch` (working directory set to the project folder) in `shell:startup`.

**macOS:** Create a Launch Agent plist in `~/Library/LaunchAgents/`.

## Important Notes

- The program must run on **each computer** you want to switch **from**
- When you switch, both devices disconnect immediately and reconnect on the target channel
- If something goes wrong, you can always use the physical Easy-Switch buttons on your devices
- Logs are written to `~/.logiswitch/logiswitch.log`

## Platform Notes

### Windows
- No special permissions required
- Uses `RegisterHotKey` API for reliable global hotkey detection
- HID communication via `hidapi` (bundled DLL)

### macOS
- Requires `brew install hidapi`
- May require running with `sudo` for keyboard hooks and Bluetooth HID access
- Grant **Input Monitoring** permission in System Settings > Privacy & Security

## Dependencies

- `hidapi` — HID communication with Logitech devices
- `keyboard` — Global hotkey detection (macOS fallback)
- `pystray` — System tray icon
- `Pillow` — Icon image generation

## License

MIT
