"""Tests for MINTRA's listening-speaking-reading-writing knowledge circuit."""
import unittest

from src.mintra_agent import MINTRAAgent, MintraRequest
from src.mintra_lsrw_knowledge import LSRW_SOURCE_STATUS, MintraLSRWKnowledge


class MintraLSRWKnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.agent = MINTRAAgent()
        self.knowledge = MintraLSRWKnowledge(self.agent)

    def test_manifest_describes_four_skills_and_capability_boundaries(self):
        manifest = self.knowledge.inspect()
        self.assertEqual(manifest["skill_count"], 4)
        self.assertEqual(manifest["topic_count"], 9)
        self.assertFalse(manifest["audio_capture_enabled"])
        self.assertFalse(manifest["speech_output_enabled"])
        self.assertFalse(manifest["automated_proficiency_scoring_enabled"])
        self.assertFalse(manifest["learner_progress_persisted"])

    def test_skill_catalog_contains_receptive_and_productive_modes(self):
        skills = {item["skill_id"]: item for item in self.knowledge.list_skills()}
        self.assertEqual(set(skills), {"LISTENING", "SPEAKING", "READING", "WRITING"})
        self.assertEqual(skills["LISTENING"]["mode"], "RECEPTION")
        self.assertEqual(skills["READING"]["mode"], "RECEPTION")
        self.assertEqual(skills["SPEAKING"]["mode"], "PRODUCTION_AND_INTERACTION")
        self.assertEqual(skills["WRITING"]["mode"], "PRODUCTION")

    def test_each_skill_has_subskills_practice_and_assessment_dimensions(self):
        for skill in self.knowledge.list_skills():
            self.assertTrue(skill["subskills"])
            self.assertTrue(skill["practice_methods"])
            self.assertTrue(skill["assessment_dimensions"])
            self.assertTrue(skill["common_difficulties"])

    def test_source_provenance_is_preserved_as_unverified(self):
        skill = self.knowledge.get_skill("listening")
        self.assertTrue(skill["sources"])
        self.assertTrue(all(
            source["source_status"] == LSRW_SOURCE_STATUS
            for source in skill["sources"]
        ))

    def test_topic_search_supports_english_and_thai(self):
        found = self.knowledge.search("listening comprehension gist")
        self.assertTrue(found)
        self.assertEqual(found[0]["topic_id"], "LSRW_02")
        thai = self.knowledge.search("การฟัง")
        self.assertTrue(thai)
        self.assertEqual(thai[0]["topic_id"], "LSRW_01")

    def test_unknown_skill_topic_and_empty_search_are_rejected(self):
        with self.assertRaises(KeyError):
            self.knowledge.get_skill("UNKNOWN")
        with self.assertRaises(KeyError):
            self.knowledge.get_topic("LSRW_99")
        with self.assertRaises(ValueError):
            self.knowledge.search(" ")

    def test_request_can_scope_to_one_skill_and_topic(self):
        request = self.knowledge.prepare_agent_request(
            "How can I improve listening for gist?",
            skill_ids=["LISTENING"], topic_ids=["LSRW_02"],
        )
        self.assertIsInstance(request, MintraRequest)
        self.assertIn("LISTENING", request.message)
        self.assertTrue(request.evidence)
        self.assertTrue(all(item.status == LSRW_SOURCE_STATUS for item in request.evidence))

    def test_unknown_skill_or_topic_ids_are_rejected(self):
        with self.assertRaises(ValueError):
            self.knowledge.prepare_agent_request("Question", skill_ids=["LISTENING", "UNKNOWN"])
        with self.assertRaises(ValueError):
            self.knowledge.prepare_agent_request("Question", topic_ids=["LSRW_99"])

    def test_request_refuses_to_infer_proficiency_without_evidence(self):
        request = self.knowledge.prepare_agent_request("What CEFR level am I?")
        self.assertIn("Do not assign a proficiency score or CEFR level", request.message)

    def test_unconfigured_agent_does_not_claim_assessment_or_external_action(self):
        result = self.knowledge.ask("Assess my speaking level")
        self.assertEqual(result.status, "MODEL_NOT_CONFIGURED")
        self.assertEqual(result.execution_status, "NO_EXTERNAL_ACTION_EXECUTED")


if __name__ == "__main__":
    unittest.main()
