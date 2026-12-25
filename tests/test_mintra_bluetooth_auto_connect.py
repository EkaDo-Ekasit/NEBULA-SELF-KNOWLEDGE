import unittest

from src.mintra_bluetooth_auto_connect import MintraBluetoothAutoConnectCircuit


class FakeBluetooth:
    def __init__(self):
        self.devices = [
            {"device_id": "bonded-1", "name": "Headphones", "device_type": "audio"},
            {"device_id": "unknown-2", "name": "Unknown", "device_type": "audio"},
            {"device_id": "not-bonded-3", "name": "Not paired", "device_type": "audio"},
        ]
        self.bonded = {"bonded-1"}
        self.connected = []
        self.scans = 0
        self.pairings = 0

    def bluetooth_enabled(self):
        return True

    def has_scan_permission(self):
        return True

    def has_connect_permission(self):
        return True

    def discover(self, *, timeout_seconds):
        self.scans += 1
        return self.devices

    def is_bonded(self, *, device_id):
        return device_id in self.bonded

    def connect(self, *, device_id):
        self.connected.append(device_id)
        return True

    def disconnect(self, *, device_id):
        if device_id in self.connected:
            self.connected.remove(device_id)
        return True


class MintraBluetoothAutoConnectTests(unittest.TestCase):
    def setUp(self):
        self.adapter = FakeBluetooth()
        self.circuit = MintraBluetoothAutoConnectCircuit(
            self.adapter, approved_device_ids=("bonded-1",)
        )

    def scan(self, **overrides):
        options = {
            "physical_user_gesture": True,
            "user_authorized": True,
            "auto_connect_enabled": True,
        }
        options.update(overrides)
        return self.circuit.discover_and_connect(**options)

    def test_connects_only_owner_allowlisted_and_os_bonded_device(self):
        result = self.scan()
        self.assertEqual(result.status, "CONNECTED")
        self.assertEqual([x["device_id"] for x in result.connected_devices], ["bonded-1"])
        self.assertEqual(self.adapter.connected, ["bonded-1"])
        self.assertFalse(result.pairing_initiated)
        self.assertFalse(result.data_transmitted)
        self.assertFalse(result.background_scan_started)
        reasons = {x["device_id"]: x["reason"] for x in result.skipped_devices}
        self.assertEqual(reasons["unknown-2"], "NOT_OWNER_ALLOWLISTED")
        self.assertEqual(reasons["not-bonded-3"], "NOT_OWNER_ALLOWLISTED")

    def test_requires_gesture_consent_and_explicit_auto_connect(self):
        for key in ("physical_user_gesture", "user_authorized", "auto_connect_enabled"):
            with self.subTest(key=key), self.assertRaises(PermissionError):
                self.scan(**{key: False})
        self.assertEqual(self.adapter.scans, 0)
        self.assertEqual(self.adapter.connected, [])

    def test_approval_requires_existing_os_bond(self):
        with self.assertRaises(PermissionError):
            self.circuit.approve_device(
                "not-bonded-3", physical_user_gesture=True, user_authorized=True
            )
        self.circuit.approve_device(
            "bonded-1", physical_user_gesture=True, user_authorized=True
        )

    def test_rechecks_os_permissions_and_radio(self):
        self.adapter.has_scan_permission = lambda: False
        with self.assertRaises(PermissionError):
            self.scan()
        self.adapter.has_scan_permission = lambda: True
        self.adapter.bluetooth_enabled = lambda: False
        with self.assertRaises(RuntimeError):
            self.scan()
        self.assertEqual(self.adapter.connected, [])

    def test_rejects_bad_scan_limits_and_device_metadata(self):
        with self.assertRaises(ValueError):
            self.scan(timeout_seconds=31)
        self.adapter.devices = [{"device_id": "x" * 600}]
        with self.assertRaises(ValueError):
            self.scan()
        self.assertEqual(self.adapter.connected, [])

    def test_disconnect_requires_explicit_action(self):
        with self.assertRaises(PermissionError):
            self.circuit.disconnect("bonded-1")
        result = self.circuit.disconnect(
            "bonded-1", physical_user_gesture=True, user_authorized=True
        )
        self.assertEqual(result["status"], "DISCONNECTED")

    def test_inspect_does_not_scan_or_probe_radio(self):
        report = self.circuit.inspect()
        self.assertTrue(report["requires_existing_os_bond"])
        self.assertFalse(report["initiates_pairing"])
        self.assertEqual(self.adapter.scans, [] if False else 0)


if __name__ == "__main__":
    unittest.main()
