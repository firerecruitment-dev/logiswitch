"""HID++ 2.0 protocol constants and known Logitech device identifiers."""

# --- HID++ Report IDs and Lengths ---
HIDPP_SHORT = 0x10       # Short report ID (7 bytes total)
HIDPP_LONG = 0x11        # Long report ID (20 bytes total)
HIDPP_SHORT_LEN = 7
HIDPP_LONG_LEN = 20

# --- Logitech Vendor ID ---
LOGITECH_VID = 0x046D

# --- Known Receiver PIDs ---
UNIFYING_PIDS = {0xC52B, 0xC532}     # Unifying receivers
NANO_PIDS = {0xC539, 0xC53F}         # Nano receivers
BOLT_PIDS = {0xC548}                  # Bolt receivers
RECEIVER_PIDS = UNIFYING_PIDS | NANO_PIDS | BOLT_PIDS

# --- Known Bluetooth Device PIDs ---
# MX Master 3 variants
MX_MASTER_3_BT_PIDS = {0xB023, 0xB028}
# MX Master 3S variants
MX_MASTER_3S_BT_PIDS = {0xB034, 0xB035}
# MX Keys variants
MX_KEYS_BT_PIDS = {0xB35B, 0xB35F}
# MX Keys S variants
MX_KEYS_S_BT_PIDS = {0xB36E, 0xB378}

KNOWN_BT_PIDS = {
    # MX Master 3
    0xB023: "MX Master 3",
    0xB028: "MX Master 3 (variant)",
    # MX Master 3S
    0xB034: "MX Master 3S",
    0xB035: "MX Master 3S (variant)",
    # MX Keys
    0xB35B: "MX Keys",
    0xB35F: "MX Keys (variant)",
    # MX Keys S
    0xB36E: "MX Keys S",
    0xB378: "MX Keys S (variant)",
    # MX Anywhere 3
    0xB025: "MX Anywhere 3",
    # MX Ergo
    0xB01D: "MX Ergo",
}

# --- HID Usage Page and Usage ---
HIDPP_USAGE_PAGE = 0xFF00
HIDPP_USAGE_PAGE_MACOS_BT = 0xFF43  # macOS Bluetooth vendor-specific HID++ page  # Vendor-specific usage page for HID++ communication
HIDPP_USAGE_SHORT = 0x0001 # Usage for short (7-byte) HID++ messages
HIDPP_USAGE_LONG = 0x0002  # Usage for long (20-byte) HID++ messages

# --- HID++ Feature IDs ---
FEATURE_ROOT = 0x0000           # IRoot - always at feature index 0
FEATURE_FEATURE_SET = 0x0001    # IFeatureSet
FEATURE_DEVICE_NAME = 0x0005    # DeviceName
FEATURE_CHANGE_HOST = 0x1814    # Change Host
FEATURE_HOSTS_INFO = 0x1815     # Hosts Info

# --- HID++ Function IDs (upper nibble of byte 3) ---
# IRoot functions
IROOT_GET_FEATURE = 0x00        # getFeature(featureID) -> featureIndex

# CHANGE_HOST functions
CHANGE_HOST_GET_HOST_INFO = 0x00   # getHostInfo() -> numHosts, currentHost
CHANGE_HOST_SET_CURRENT_HOST = 0x01  # setCurrentHost(hostIndex) -> no reply

# --- Software ID (lower nibble of byte 3, used to match request/response) ---
SW_ID = 0x0E

# --- HID++ Error ---
HIDPP_ERROR_BYTE = 0x8F  # Byte 2 in error response

# --- Channel mapping (user-facing 1-based to protocol 0-based) ---
CHANNEL_TO_HOST_INDEX = {1: 0x00, 2: 0x01, 3: 0x02}
