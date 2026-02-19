"""HID++ 2.0 protocol implementation for Logitech device communication.

Uses the 'hidapi' cython bindings (imported as 'hid') which provide:
  hid.enumerate(vid, pid) -> list of dicts
  hid.device() -> device object with open_path(), write(), read(), close()
"""

import logging
import struct
import time
from typing import Optional

import hid

from .constants import (
    CHANGE_HOST_SET_CURRENT_HOST,
    FEATURE_CHANGE_HOST,
    HIDPP_ERROR_BYTE,
    HIDPP_LONG,
    HIDPP_LONG_LEN,
    HIDPP_SHORT,
    HIDPP_SHORT_LEN,
    IROOT_GET_FEATURE,
    SW_ID,
)

logger = logging.getLogger(__name__)


def build_function_byte(function_id: int, sw_id: int = SW_ID) -> int:
    """Build byte 3 of HID++ message: (function_id << 4) | sw_id."""
    return ((function_id & 0x0F) << 4) | (sw_id & 0x0F)


class HidppDevice:
    """Represents a Logitech HID++ 2.0 device (mouse or keyboard).

    Wraps a HID handle and provides methods for feature discovery
    and host switching via the CHANGE_HOST feature (0x1814).
    """

    def __init__(
        self,
        hid_path: bytes,
        device_index: int,
        name: str,
        transport: str,
        vid: int = 0,
        pid: int = 0,
    ):
        """
        Args:
            hid_path: HID device path from hid.enumerate().
            device_index: Device index for addressing.
                For Unifying receiver: 1-6 (slot on receiver).
                For direct Bluetooth: 0xFF or 0x01.
            name: Human-readable device name.
            transport: "receiver" or "bluetooth".
            vid: Vendor ID.
            pid: Product ID.
        """
        self.hid_path = hid_path
        self.device_index = device_index
        self.name = name
        self.transport = transport
        self.vid = vid
        self.pid = pid
        self.change_host_index: Optional[int] = None
        self._handle = None  # hid.device instance

    def open(self):
        """Open the HID device for read/write communication."""
        if self._handle is not None:
            return
        try:
            self._handle = hid.device()
            self._handle.open_path(self.hid_path)
            self._handle.set_nonblocking(1)
            logger.info("Opened HID device: %s", self.name)
        except Exception as e:
            self._handle = None
            logger.error("Failed to open %s: %s", self.name, e)
            raise

    def close(self):
        """Close the HID device handle."""
        if self._handle is not None:
            try:
                self._handle.close()
            except Exception:
                pass
            self._handle = None

    @property
    def is_open(self) -> bool:
        return self._handle is not None

    def _write(self, data: bytes):
        """Write raw bytes to the HID device.

        On Windows, hidapi requires the first byte to be the report ID.
        The HID++ messages already include the report ID as byte 0.
        """
        if self._handle is None:
            raise RuntimeError(f"Device {self.name} is not open")
        logger.debug("HID write [%s]: %s", self.name, data.hex())
        self._handle.write(list(data))

    def _read(self, timeout_ms: int = 2000) -> Optional[bytes]:
        """Read a response from the HID device, filtering by SW_ID.

        Retries until a matching response is found or timeout expires.
        """
        if self._handle is None:
            raise RuntimeError(f"Device {self.name} is not open")

        deadline = time.monotonic() + (timeout_ms / 1000.0)

        while time.monotonic() < deadline:
            # hidapi read() with nonblocking returns [] if no data
            data = self._handle.read(64)
            if not data:
                time.sleep(0.01)  # Small sleep to avoid busy-waiting
                continue

            logger.debug("HID read  [%s]: %s", self.name, bytes(data).hex())

            if len(data) >= 4 and self._matches_response(data):
                return bytes(data)

        return None

    def _matches_response(self, data) -> bool:
        """Check if a HID++ response is from our device.

        hidapi on Windows may or may not strip the report ID from read().
        We detect which layout we have and match by device_index.

        HID++ response layouts:
          Normal:  [report_id?, device_index, feature_index, func|swid, params...]
          Error:   [report_id?, device_index, 0x8F, orig_feature, func|swid, error_code]

        For SW_ID matching, we check both normal and error positions.
        """
        if len(data) < 4:
            return False

        report_id_present = data[0] in (HIDPP_SHORT, HIDPP_LONG)

        if report_id_present and len(data) >= 5:
            # Report ID is included: data[1]=device_index
            if data[1] != self.device_index:
                return False
            # Check SW_ID in func|swid field
            # Normal response: data[3] has func|swid
            # Error response: data[2]=0x8F, data[4] has func|swid
            if data[2] == HIDPP_ERROR_BYTE:
                return len(data) >= 6 and (data[4] & 0x0F) == SW_ID
            return (data[3] & 0x0F) == SW_ID
        else:
            # Report ID stripped: data[0]=device_index
            if data[0] != self.device_index:
                return False
            # Normal response: data[2] has func|swid
            # Error response: data[1]=0x8F, data[3] has func|swid
            if data[1] == HIDPP_ERROR_BYTE:
                return len(data) >= 5 and (data[3] & 0x0F) == SW_ID
            return (data[2] & 0x0F) == SW_ID

    def _parse_response(self, data) -> tuple:
        """Parse response, normalizing for report ID presence.

        Returns (device_index, feature_index, func_swid, params).
        """
        if data[0] in (HIDPP_SHORT, HIDPP_LONG):
            # Report ID is included
            return data[1], data[2], data[3], data[4:]
        else:
            # Report ID was stripped
            return data[0], data[1], data[2], data[3:]

    def _build_long_msg(self, feature_index: int, func_byte: int,
                        *params: int) -> bytes:
        """Build a 20-byte HID++ long report message.

        Always uses long format (0x11) for maximum compatibility.
        HID++ 2.0 devices on Unifying receivers respond reliably
        to long reports via the usage=0x0002 interface.
        """
        msg = bytearray(HIDPP_LONG_LEN)
        msg[0] = HIDPP_LONG
        msg[1] = self.device_index
        msg[2] = feature_index
        msg[3] = func_byte
        for i, p in enumerate(params):
            if 4 + i < HIDPP_LONG_LEN:
                msg[4 + i] = p
        return bytes(msg)

    def discover_change_host_index(self) -> int:
        """Discover the feature table index for CHANGE_HOST (0x1814).

        Queries IRoot (feature index 0, function 0 = getFeature) with the
        CHANGE_HOST feature ID. The response contains the feature index.

        Returns:
            The feature index for CHANGE_HOST on this device.

        Raises:
            RuntimeError: If the device doesn't support CHANGE_HOST.
        """
        feature_id_msb = (FEATURE_CHANGE_HOST >> 8) & 0xFF  # 0x18
        feature_id_lsb = FEATURE_CHANGE_HOST & 0xFF          # 0x14
        func_byte = build_function_byte(IROOT_GET_FEATURE, SW_ID)

        msg = self._build_long_msg(0x00, func_byte,
                                   feature_id_msb, feature_id_lsb)
        self._write(msg)
        response = self._read(timeout_ms=3000)

        if response is None:
            raise RuntimeError(
                f"No response from {self.name} when querying CHANGE_HOST feature"
            )

        dev_idx, feat_idx, func_sw, params = self._parse_response(response)

        # Check for error response
        if feat_idx == HIDPP_ERROR_BYTE:
            raise RuntimeError(
                f"{self.name} returned error for CHANGE_HOST query: "
                f"{bytes(response).hex()}"
            )

        # The feature index is in the first param byte
        change_host_idx = params[0]
        if change_host_idx == 0:
            raise RuntimeError(
                f"{self.name} does not support CHANGE_HOST (feature index = 0)"
            )

        self.change_host_index = change_host_idx
        logger.info(
            "%s: CHANGE_HOST feature at index 0x%02X", self.name, change_host_idx
        )
        return change_host_idx

    def switch_host(self, host_index: int):
        """Switch this device to the specified host channel.

        Args:
            host_index: 0-based host index (0=Ch1, 1=Ch2, 2=Ch3).

        The device disconnects immediately after receiving this command,
        so no response is expected. Write errors are normal here.
        """
        if self.change_host_index is None:
            raise RuntimeError(
                f"CHANGE_HOST feature index not discovered for {self.name}. "
                f"Call discover_change_host_index() first."
            )

        func_byte = build_function_byte(CHANGE_HOST_SET_CURRENT_HOST, SW_ID)
        msg = self._build_long_msg(self.change_host_index, func_byte, host_index)

        logger.info(
            "Switching %s to host %d (msg: %s)", self.name, host_index, msg.hex()
        )

        try:
            self._write(msg)
        except Exception as e:
            # Device may disconnect before write completes - this is expected
            logger.debug(
                "Write to %s raised (expected during switch): %s", self.name, e
            )

    def ping(self) -> bool:
        """Send a HID++ ping to check if the device is responsive.

        Uses IRoot.getFeature(0x0000) as a simple ping.
        Returns True if any response (including error) is received.
        """
        func_byte = build_function_byte(IROOT_GET_FEATURE, SW_ID)
        msg = self._build_long_msg(0x00, func_byte, 0x00, 0x00)

        try:
            self._write(msg)
            response = self._read(timeout_ms=1000)
            return response is not None
        except Exception:
            return False
