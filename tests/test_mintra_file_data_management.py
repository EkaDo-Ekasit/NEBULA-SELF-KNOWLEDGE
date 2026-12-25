import hashlib
import unittest

from src.mintra_device_file_access import MintraDeviceFileAccessCircuit
from src.mintra_file_data_management import MintraFileDataManagementCircuit


class FakeProvider:
    def __init__(self, data=b"sample file"):
        self.data = data
        self.allowed = True
        self.reads = 0
    def is_scope_granted(self, *, scope_id):
        return self.allowed
    def list_files(self, *, scope_id):
        return [{
            "file_id": "provider-private-id", "name": "report.pdf",
            "size": len(self.data), "mime_type": "application/pdf",
            "modified_at": 123, "is_directory": False,
            "raw_uri": "private://must-not-leak",
        }]
    def read_file(self, *, file_id):
        self.reads += 1
        return self.data


class FileDataManagementTests(unittest.TestCase):
    def setUp(self):
        self.provider = FakeProvider()
        self.access = MintraDeviceFileAccessCircuit([("test-provider", self.provider)])
        self.manager = MintraFileDataManagementCircuit(self.access)

    def listing(self):
        return self.manager.list_files(
            provider_id="test-provider", scope_id="picked",
            user_authorized=True,
        )

    def test_listing_is_authorized_and_metadata_only(self):
        with self.assertRaises(PermissionError):
            self.manager.list_files(provider_id="test-provider", scope_id="picked")
        result = self.listing()
        self.assertEqual(result["status"], "FILES_LISTED")
        self.assertFalse(result["content_read"])
        self.assertFalse(result["catalog_written"])
        self.assertNotIn("raw_uri", result["files"][0])

    def test_index_stores_only_metadata_and_hash(self):
        row = self.listing()["files"][0]
        result = self.manager.index_file(
            file_metadata=row, access_token=row["access_token"],
            user_authorized=True,
        )
        self.assertEqual(result["status"], "INDEXED")
        self.assertEqual(result["sha256"], hashlib.sha256(self.provider.data).hexdigest())
        self.assertFalse(result["content_stored"])
        self.assertEqual(self.manager.inspect()["catalog_entry_count"], 1)
        self.assertNotIn("content", self.manager.search("report")["entries"][0])

    def test_reindex_is_idempotent_and_duplicate_detection_does_not_delete(self):
        row = self.listing()["files"][0]
        first = self.manager.index_file(
            file_metadata=row, access_token=row["access_token"], user_authorized=True
        )
        row2 = self.listing()["files"][0]
        second = self.manager.index_file(
            file_metadata=row2, access_token=row2["access_token"], user_authorized=True
        )
        self.assertEqual(first["entry_id"], second["entry_id"])
        self.assertEqual(second["status"], "ALREADY_INDEXED")
        self.assertEqual(self.manager.inspect()["catalog_entry_count"], 1)
        self.assertFalse(self.manager.find_duplicates()["automatic_deletion"])

    def test_search_is_metadata_only(self):
        row = self.listing()["files"][0]
        self.manager.index_file(
            file_metadata=row, access_token=row["access_token"], user_authorized=True
        )
        result = self.manager.search("document_or_data")
        self.assertEqual(result["match_count"], 1)
        self.assertFalse(result["file_content_searched"])

    def test_verify_checks_hash_with_fresh_file_read(self):
        row = self.listing()["files"][0]
        digest = hashlib.sha256(self.provider.data).hexdigest()
        result = self.manager.verify_file(
            file_metadata=row, access_token=row["access_token"],
            expected_sha256=digest, user_authorized=True,
        )
        self.assertEqual(result["status"], "INTEGRITY_MATCH")
        self.assertFalse(result["content_stored"])

    def test_verify_reports_mismatch_without_changing_source(self):
        row = self.listing()["files"][0]
        result = self.manager.verify_file(
            file_metadata=row, access_token=row["access_token"],
            expected_sha256="0" * 64, user_authorized=True,
        )
        self.assertEqual(result["status"], "INTEGRITY_MISMATCH")
        self.assertEqual(self.provider.data, b"sample file")

    def test_permission_is_revalidated_on_each_read(self):
        row = self.listing()["files"][0]
        self.provider.allowed = False
        with self.assertRaises(PermissionError):
            self.manager.index_file(
                file_metadata=row, access_token=row["access_token"],
                user_authorized=True,
            )
        self.assertEqual(self.provider.reads, 0)

    def test_catalog_is_append_only_and_no_mutation_features(self):
        report = self.manager.inspect()
        self.assertTrue(report["append_only_catalog"])
        self.assertFalse(report["source_overwrite"])
        self.assertFalse(report["rename_move_delete"])
        self.assertFalse(report["automatic_sync_or_upload"])

    def test_rejects_unbounded_search(self):
        with self.assertRaises(ValueError):
            self.manager.search("x" * 513)


if __name__ == "__main__":
    unittest.main()
