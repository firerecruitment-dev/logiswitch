"""Device discovery, enumeration, and lifecycle management."""

import logging
import time
from typing import Dict, List, Optional, Tuple

import hid

from .constants import (
    HIDPP_USAGE_LONG,
    HIDPP_USAGE_PAGE,
    HIDPP_USAGE_SHORT,
    KNOWN_BT_PIDS,
    LOGITECH_VID,
    RECEIVER_PIDS,
)
from .hidpp import HidppDevice

logger = logging.getLogger(__name__)


class DeviceManager:
    """Discovers and manages Logitech HID++ devices."""

    def __init__(self):
        self.devices: List[HidppDevice] = []

    def discover_devices(self) -> List[HidppDevice]:
        """Enumerate all Logitech HID devices and find those supporting CHANGE_HOST.

        Returns:
            List of HidppDevice objects that support CHANGE_HOST.
        """
        self.close_all()
        self.devices = []

        all_hid = hid.enumerate(LOGITECH_VID, 0)
        logger.info("Found %d Logitech HID interfaces", len(all_hid))

        # Collect receiver and BT device candidates
        # For receivers: group by PID, pick the best FF00 interface
        receiver_candidates: Dict[int, list] = {}  # pid -> [info_dicts]
        bt_candidates: Dict[int, list] = {}         # pid -> [info_dicts]

        for info in all_hid:
            pid = info["product_id"]
            usage_page = info.get("usage_page", 0)

            if pid in RECEIVER_PIDS and usage_page == HIDPP_USAGE_PAGE:
                receiver_candidates.setdefault(pid, []).append(info)

            elif pid in KNOWN_BT_PIDS and (usage_page == HIDPP_USAGE_PAGE or (usage_page & 0xFF00) == 0xFF00):
                bt_candidates.setdefault(pid, []).append(info)

        # Process receivers
        for pid, interfaces in receiver_candidates.items():
            path = self._pick_best_receiver_path(interfaces)
            if path:
                logger.info("Probing receiver PID=0x%04X", pid)
                self._probe_receiver(path, pid)

        # Process BT devices
        for pid, interfaces in bt_candidates.items():
            name = KNOWN_BT_PIDS.get(pid, f"BT 0x{pid:04X}")
            path = self._pick_best_bt_path(interfaces)
            if path:
                logger.info("Probing BT device %s (PID=0x%04X)", name, pid)
                self._probe_bluetooth(path, pid)

        # macOS fallback: try all interfaces for known BT PIDs
        if not bt_candidates:
            self._try_bt_fallback(all_hid)

        logger.info(
            "Discovery complete: %d device(s) with CHANGE_HOST support",
            len(self.devices),
        )
        for dev in self.devices:
            logger.info(
                "  - %s [%s] feature_idx=0x%02X",
                dev.name, dev.transport,
                dev.change_host_index or 0,
            )

        return self.devices

    def _pick_best_receiver_path(self, interfaces: list) -> Optional[bytes]:
        """Pick the best HID++ interface for a receiver.

        Prefers usage=0x0002 (long HID++ messages) since HID++ 2.0 devices
        paired via Unifying receivers respond reliably on the long interface.
        Falls back to usage=0x0001 (short) if long is unavailable.
        """
        # Prefer usage 0x0002 for long messages (HID++ 2.0 devices need this)
        for info in interfaces:
            if info.get("usage", 0) == HIDPP_USAGE_LONG:
                return info["path"]
        # Fall back to usage 0x0001 (short messages)
        for info in interfaces:
            if info.get("usage", 0) == HIDPP_USAGE_SHORT:
                return info["path"]
        # Any FF00 interface
        if interfaces:
            return interfaces[0]["path"]
        return None

    def _pick_best_bt_path(self, interfaces: list) -> Optional[bytes]:
        """Pick the best HID++ interface for a Bluetooth device."""
        for info in interfaces:
            if info.get("usage", 0) == HIDPP_USAGE_SHORT:
                return info["path"]
        if interfaces:
            return interfaces[0]["path"]
        return None

    def _probe_receiver(self, receiver_path: bytes, receiver_pid: int):
        """Probe a Unifying/Bolt/Nano receiver for connected devices."""
        try:
            handle = hid.device()
            handle.open_path(receiver_path)
            handle.set_nonblocking(1)
        except Exception as e:
            logger.error("Cannot open receiver 0x%04X: %s", receiver_pid, e)
            return

        # Probe device indices 1-6
        for dev_idx in range(1, 7):
            dev = HidppDevice(
                hid_path=receiver_path,
                device_index=dev_idx,
                name=f"Receiver:0x{receiver_pid:04X}/slot{dev_idx}",
                transport="receiver",
                vid=LOGITECH_VID,
                pid=receiver_pid,
            )
            dev._handle = handle

            if dev.ping():
                logger.info("Device responds at receiver slot %d", dev_idx)
                try:
                    dev.discover_change_host_index()
                    # Create a device entry for long-term use
                    final_dev = HidppDevice(
                        hid_path=receiver_path,
                        device_index=dev_idx,
                        name=f"Logitech device (slot {dev_idx})",
                        transport="receiver",
                        vid=LOGITECH_VID,
                        pid=receiver_pid,
                    )
                    final_dev.change_host_index = dev.change_host_index
                    self.devices.append(final_dev)
                except RuntimeError as e:
                    logger.debug("Slot %d: %s", dev_idx, e)
            else:
                logger.debug("No device at receiver slot %d", dev_idx)

            # Detach handle so it isn't closed by the temp device
            dev._handle = None

        handle.close()

    def _probe_bluetooth(self, path: bytes, pid: int):
        """Probe a direct Bluetooth Logitech device."""
        name = KNOWN_BT_PIDS.get(pid, f"Logitech BT 0x{pid:04X}")

        # Try device_index values common for BT: 0xFF and 0x01
        for dev_idx in (0xFF, 0x01):
            dev = HidppDevice(
                hid_path=path,
                device_index=dev_idx,
                name=name,
                transport="bluetooth",
                vid=LOGITECH_VID,
                pid=pid,
            )
            try:
                dev.open()
                if dev.ping():
                    dev.discover_change_host_index()
                    self.devices.append(dev)
                    logger.info(
                        "BT device %s responds at dev_idx=0x%02X", name, dev_idx
                    )
                    return
                dev.close()
            except Exception as e:
                logger.debug(
                    "BT probe %s dev_idx=0x%02X failed: %s", name, dev_idx, e
                )
                dev.close()

    def _try_bt_fallback(self, all_hid: list):
        """macOS fallback: try all interfaces for known BT PIDs.
        Prefers vendor-specific HID++ interfaces (0xFF00, 0xFF43) over standard HID."""
        seen = set()
        # Group interfaces by PID
        pid_interfaces = {}
        for info in all_hid:
            pid = info["product_id"]
            if pid not in KNOWN_BT_PIDS:
                continue
            pid_interfaces.setdefault(pid, []).append(info)

        for pid, interfaces in pid_interfaces.items():
            if pid in seen:
                continue
            name = KNOWN_BT_PIDS[pid]
            # Sort: prefer vendor-specific usage pages for HID++ commands
            def sort_key(info):
                up = info.get("usage_page", 0)
                if up == 0xFF00:
                    return 0  # Standard HID++ usage page
                elif (up & 0xFF00) == 0xFF00:
                    return 1  # Vendor-specific (e.g. 0xFF43 on macOS BT)
                else:
                    return 2  # Standard HID (keyboard/mouse)
            interfaces.sort(key=sort_key)
            path = interfaces[0]["path"]
            up = interfaces[0].get("usage_page", 0)
            logger.info(
                "BT fallback: trying %s (PID=0x%04X) usage_page=0x%04X path=%s",
                name, pid, up, path
            )
            for dev_idx in (0xFF, 0x01):
                dev = HidppDevice(
                    hid_path=path,
                    device_index=dev_idx,
                    name=name,
                    transport="bluetooth",
                    vid=LOGITECH_VID,
                    pid=pid,
                )
                try:
                    dev.open()
                    if dev.ping():
                        dev.discover_change_host_index()
                        self.devices.append(dev)
                        seen.add(pid)
                        logger.info(
                            "BT fallback found %s at dev_idx=0x%02X", name, dev_idx
                        )
                        break
                    dev.close()
                except Exception:
                    dev.close()

    def open_all(self):
        """Open HID handles for all discovered devices."""
        for dev in self.devices:
            if not dev.is_open:
                try:
                    dev.open()
                except Exception as e:
                    logger.error("Failed to open %s: %s", dev.name, e)

    def close_all(self):
        """Close all HID device handles."""
        for dev in self.devices:
            dev.close()

    def switch_all_devices(self, host_index: int):
        """Switch all managed devices to the specified host channel.

        Args:
            host_index: 0-based host index (0=Ch1, 1=Ch2, 2=Ch3).
        """
        if not self.devices:
            logger.warning("No devices to switch")
            return

        for dev in self.devices:
            if not dev.is_open:
                try:
                    dev.open()
                except Exception as e:
                    logger.error("Cannot open %s for switching: %s", dev.name, e)
                    continue

            try:
                dev.switch_host(host_index)
            except Exception as e:
                # Expected: device disconnects immediately, write may fail
                logger.debug("Switch error for %s (expected): %s", dev.name, e)

            # Small delay between switching multiple devices
            time.sleep(0.05)

        logger.info("Switch command sent to all devices for host %d", host_index)
