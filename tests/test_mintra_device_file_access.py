"""Tests for permission-scoped mobile file access."""
import unittest

from src.mintra_agent import MINTRAAgent
from src.mintra_background_work import MintraBackgroundWorkCircuit
from src.mintra_device_file_access import (
    MAX_FILES_PER_LIST,
    MintraDeviceFileAccessCircuit,
)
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

    def test_listing_exposes_only_allowlisted_metadata(self):
        class NoisyProvider(FakeFiles):
            def list_files(self, *, scope_id):
                return [{
                    "file_id": "private-provider-id",
                    "name": "report.pdf",
                    "size": 12,
                    "mime_type": "application/pdf",
                    "modified_at": 123,
                    "is_directory": False,
                    "content": b"secret",
                    "raw_uri": "content://private/provider/document/1",
                    "account_email": "private@example.invalid",
                    "absolute_path": "/private/storage/report.pdf",
                    "arbitrary_extra": "must-not-cross-boundary",
                }]

        circuit = MintraDeviceFileAccessCircuit([("safe-provider", NoisyProvider())])
        row = circuit.list_files(
            provider_id="safe-provider", scope_id="picked-folder",
            user_authorized=True,
        )["files"][0]
        self.assertEqual(row["name"], "report.pdf")
        self.assertEqual(row["size"], 12)
        self.assertEqual(row["mime_type"], "application/pdf")
        self.assertNotIn("raw_uri", row)
        self.assertNotIn("account_email", row)
        self.assertNotIn("absolute_path", row)
        self.assertNotIn("arbitrary_extra", row)
        self.assertNotIn("file_id", row)
        self.assertNotIn("content", row)

    def test_listing_limit_is_enforced_before_handles_are_created(self):
        class OversizedProvider(FakeFiles):
            def list_files(self, *, scope_id):
                return [
                    {"file_id": f"doc-{index}", "name": f"{index}.txt"}
                    for index in range(MAX_FILES_PER_LIST + 1)
                ]

        circuit = MintraDeviceFileAccessCircuit([("oversized", OversizedProvider())])
        with self.assertRaises(ValueError):
            circuit.list_files(
                provider_id="oversized", scope_id="picked-folder",
                user_authorized=True,
            )
        self.assertEqual(circuit.inspect()["active_file_handle_count"], 0)

    def test_invalid_metadata_is_rejected_without_creating_handles(self):
        class InvalidProvider(FakeFiles):
            def list_files(self, *, scope_id):
                return [{"file_id": "doc-1", "name": "notes.txt", "size": -1}]

        circuit = MintraDeviceFileAccessCircuit([("invalid", InvalidProvider())])
        with self.assertRaises(ValueError):
            circuit.list_files(
                provider_id="invalid", scope_id="picked-folder",
                user_authorized=True,
            )
        self.assertEqual(circuit.inspect()["active_file_handle_count"], 0)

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
        self.assertTrue(result["provider_resources_released"])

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

    def test_permission_check_error_fails_closed_and_revokes_scope(self):
        class FailingPermissionProvider(FakeFiles):
            def is_scope_granted(self, *, scope_id):
                raise OSError("permission service unavailable")

        provider = FailingPermissionProvider()
        circuit = MintraDeviceFileAccessCircuit([("unstable", provider)])
        with self.assertRaises(PermissionError):
            circuit.list_files(
                provider_id="unstable", scope_id="picked-folder",
                user_authorized=True,
            )
        self.assertEqual(circuit.inspect()["active_file_handle_count"], 0)

    def test_permission_check_error_revokes_existing_handles(self):
        class SwitchablePermissionProvider(FakeFiles):
            fail_check = False
            def is_scope_granted(self, *, scope_id):
                if self.fail_check:
                    raise OSError("permission service unavailable")
                return super().is_scope_granted(scope_id=scope_id)

        provider = SwitchablePermissionProvider()
        circuit = MintraDeviceFileAccessCircuit([("switchable", provider)])
        token = circuit.list_files(
            provider_id="switchable", scope_id="picked-folder",
            user_authorized=True,
        )["files"][0]["access_token"]
        provider.fail_check = True
        with self.assertRaises(PermissionError):
            circuit.read_file(access_token=token, user_authorized=True)
        with self.assertRaises(LookupError):
            circuit.read_file(access_token=token, user_authorized=True)

    def test_provider_read_error_invalidates_only_failed_handle(self):
        class FailingReadProvider(FakeFiles):
            def read_file(self, *, file_id):
                raise OSError("provider stream failed")

        provider = FailingReadProvider()
        circuit = MintraDeviceFileAccessCircuit([("failing-read", provider)])
        token = circuit.list_files(
            provider_id="failing-read", scope_id="picked-folder",
            user_authorized=True,
        )["files"][0]["access_token"]
        with self.assertRaises(OSError):
            circuit.read_file(access_token=token, user_authorized=True)
        with self.assertRaises(LookupError):
            circuit.read_file(access_token=token, user_authorized=True)

    def test_non_bytes_provider_result_invalidates_handle(self):
        class InvalidReadProvider(FakeFiles):
            def read_file(self, *, file_id):
                return "not-bytes"

        provider = InvalidReadProvider()
        circuit = MintraDeviceFileAccessCircuit([("invalid-read", provider)])
        token = circuit.list_files(
            provider_id="invalid-read", scope_id="picked-folder",
            user_authorized=True,
        )["files"][0]["access_token"]
        with self.assertRaises(TypeError):
            circuit.read_file(access_token=token, user_authorized=True)
        with self.assertRaises(LookupError):
            circuit.read_file(access_token=token, user_authorized=True)

    def test_inspection_discloses_platform_and_permission_boundaries(self):
        report = self.circuit.inspect()
        self.assertTrue(report["read_only"])
        self.assertTrue(report["os_permission_required"])
        self.assertFalse(report["arbitrary_filesystem_scan"])
        self.assertFalse(report["live_device_adapters_connected"])
        self.assertTrue(report["metadata_allowlist_enforced"])
        self.assertEqual(report["max_files_per_list"], MAX_FILES_PER_LIST)
        self.assertTrue(report["permission_check_failure_fails_closed"])
        self.assertTrue(report["failed_read_invalidates_handle"])
        self.assertTrue(report["native_resource_release_required"])


if __name__ == "__main__":
    unittest.main()
