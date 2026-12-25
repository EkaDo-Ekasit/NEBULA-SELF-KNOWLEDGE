"""Tests for MINTRA programming-language knowledge and evidence routing."""
import unittest

from src.mintra_agent import MINTRAAgent, MintraRequest
from src.mintra_programming_language_knowledge import (
    PROGRAMMING_LANGUAGE_STATUS,
    MintraProgrammingLanguageKnowledge,
)


class MintraProgrammingLanguageKnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.agent = MINTRAAgent()
        self.knowledge = MintraProgrammingLanguageKnowledge(self.agent)

    def test_manifest_is_explicit_about_capability_boundaries(self):
        manifest = self.knowledge.inspect()
        self.assertEqual(manifest["language_count"], 7)
        self.assertEqual(manifest["topic_count"], 12)
        self.assertFalse(manifest["code_execution_enabled"])
        self.assertFalse(manifest["compiler_or_interpreter_connected"])
        self.assertFalse(manifest["package_registry_connected"])
        self.assertFalse(manifest["persisted_by_circuit"])

    def test_language_catalog_contains_multiple_language_families(self):
        languages = {item["language_id"]: item for item in self.knowledge.list_languages()}
        self.assertIn("PYTHON", languages)
        self.assertIn("JAVASCRIPT", languages)
        self.assertIn("TYPESCRIPT", languages)
        self.assertIn("JAVA", languages)
        self.assertIn("GO", languages)
        self.assertIn("RUST", languages)
        self.assertIn("SQL", languages)
        self.assertEqual(languages["SQL"]["category"], "DECLARATIVE_QUERY_LANGUAGE")

    def test_language_profile_preserves_source_status_and_caveats(self):
        profile = self.knowledge.get_language("typescript")
        self.assertEqual(profile["language_id"], "TYPESCRIPT")
        self.assertTrue(profile["caveats"])
        self.assertTrue(profile["sources"])
        self.assertTrue(all(
            source["source_status"] == PROGRAMMING_LANGUAGE_STATUS
            for source in profile["sources"]
        ))

    def test_topic_search_finds_type_system_and_thai_terms(self):
        found = self.knowledge.search_topics("static typing type inference")
        self.assertTrue(found)
        self.assertEqual(found[0]["topic_id"], "CODE_02")
        thai_found = self.knowledge.search_topics("ชนิดข้อมูล")
        self.assertTrue(thai_found)
        self.assertEqual(thai_found[0]["topic_id"], "CODE_02")

    def test_sql_topic_is_separate_from_general_purpose_languages(self):
        sql = self.knowledge.get_language("SQL")
        self.assertEqual(sql["category"], "DECLARATIVE_QUERY_LANGUAGE")
        topic = self.knowledge.get_topic("CODE_12")
        self.assertIn("POSTGRESQL_SQL_DOCUMENTATION", topic["source_ids"])

    def test_request_contains_unique_unverified_source_evidence(self):
        request = self.knowledge.prepare_agent_request(
            "Explain static and dynamic typing", topic_ids=["CODE_02"]
        )
        self.assertIsInstance(request, MintraRequest)
        self.assertTrue(request.evidence)
        ids = [item.evidence_id for item in request.evidence]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(item.status == PROGRAMMING_LANGUAGE_STATUS for item in request.evidence))
        self.assertTrue(all(item.source_uri.startswith("https://") for item in request.evidence))

    def test_unknown_language_and_topic_are_rejected(self):
        with self.assertRaises(KeyError):
            self.knowledge.get_language("UNKNOWN")
        with self.assertRaises(KeyError):
            self.knowledge.get_topic("CODE_99")
        with self.assertRaises(ValueError):
            self.knowledge.search_topics(" ")

    def test_unknown_topic_ids_are_rejected_before_agent_request(self):
        with self.assertRaises(ValueError):
            self.knowledge.prepare_agent_request("Explain types", topic_ids=["CODE_02", "UNKNOWN"])

    def test_request_does_not_claim_execution_or_configure_a_model(self):
        request = self.knowledge.prepare_agent_request("Explain Python modules")
        result = self.agent.process(request)
        self.assertEqual(result.status, "MODEL_NOT_CONFIGURED")
        self.assertEqual(result.execution_status, "NO_EXTERNAL_ACTION_EXECUTED")


if __name__ == "__main__":
    unittest.main()
