"""Tests for permission-scoped mobile file access."""
import unittest

from src.mintra_agent import MINTRAAgent
from src.mintra_background_work import MintraBackgroundWorkCircuit
from src.mintra_device_file_access import MintraDeviceFileAccessCircuit
from src.mintra_circuit_hub import MintraCircuitHub


class FakeAgentProvider:
    def generate(self, *, system_prompt, user_message, evidence):
        return "ok"


class FakeFiles:
    def __init__(self):
        self.reads = []
        self.granted_scopes = {"picked-folder", "another-folder"}
    def is_scope_granted(self, *, scope_id):
        return scope_id in self.granted_scopes
    def list_files(self, *, scope_id):
        return [{"file_id": "doc-1", "name": "notes.txt", "size": 4,
                 "content": b"must-not-leak"}]
    def read_file(self, *, file_id):
        self.reads.append(file_id)
        return b"data"


class DeviceFileAccessTests(unittest.TestCase):
    def setUp(self):
        self.provider = FakeFiles()
        self.circuit = MintraDeviceFileAccessCircuit(
            [("android-saf", self.provider), ("ios-files", FakeFiles())]
        )

    def test_listing_requires_explicit_user_authorization(self):
        with self.assertRaises(PermissionError):
            self.circuit.list_files(
                provider_id="android-saf", scope_id="picked-folder"
            )

    def test_listing_is_metadata_only_and_hides_content(self):
        result = self.circuit.list_files(
            provider_id="android-saf", scope_id="picked-folder",
            user_authorized=True,
        )
        self.assertEqual(result["status"], "METADATA_LISTED")
        self.assertNotIn("content", result["files"][0])
        self.assertNotIn("bytes", result["files"][0])
        self.assertFalse(result["content_read"])

    def test_read_requires_authorization_and_uses_listed_handle(self):
        listing = self.circuit.list_files(
            provider_id="android-saf", scope_id="picked-folder",
            user_authorized=True,
        )
        token = listing["files"][0]["access_token"]
        with self.assertRaises(PermissionError):
            self.circuit.read_file(access_token=token)
        result = self.circuit.read_file(
            access_token=token, user_authorized=True
        )
        self.assertEqual(result["content"], b"data")
        self.assertEqual(result["size_bytes"], 4)
        self.assertEqual(len(result["sha256"]), 64)
        self.assertFalse(result["content_retained_by_circuit"])

    def test_unknown_provider_and_handle_are_rejected(self):
        with self.assertRaises(LookupError):
            self.circuit.list_files(
                provider_id="unknown", scope_id="scope", user_authorized=True
            )
        with self.assertRaises(LookupError):
            self.circuit.read_file(
                access_token="forged", user_authorized=True
            )

    def test_background_handler_requires_authorization_and_lists_metadata_only(self):
        handler = self.circuit.background_scan_handler()
        with self.assertRaises(PermissionError):
            handler({"provider_id": "android-saf", "scope_id": "picked-folder"})
        result = handler({
            "provider_id": "android-saf", "scope_id": "picked-folder",
            "user_authorized": True,
        })
        self.assertEqual(result["status"], "METADATA_LISTED")
        self.assertFalse(result["content_read"])

    def test_connects_to_existing_hub_and_background_worker(self):
        agent = MINTRAAgent(FakeAgentProvider())
        background = MintraBackgroundWorkCircuit(
            agent, handlers={"device-file-scan": self.circuit.background_scan_handler()},
            enabled=True,
        )
        hub = MintraCircuitHub(agent, background_work=background, device_files=self.circuit)
        self.assertTrue(hub.inspect().device_file_access_circuit_connected)
        self.assertEqual(hub.inspect_device_file_access()["provider_count"], 2)


    def test_file_handles_are_opaque_and_not_provider_file_ids(self):
        result = self.circuit.list_files(
            provider_id="android-saf", scope_id="picked-folder",
            user_authorized=True,
        )
        token = result["files"][0]["access_token"]
        self.assertNotEqual(token, "android-saf::doc-1")
        self.assertNotIn("doc-1", token)

    def test_scope_revocation_invalidates_only_matching_handles(self):
        first = self.circuit.list_files(
            provider_id="android-saf", scope_id="picked-folder",
            user_authorized=True,
        )["files"][0]["access_token"]
        other = self.circuit.list_files(
            provider_id="android-saf", scope_id="another-folder",
            user_authorized=True,
        )["files"][0]["access_token"]
        revoked = self.circuit.revoke_scope(
            provider_id="android-saf", scope_id="picked-folder",
            user_authorized=True,
        )
        self.assertEqual(revoked["revoked_handle_count"], 1)
        with self.assertRaises(LookupError):
            self.circuit.read_file(access_token=first, user_authorized=True)
        self.assertEqual(
            self.circuit.read_file(access_token=other, user_authorized=True)["content"],
            b"data",
        )

    def test_scope_revocation_requires_authorization(self):
        with self.assertRaises(PermissionError):
            self.circuit.revoke_scope(
                provider_id="android-saf", scope_id="picked-folder"
            )


    def test_revoked_os_permission_blocks_read_and_invalidates_handle(self):
        listing = self.circuit.list_files(
            provider_id="android-saf", scope_id="picked-folder",
            user_authorized=True,
        )
        token = listing["files"][0]["access_token"]
        self.provider.granted_scopes.remove("picked-folder")
        with self.assertRaises(PermissionError):
            self.circuit.read_file(access_token=token, user_authorized=True)
        with self.assertRaises(LookupError):
            self.circuit.read_file(access_token=token, user_authorized=True)
        self.assertEqual(self.provider.reads, [])

    def test_revoked_os_permission_blocks_new_listing(self):
        self.provider.granted_scopes.remove("picked-folder")
        with self.assertRaises(PermissionError):
            self.circuit.list_files(
                provider_id="android-saf", scope_id="picked-folder",
                user_authorized=True,
            )

    def test_provider_must_supply_permission_revalidation(self):
        class IncompleteProvider:
            def list_files(self, *, scope_id):
                return []
            def read_file(self, *, file_id):
                return b""
        with self.assertRaises(TypeError):
            MintraDeviceFileAccessCircuit([("incomplete", IncompleteProvider())])

    def test_inspection_discloses_platform_and_permission_boundaries(self):
        report = self.circuit.inspect()
        self.assertTrue(report["read_only"])
        self.assertTrue(report["os_permission_required"])
        self.assertFalse(report["arbitrary_filesystem_scan"])
        self.assertFalse(report["live_device_adapters_connected"])


if __name__ == "__main__":
    unittest.main()
