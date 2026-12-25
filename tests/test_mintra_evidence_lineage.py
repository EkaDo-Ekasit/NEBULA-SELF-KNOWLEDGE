import hashlib
import unittest

from src.mintra_evidence_lineage import assess_evidence_lineage


def registry_record(path, content, *, observed_at="2026-12-25T08:00:00+07:00"):
    return {
        "schema": "nebula.code_registry.record/1",
        "observed_at": observed_at,
        "path": path,
        "size_bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
        "language": "text",
        "evidence_status": "SOURCE_VERIFIED",
        "verification_scope": "LOCAL_FILE_BYTES_ONLY",
    }


class MintraEvidenceLineageTests(unittest.TestCase):
    def setUp(self):
        self.content = b"NEBULA evidence fixture\n"
        self.record = registry_record("docs/evidence.txt", self.content)
        self.bindings = [{"evidence_id": "evidence-001",
                          "registry_path": "docs/evidence.txt"}]

    def test_matching_bytes_are_reported_as_hash_match_not_source_authentication(self):
        result = assess_evidence_lineage(
            ["evidence-001"], [self.record], self.bindings,
            {"evidence-001": self.content},
        )
        self.assertEqual(result["results"][0]["status"],
                         "REGISTERED_CONTENT_HASH_MATCH")
        self.assertTrue(result["all_evidence_hashes_match"])
        self.assertFalse(result["source_authenticity_verified"])
        self.assertFalse(result["source_truth_verified"])
        self.assertFalse(result["persistent_event_written"])

    def test_changed_bytes_are_detected(self):
        result = assess_evidence_lineage(
            ["evidence-001"], [self.record], self.bindings,
            {"evidence-001": b"changed bytes"},
        )
        self.assertEqual(result["results"][0]["status"],
                         "REGISTERED_CONTENT_HASH_MISMATCH")
        self.assertFalse(result["all_evidence_hashes_match"])

    def test_missing_binding_and_registry_entry_are_distinguished(self):
        result = assess_evidence_lineage(
            ["unbound", "missing"], [self.record],
            [{"evidence_id": "missing", "registry_path": "docs/missing.txt"}], {},
        )
        self.assertEqual(
            [item["status"] for item in result["results"]],
            ["NO_EXPLICIT_REGISTRY_BINDING", "REGISTRY_ENTRY_NOT_FOUND"],
        )

    def test_missing_content_is_not_treated_as_a_match(self):
        result = assess_evidence_lineage(
            ["evidence-001"], [self.record], self.bindings, {},
        )
        self.assertEqual(result["results"][0]["status"],
                         "CONTENT_BYTES_NOT_SUPPLIED")
        self.assertFalse(result["all_evidence_hashes_match"])

    def test_invalid_registry_digest_fails_closed(self):
        invalid = dict(self.record, sha256="not-a-digest")
        with self.assertRaisesRegex(ValueError, "sha256"):
            assess_evidence_lineage(
                ["evidence-001"], [invalid], self.bindings,
                {"evidence-001": self.content},
            )

    def test_duplicate_registry_paths_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate paths"):
            assess_evidence_lineage(
                ["evidence-001"], [self.record, self.record], self.bindings,
                {"evidence-001": self.content},
            )

    def test_duplicate_evidence_bindings_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate evidence_id"):
            assess_evidence_lineage(
                ["evidence-001"], [self.record],
                self.bindings + self.bindings,
                {"evidence-001": self.content},
            )

    def test_duplicate_evidence_ids_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "must not contain duplicates"):
            assess_evidence_lineage(
                ["evidence-001", "evidence-001"], [self.record],
                self.bindings, {"evidence-001": self.content},
            )

    def test_registry_requires_timezone_aware_timestamp(self):
        invalid = dict(self.record, observed_at="2026-12-25T08:00:00")
        with self.assertRaisesRegex(ValueError, "timezone offset"):
            assess_evidence_lineage(
                ["evidence-001"], [invalid], self.bindings,
                {"evidence-001": self.content},
            )


if __name__ == "__main__":
    unittest.main()
