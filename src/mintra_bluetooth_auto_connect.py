"""Permission-gated Bluetooth discovery and safe auto-connect for MINTRA.

Only devices already bonded by the operating system and explicitly allowlisted
by the owner may be auto-connected. This circuit never initiates pairing,
bypasses OS permissions, sends user data, or runs a background scan itself.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

SCHEMA = "nebula.mintra_bluetooth_auto_connect/1"
MAX_SCAN_SECONDS = 30
MAX_DISCOVERED_DEVICES = 200
MAX_DEVICE_ID_LENGTH = 512
MAX_DEVICE_NAME_LENGTH = 256


class BluetoothAdapter(Protocol):
    """Host adapter backed by Android/iOS/desktop Bluetooth APIs."""

    def bluetooth_enabled(self) -> bool:
        """Return current Bluetooth radio state."""
        ...

    def has_scan_permission(self) -> bool:
        """Re-check current OS scan permission."""
        ...

    def has_connect_permission(self) -> bool:
        """Re-check current OS connect permission."""
        ...

    def discover(self, *, timeout_seconds: int) -> list[dict]:
        """Discover nearby devices; return bounded metadata and opaque device IDs."""
        ...

    def is_bonded(self, *, device_id: str) -> bool:
        """Return true only for an OS-paired/bonded device."""
        ...

    def connect(self, *, device_id: str) -> bool:
        """Connect to an already bonded device; must never initiate pairing."""
        ...

    def disconnect(self, *, device_id: str) -> bool:
        """Disconnect an existing connection."""
        ...


@dataclass(frozen=True)
class BluetoothConnectionResult:
    schema: str
    status: str
    discovered_devices: tuple[dict, ...]
    connected_devices: tuple[dict, ...]
    skipped_devices: tuple[dict, ...]
    scan_performed: bool
    pairing_initiated: bool
    data_transmitted: bool
    background_scan_started: bool


class MintraBluetoothAutoConnectCircuit:
    """Discover nearby Bluetooth devices and connect only owner-approved bonds."""

    def __init__(
        self,
        adapter: BluetoothAdapter,
        *,
        approved_device_ids: tuple[str, ...] = (),
        max_devices: int = MAX_DISCOVERED_DEVICES,
    ) -> None:
        required = (
            "bluetooth_enabled", "has_scan_permission",
            "has_connect_permission", "discover", "is_bonded",
            "connect", "disconnect",
        )
        if not all(callable(getattr(adapter, method, None)) for method in required):
            raise TypeError("adapter does not implement the Bluetooth host contract")
        if not isinstance(approved_device_ids, (tuple, list, set, frozenset)):
            raise TypeError("approved_device_ids must be a collection of opaque IDs")
        approved = set()
        for device_id in approved_device_ids:
            if (not isinstance(device_id, str) or not device_id.strip()
                    or len(device_id) > MAX_DEVICE_ID_LENGTH):
                raise ValueError("approved device IDs must be bounded non-empty strings")
            approved.add(device_id.strip())
        if not isinstance(max_devices, int) or isinstance(max_devices, bool) or not 1 <= max_devices <= MAX_DISCOVERED_DEVICES:
            raise ValueError("max_devices must be between 1 and MAX_DISCOVERED_DEVICES")
        self.adapter = adapter
        self._approved_device_ids = approved
        self.max_devices = max_devices

    @staticmethod
    def _require_user_action(*, physical_user_gesture: bool, user_authorized: bool) -> None:
        if physical_user_gesture is not True:
            raise PermissionError("a direct user gesture is required to start Bluetooth discovery")
        if user_authorized is not True:
            raise PermissionError("explicit user authorization is required")

    @staticmethod
    def _validate_device(row: dict) -> dict:
        if not isinstance(row, dict):
            raise TypeError("Bluetooth discovery entries must be dictionaries")
        device_id = row.get("device_id")
        if (not isinstance(device_id, str) or not device_id.strip()
                or len(device_id) > MAX_DEVICE_ID_LENGTH):
            raise ValueError("discovered device must have a bounded opaque device_id")
        name = row.get("name")
        if name is not None and (
            not isinstance(name, str) or len(name) > MAX_DEVICE_NAME_LENGTH
        ):
            raise ValueError("device name must be bounded text")
        device_type = row.get("device_type")
        if device_type is not None and (
            not isinstance(device_type, str) or len(device_type) > 64
        ):
            raise ValueError("device_type must be bounded text")
        return {
            "device_id": device_id.strip(),
            "name": name,
            "device_type": device_type,
        }

    def approve_device(
        self, device_id: str, *,
        physical_user_gesture: bool = False,
        user_authorized: bool = False,
    ) -> dict:
        """Add one exact opaque device ID to the local allowlist after user action."""
        self._require_user_action(
            physical_user_gesture=physical_user_gesture,
            user_authorized=user_authorized,
        )
        if (not isinstance(device_id, str) or not device_id.strip()
                or len(device_id) > MAX_DEVICE_ID_LENGTH):
            raise ValueError("device_id must be a bounded non-empty string")
        device_id = device_id.strip()
        if self.adapter.bluetooth_enabled() is not True:
            raise RuntimeError("Bluetooth radio is disabled")
        if self.adapter.has_connect_permission() is not True:
            raise PermissionError("OS Bluetooth connect permission is unavailable")
        if self.adapter.is_bonded(device_id=device_id) is not True:
            raise PermissionError("only an already OS-bonded device can be approved")
        self._approved_device_ids.add(device_id)
        return {"status": "DEVICE_APPROVED", "device_id": device_id}

    def discover_and_connect(
        self,
        *,
        timeout_seconds: int = 10,
        physical_user_gesture: bool = False,
        user_authorized: bool = False,
        auto_connect_enabled: bool = False,
    ) -> BluetoothConnectionResult:
        """Scan once, then connect only previously bonded and allowlisted devices."""
        self._require_user_action(
            physical_user_gesture=physical_user_gesture,
            user_authorized=user_authorized,
        )
        if auto_connect_enabled is not True:
            raise PermissionError("auto_connect_enabled must be explicitly enabled")
        if (not isinstance(timeout_seconds, int) or isinstance(timeout_seconds, bool)
                or not 1 <= timeout_seconds <= MAX_SCAN_SECONDS):
            raise ValueError("timeout_seconds must be between 1 and MAX_SCAN_SECONDS")
        if self.adapter.bluetooth_enabled() is not True:
            raise RuntimeError("Bluetooth radio is disabled")
        if self.adapter.has_scan_permission() is not True:
            raise PermissionError("OS Bluetooth scan permission is unavailable")
        if self.adapter.has_connect_permission() is not True:
            raise PermissionError("OS Bluetooth connect permission is unavailable")

        rows = self.adapter.discover(timeout_seconds=timeout_seconds)
        if not isinstance(rows, list) or len(rows) > self.max_devices:
            raise ValueError("Bluetooth adapter returned an invalid or oversized device list")

        discovered = []
        seen = set()
        for row in rows:
            device = self._validate_device(row)
            device_id = device["device_id"]
            if device_id in seen:
                continue
            seen.add(device_id)
            discovered.append(device)

        connected = []
        skipped = []
        for device in discovered:
            device_id = device["device_id"]
            if device_id not in self._approved_device_ids:
                skipped.append({"device_id": device_id, "reason": "NOT_OWNER_ALLOWLISTED"})
                continue
            try:
                bonded = self.adapter.is_bonded(device_id=device_id)
            except Exception:
                bonded = False
            if bonded is not True:
                skipped.append({"device_id": device_id, "reason": "NOT_OS_BONDED"})
                continue
            try:
                success = self.adapter.connect(device_id=device_id)
            except Exception:
                success = False
            if success is True:
                connected.append(device)
            else:
                skipped.append({"device_id": device_id, "reason": "CONNECTION_FAILED"})

        status = "CONNECTED" if connected else "NO_APPROVED_DEVICE_CONNECTED"
        return BluetoothConnectionResult(
            schema=SCHEMA,
            status=status,
            discovered_devices=tuple(discovered),
            connected_devices=tuple(connected),
            skipped_devices=tuple(skipped),
            scan_performed=True,
            pairing_initiated=False,
            data_transmitted=False,
            background_scan_started=False,
        )

    def disconnect(
        self, device_id: str, *,
        physical_user_gesture: bool = False,
        user_authorized: bool = False,
    ) -> dict:
        """Disconnect one owner-approved device after a direct user action."""
        self._require_user_action(
            physical_user_gesture=physical_user_gesture,
            user_authorized=user_authorized,
        )
        if not isinstance(device_id, str) or device_id not in self._approved_device_ids:
            raise PermissionError("device is not in MINTRA's owner-approved allowlist")
        if self.adapter.has_connect_permission() is not True:
            raise PermissionError("OS Bluetooth connect permission is unavailable")
        disconnected = self.adapter.disconnect(device_id=device_id)
        return {
            "status": "DISCONNECTED" if disconnected is True else "DISCONNECT_FAILED",
            "device_id": device_id,
        }

    def inspect(self) -> dict:
        """Inspect configured policy without scanning or probing the radio."""
        return {
            "schema": SCHEMA,
            "adapter_configured": True,
            "approved_device_count": len(self._approved_device_ids),
            "requires_direct_user_gesture": True,
            "requires_explicit_user_authorization": True,
            "requires_os_scan_and_connect_permissions": True,
            "connects_only_owner_allowlisted_devices": True,
            "requires_existing_os_bond": True,
            "initiates_pairing": False,
            "transmits_user_data": False,
            "starts_background_scans": False,
            "radio_probed_during_inspection": False,
        }
