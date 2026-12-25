"""Tests for MINTRA currency knowledge and conversion arithmetic."""
import unittest
from decimal import Decimal

from src.mintra_agent import MINTRAAgent, MintraRequest
from src.mintra_currency_knowledge import (
    CURRENCY_KNOWLEDGE_STATUS,
    MintraCurrencyKnowledge,
)


class MintraCurrencyKnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.agent = MINTRAAgent()
        self.knowledge = MintraCurrencyKnowledge(self.agent)

    def test_manifest_marks_registry_partial_and_live_rates_unavailable(self):
        manifest = self.knowledge.inspect()
        self.assertEqual(manifest["topic_count"], 7)
        self.assertEqual(manifest["illustrative_currency_count"], 12)
        self.assertFalse(manifest["registry_is_complete"])
        self.assertFalse(manifest["live_fx_rate_connected"])
        self.assertFalse(manifest["trading_or_payment_enabled"])

    def test_iso_registry_keeps_numeric_codes_as_strings(self):
        self.assertEqual(self.knowledge.get_currency("THB")["numeric_code"], "764")
        self.assertEqual(self.knowledge.get_currency("AUD")["numeric_code"], "036")
        self.assertEqual(self.knowledge.get_currency("JPY")["minor_unit"], 0)

    def test_registry_is_explicitly_partial(self):
        item = self.knowledge.get_currency("USD")
        self.assertEqual(item["registry_scope"], "ILLUSTRATIVE_PARTIAL_SUBSET")
        self.assertEqual(item["registry_status"], CURRENCY_KNOWLEDGE_STATUS)
        with self.assertRaises(KeyError):
            self.knowledge.get_currency("XXX")

    def test_topic_search_finds_exchange_rate_conventions(self):
        found = self.knowledge.search_topics("base currency quote currency reciprocal")
        self.assertTrue(found)
        self.assertEqual(found[0]["topic_id"], "CURRENCY_02")

    def test_conversion_uses_target_units_per_source_unit(self):
        result = self.knowledge.convert_amount(
            Decimal("100"), rate=Decimal("35.25"),
            source_code="USD", target_code="THB",
        )
        self.assertEqual(result["target_amount"], "3525.00")
        self.assertEqual(result["rate_convention"], "1 USD = 35.25 THB")
        self.assertFalse(result["rounding_applied"])
        self.assertFalse(result["live_rate_fetched"])

    def test_conversion_does_not_invent_or_fetch_rate(self):
        result = self.knowledge.convert_amount(
            "10", rate="0.9", source_code="EUR", target_code="USD"
        )
        self.assertEqual(result["rate_origin"], "CALLER_SUPPLIED_NOT_VERIFIED_BY_MINTRA")
        self.assertFalse(result["fees_or_spread_included"])

    def test_conversion_rejects_float_and_invalid_rates(self):
        with self.assertRaises(TypeError):
            self.knowledge.convert_amount(10.0, rate="30", source_code="USD", target_code="THB")
        with self.assertRaises(ValueError):
            self.knowledge.convert_amount("10", rate="0", source_code="USD", target_code="THB")
        with self.assertRaises(ValueError):
            self.knowledge.convert_amount("-1", rate="30", source_code="USD", target_code="THB")

    def test_currency_codes_are_validated(self):
        with self.assertRaises(ValueError):
            self.knowledge.get_currency("US")
        with self.assertRaises(ValueError):
            self.knowledge.convert_amount("1", rate="1", source_code="US1", target_code="THB")

    def test_request_contains_source_references_with_unverified_status(self):
        request = self.knowledge.prepare_agent_request(
            "Explain real exchange rates", topic_ids=["CURRENCY_06"]
        )
        self.assertIsInstance(request, MintraRequest)
        self.assertTrue(request.evidence)
        self.assertTrue(all(item.status == CURRENCY_KNOWLEDGE_STATUS for item in request.evidence))
        self.assertTrue(all(item.source_uri.startswith("https://") for item in request.evidence))

    def test_same_existing_agent_is_used_without_provider_assumption(self):
        request = self.knowledge.prepare_agent_request("Explain FX market structure")
        result = self.agent.process(request)
        self.assertEqual(result.status, "MODEL_NOT_CONFIGURED")
        self.assertEqual(result.execution_status, "NO_EXTERNAL_ACTION_EXECUTED")

    def test_unknown_topics_and_empty_queries_are_rejected(self):
        with self.assertRaises(KeyError):
            self.knowledge.get_topic("UNKNOWN")
        with self.assertRaises(ValueError):
            self.knowledge.search_topics(" ")


if __name__ == "__main__":
    unittest.main()
