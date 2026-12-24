import json
import tempfile
import unittest
from pathlib import Path

from src.repository_intelligence import build_repository_inventory, snapshot_manifest


class RepositoryIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.records = [
            {
                "full_name": "org/core",
                "access": "READ_ONLY",
                "allowlisted": True,
                "repository_role": "core",
                "relationships": [{
                    "target": "org/docs",
                    "relationship_type": "DOCUMENTS",
                    "status": "VERIFIED",
                    "evidence_ids": ["sha256:fixture-doc"],
                }],
            },
            {
                "full_name": "org/docs",
                "access": "READ_ONLY",
                "allowlisted": True,
                "repository_role": "documentation",
                "relationships": [],
            },
        ]

    def test_only_explicit_allowlisted_repositories_are_included(self):
        result = build_repository_inventory(self.records)
        self.assertEqual(result["repository_count"], 2)
        self.assertEqual(result["relationship_count"], 1)
        self.assertEqual(result["relationships"][0]["source"], "org/core")
        self.assertEqual(result["relationships"][0]["target"], "org/docs")
        self.assertFalse(result["relationships"][0]["ownership_verified"])

    def test_repository_name_similarity_does_not_create_relationship(self):
        records = [
            {"full_name": "org/stella", "access": "READ_ONLY", "allowlisted": True},
            {"full_name": "org/stella-biomolecular", "access": "READ_ONLY", "allowlisted": True},
        ]
        result = build_repository_inventory(records)
        self.assertEqual(result["relationship_count"], 0)

    def test_rejects_repository_not_explicitly_allowlisted(self):
        records = [{"full_name": "org/core", "access": "READ_ONLY", "allowlisted": False}]
        with self.assertRaisesRegex(ValueError, "not explicitly allowlisted"):
            build_repository_inventory(records)

    def test_rejects_non_read_only_access(self):
        records = [{"full_name": "org/core", "access": "WRITE", "allowlisted": True}]
        with self.assertRaisesRegex(ValueError, "READ_ONLY"):
            build_repository_inventory(records)

    def test_rejects_relationship_target_outside_allowlist(self):
        records = [{
            "full_name": "org/core", "access": "READ_ONLY", "allowlisted": True,
            "relationships": [{
                "target": "org/unknown", "relationship_type": "RELATED_TO",
                "status": "UNVERIFIED_CLAIM", "evidence_ids": ["ref-1"],
            }],
        }]
        with self.assertRaisesRegex(ValueError, "not in the explicit allowlist"):
            build_repository_inventory(records)

    def test_rejects_relationship_without_evidence_reference(self):
        records = [
            {"full_name": "org/core", "access": "READ_ONLY", "allowlisted": True,
             "relationships": [{
                 "target": "org/docs", "relationship_type": "DOCUMENTS",
                 "status": "VERIFIED", "evidence_ids": [],
             }]},
            {"full_name": "org/docs", "access": "READ_ONLY", "allowlisted": True},
        ]
        with self.assertRaisesRegex(ValueError, "evidence_id"):
            build_repository_inventory(records)

    def test_rejects_duplicate_repository_records(self):
        record = {"full_name": "org/core", "access": "READ_ONLY", "allowlisted": True}
        with self.assertRaisesRegex(ValueError, "duplicate repository"):
            build_repository_inventory([record, record])

    def test_snapshot_is_append_only_and_deduplicated(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            manifest = base / "allowlist.jsonl"
            output = base / "repository_inventory.jsonl"
            manifest.write_text(
                "".join(json.dumps(item) + "\n" for item in self.records),
                encoding="utf-8",
            )
            first = snapshot_manifest(manifest, output)
            original = output.read_text(encoding="utf-8")
            second = snapshot_manifest(manifest, output)
            self.assertEqual(first["records_appended"], 1)
            self.assertEqual(second["records_appended"], 0)
            self.assertEqual(output.read_text(encoding="utf-8"), original)
            snapshot = json.loads(original.splitlines()[0])
            self.assertEqual(snapshot["repository_count"], 2)
            self.assertEqual(snapshot["relationship_count"], 1)


if __name__ == "__main__":
    unittest.main()
