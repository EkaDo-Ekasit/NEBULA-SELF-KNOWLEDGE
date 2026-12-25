"""Tests for MINTRA cellular respiration biochemistry knowledge."""
import unittest

from src.mintra_agent import MINTRAAgent, MintraRequest
from src.mintra_cellular_respiration import (
    KNOWLEDGE_STATUS,
    MintraCellularRespirationKnowledge,
)


class MintraCellularRespirationTests(unittest.TestCase):
    def setUp(self):
        self.agent = MINTRAAgent()
        self.knowledge = MintraCellularRespirationKnowledge(self.agent)

    def test_manifest_reports_all_topics_and_sources(self):
        manifest = self.knowledge.inspect()
        self.assertEqual(manifest["topic_count"], 8)
        self.assertGreaterEqual(manifest["source_count"], 5)
        self.assertFalse(manifest["claim_level_lineage_completed"])

    def test_glycolysis_is_located_in_cytosol(self):
        topic = self.knowledge.get_topic("CELL_RESP_01")
        self.assertEqual(topic["location"], "Cytosol")
        self.assertIn("Net 2 ATP", topic["outputs"])

    def test_pyruvate_oxidation_links_glycolysis_to_tca(self):
        topic = self.knowledge.get_topic("CELL_RESP_02")
        self.assertIn("Acetyl-CoA", topic["outputs"])
        self.assertIn("CO2", topic["outputs"])

    def test_tca_cycle_yields_three_nadh_and_one_fadh2_per_turn(self):
        topic = self.knowledge.get_topic("CELL_RESP_03")
        self.assertIn("3 NADH", topic["outputs"])
        self.assertIn("1 FADH2", topic["outputs"])

    def test_complex_two_is_explicitly_non_proton_pumping(self):
        topic = self.knowledge.get_topic("CELL_RESP_04")
        self.assertTrue(any("Complex II does not pump protons" in item
                            for item in topic["caveats"]))

    def test_oxygen_is_terminal_electron_acceptor(self):
        topic = self.knowledge.get_topic("CELL_RESP_04")
        self.assertTrue(any("terminal electron acceptor" in item
                            for item in topic["caveats"]))

    def test_proton_motive_force_includes_electrical_and_chemical_components(self):
        topic = self.knowledge.get_topic("CELL_RESP_05")
        self.assertIn("ΔpH", topic["key_molecules"])
        self.assertIn("Δψ", topic["key_molecules"])

    def test_fermentation_regenerates_nad_plus_without_extra_atp(self):
        topic = self.knowledge.get_topic("CELL_RESP_08")
        self.assertTrue(any("does not add ATP" in item for item in topic["caveats"]))

    def test_search_topics_finds_atp_synthase(self):
        found = self.knowledge.search_topics("ATP synthase proton gradient")
        self.assertTrue(found)
        self.assertEqual(found[0]["topic_id"], "CELL_RESP_06")

    def test_energy_balance_reports_range_not_fixed_universal_yield(self):
        balance = self.knowledge.energy_balance_per_glucose()
        self.assertEqual(balance["total_nadh"], 10)
        self.assertEqual(balance["total_fadh2"], 2)
        self.assertEqual(balance["total_substrate_level_atp_equivalents"], 4)
        self.assertEqual(balance["approximate_total_atp"], "30-32")
        self.assertEqual(balance["knowledge_status"], "SOURCE_UNVERIFIED")

    def test_agent_request_contains_source_references(self):
        request = self.knowledge.prepare_agent_request(
            "Explain oxidative phosphorylation",
            topic_ids=["CELL_RESP_04", "CELL_RESP_05", "CELL_RESP_06"],
        )
        self.assertIsInstance(request, MintraRequest)
        self.assertTrue(request.evidence)
        self.assertTrue(all(item.status == KNOWLEDGE_STATUS for item in request.evidence))
        self.assertTrue(all(item.source_uri.startswith("https://") for item in request.evidence))

    def test_agent_is_reused_without_provider_assumption(self):
        request = self.knowledge.prepare_agent_request("Explain glycolysis", topic_ids=["CELL_RESP_01"])
        result = self.knowledge.agent.process(request)
        self.assertEqual(result.status, "MODEL_NOT_CONFIGURED")
        self.assertEqual(result.execution_status, "NO_EXTERNAL_ACTION_EXECUTED")

    def test_unknown_topic_and_empty_question_are_rejected(self):
        with self.assertRaises(KeyError):
            self.knowledge.get_topic("UNKNOWN")
        with self.assertRaises(ValueError):
            self.knowledge.prepare_agent_request(" ")

    def test_sources_are_explicitly_not_claimed_as_authenticated(self):
        topic = self.knowledge.get_topic("CELL_RESP_01")
        self.assertEqual(topic["knowledge_status"], "SOURCE_UNVERIFIED")
        self.assertFalse(self.knowledge.inspect()["source_content_bytes_authenticated"])


if __name__ == "__main__":
    unittest.main()
