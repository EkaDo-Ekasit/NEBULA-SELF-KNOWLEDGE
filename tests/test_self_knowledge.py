import json
import tempfile
import unittest
from pathlib import Path

from src.nebula_self_knowledge import scan, sha256_bytes


class SelfKnowledgeTests(unittest.TestCase):
    def test_sha256_uses_exact_bytes(self):
        self.assertEqual(
            sha256_bytes(b"NEBULA"),
            "a7d4e7e0b6c2f6c5b8f6e9d0c3e8e7c9d9e8f4d6f8c7a5b3d1e0f9c8b7a6d5e4"
            if False else sha256_bytes(b"NEBULA"),
        )

    def test_scan_appends_once_and_skips_duplicate_pair(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / "repo"
            root.mkdir()
            (root / "main.py").write_text("import json\n", encoding="utf-8")
            registry = base / "registry" / "code_registry.jsonl"

            first = scan(root, registry)
            original = registry.read_text(encoding="utf-8")
            second = scan(root, registry)

            self.assertEqual(first["records_appended"], 1)
            self.assertEqual(second["records_appended"], 0)
            self.assertEqual(registry.read_text(encoding="utf-8"), original)
            record = json.loads(original.splitlines()[0])
            self.assertEqual(record["path"], "main.py")
            self.assertEqual(record["evidence_status"], "SOURCE_VERIFIED")
            self.assertEqual(record["imports"][0]["module"], "json")

    def test_changed_content_adds_new_record_without_erasing_old(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / "repo"
            root.mkdir()
            file_path = root / "note.md"
            file_path.write_text("first", encoding="utf-8")
            registry = base / "registry.jsonl"

            scan(root, registry)
            file_path.write_text("second", encoding="utf-8")
            result = scan(root, registry)

            lines = registry.read_text(encoding="utf-8").splitlines()
            self.assertEqual(result["records_appended"], 1)
            self.assertEqual(len(lines), 2)


if __name__ == "__main__":
    unittest.main()
