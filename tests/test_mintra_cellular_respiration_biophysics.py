"""Tests for MINTRA's cellular-respiration biophysics extension."""
import unittest

from src.mintra_agent import MINTRAAgent, MintraRequest
from src.mintra_cellular_respiration import (
    KNOWLEDGE_STATUS,
    MintraCellularRespirationKnowledge,
)
from src.mintra_circuit_hub import MintraCircuitHub


class MintraCellularRespirationBiophysicsTests(unittest.TestCase):
    def setUp(self):
        self.agent = MINTRAAgent()
        self.knowledge = MintraCellularRespirationKnowledge(self.agent)

    def test_manifest_exposes_biophysics_knowledge_without_claiming_verification(self):
        manifest = self.knowledge.biophysics_manifest()
        self.assertEqual(manifest["topic_count"], 7)
        self.assertFalse(manifest["source_content_bytes_authenticated"])
        self.assertFalse(manifest["live_sensor_data_connected"])

    def test_topics_cover_redox_pmf_and_atp_synthase(self):
        ids = {item["topic_id"] for item in self.knowledge.list_biophysics_topics()}
        self.assertIn("CELL_BIOPHYS_01", ids)
        self.assertIn("CELL_BIOPHYS_02", ids)
        self.assertIn("CELL_BIOPHYS_05", ids)

    def test_pmf_topic_includes_both_electrical_and_chemical_terms(self):
        topic = self.knowledge.get_biophysics_topic("CELL_BIOPHYS_02")
        self.assertIn("Δψ", topic["summary"])
        self.assertIn("ΔpH", topic["summary"])
        self.assertEqual(topic["knowledge_status"], KNOWLEDGE_STATUS)

    def test_complex_two_is_zero_proton_pumping_in_reference_model(self):
        topic = self.knowledge.get_biophysics_topic("CELL_BIOPHYS_03")
        self.assertIn("Complex II transfers electrons but does not pump protons.", topic["caveats"][0] if topic["caveats"] else "")
        self.assertIn("4 H+", topic["summary"])

    def test_proton_leak_separates_oxygen_consumption_from_atp_output(self):
        topic = self.knowledge.get_biophysics_topic("CELL_BIOPHYS_04")
        self.assertIn("without proportional ATP synthesis", topic["summary"])

    def test_atp_synthase_does_not_assume_universal_h_plus_per_atp(self):
        relations = self.knowledge.biophysical_relations()
        self.assertIsNone(relations["fixed_universal_h_plus_per_atp"])
        self.assertIn("Fo", self.knowledge.get_biophysics_topic("CELL_BIOPHYS_05")["key_molecules"])

    def test_equations_include_units_and_sign_convention(self):
        relations = self.knowledge.biophysical_relations()
        self.assertEqual(len(relations["relations"]), 4)
        pmf = next(item for item in relations["relations"] if item["name"] == "proton_motive_force")
        self.assertIn("sign convention", pmf["convention"])
        self.assertEqual(pmf["units"]["delta_p"], "V")

    def test_search_finds_ros_and_redox_topics(self):
        self.assertEqual(self.knowledge.search_biophysics("reactive oxygen species")[0]["topic_id"], "CELL_BIOPHYS_07")
        self.assertEqual(self.knowledge.search_biophysics("redox electron transfer")[0]["topic_id"], "CELL_BIOPHYS_01")

    def test_request_uses_source_unverified_evidence_and_same_agent(self):
        request = self.knowledge.prepare_biophysics_request(
            "Explain proton-motive force", topic_ids=["CELL_BIOPHYS_02"]
        )
        self.assertIsInstance(request, MintraRequest)
        self.assertTrue(request.evidence)
        self.assertTrue(all(item.status == KNOWLEDGE_STATUS for item in request.evidence))
        self.assertTrue(all(item.source_uri.startswith("https://") for item in request.evidence))
        result = self.knowledge.agent.process(request)
        self.assertEqual(result.status, "MODEL_NOT_CONFIGURED")

    def test_unknown_topic_and_invalid_query_are_rejected(self):
        with self.assertRaises(KeyError):
            self.knowledge.get_biophysics_topic("UNKNOWN")
        with self.assertRaises(ValueError):
            self.knowledge.search_biophysics(" ")

    def test_hub_routes_biophysics_through_existing_respiration_circuit(self):
        knowledge = MintraCellularRespirationKnowledge(self.agent)
        hub = MintraCircuitHub(self.agent, cellular_respiration=knowledge)
        self.assertEqual(len(hub.cellular_respiration_biophysics_topics()), 7)
        self.assertTrue(hub.search_cellular_respiration_biophysics("ATP synthase"))
        request = hub.prepare_cellular_respiration_biophysics_request(
            "Explain chemiosmosis", topic_ids=["CELL_BIOPHYS_02", "CELL_BIOPHYS_05"]
        )
        self.assertTrue(request.evidence)
        self.assertIn("proton_motive_force", str(hub.cellular_respiration_biophysical_relations()))


if __name__ == "__main__":
    unittest.main()
