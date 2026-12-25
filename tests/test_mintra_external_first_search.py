import unittest

from src.mintra_agent import MINTRAAgent
from src.mintra_external_first_search import MintraExternalFirstSearchCircuit


class FakeProvider:
    def __init__(self):
        self.messages = []

    def generate(self, *, system_prompt, user_message, evidence):
        self.messages.append((user_message, evidence))
        return "Search review prepared."


class FakeExternal:
    def __init__(self, events, hits=None, error=None):
        self.events, self.hits, self.error = events, hits or [], error

    def search(self, *, query, limit):
        self.events.append("EXTERNAL")
        if self.error:
            raise self.error
        return self.hits[:limit]


class FakeInternal:
    def __init__(self, events, hits=None):
        self.events, self.hits = events, hits or []

    def search(self, *, query, limit):
        self.events.append("INTERNAL")
        return self.hits[:limit]


def external_hit():
    return {
        "source_id": "web-001",
        "title": "Public source title",
        "snippet": "A short externally retrieved excerpt.",
        "url": "https://example.org/source",
        "published_at": "2026-12-24T10:00:00+00:00",
    }


def internal_hit():
    return {
        "source_id": "kb-001",
        "title": "Internal record title",
        "snippet": "A short internal knowledge excerpt.",
        "source_ref": "knowledge://record/001",
    }


class MintraExternalFirstSearchCircuitTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.provider = FakeProvider()
        self.circuit = MintraExternalFirstSearchCircuit(
            MINTRAAgent(self.provider),
            FakeExternal(self.events, [external_hit()]),
            FakeInternal(self.events, [internal_hit()]),
        )

    def search(self, **overrides):
        args = {
            "query": "MINTRA external-first search",
            "searched_at": "2026-12-25T01:00:00+07:00",
            "external_search_enabled": True,
            "external_search_authorized": True,
            "internal_search_enabled": True,
            "internal_search_authorized": True,
        }
        args.update(overrides)
        return self.circuit.search(**args)

    def test_external_is_called_before_internal(self):
        result = self.search()
        self.assertEqual(self.events, ["EXTERNAL", "INTERNAL"])
        self.assertEqual(result.search_order, ("EXTERNAL", "INTERNAL"))
        self.assertTrue(result.external_search_attempted_first)

    def test_both_sources_reach_same_existing_agent_with_distinct_provenance(self):
        result = self.search()
        self.assertEqual(result.agent_response.answer, "Search review prepared.")
        self.assertEqual(len(result.external_results), 1)
        self.assertEqual(len(result.internal_results), 1)
        self.assertEqual(result.external_results[0]["evidence_status"], "SOURCE_UNVERIFIED")
        self.assertEqual(result.internal_results[0]["source_kind"], "INTERNAL")
        message, evidence = self.provider.messages[0]
        self.assertIn("[EXTERNAL]", message)
        self.assertIn("[INTERNAL]", message)
        self.assertEqual(len(evidence), 2)
        self.assertTrue(all(item["status"] == "SOURCE_UNVERIFIED" for item in evidence))

    def test_external_failure_is_recorded_before_internal_search(self):
        events = []
        circuit = MintraExternalFirstSearchCircuit(
            MINTRAAgent(self.provider),
            FakeExternal(events, error=TimeoutError("private error detail")),
            FakeInternal(events, [internal_hit()]),
        )
        result = circuit.search(
            "query", searched_at="2026-12-25T01:00:00+07:00",
            external_search_enabled=True, external_search_authorized=True,
            internal_search_enabled=True, internal_search_authorized=True,
        )
        self.assertEqual(events, ["EXTERNAL", "INTERNAL"])
        self.assertEqual(result.external_status, "FAILED")
        self.assertEqual(result.external_error_type, "TimeoutError")
        self.assertEqual(result.internal_results[0]["source_id"], "kb-001")

    def test_requires_external_and_internal_authorization(self):
        with self.assertRaises(PermissionError):
            self.search(external_search_authorized=False)
        with self.assertRaises(PermissionError):
            self.search(internal_search_enabled=False)
        self.assertEqual(self.events, [])

    def test_invalid_external_url_is_rejected_and_internal_search_runs_second(self):
        bad = dict(external_hit(), url="http://example.org/source")
        events = []
        circuit = MintraExternalFirstSearchCircuit(
            MINTRAAgent(self.provider), FakeExternal(events, [bad]),
            FakeInternal(events, [internal_hit()]),
        )
        result = circuit.search(
            "query", searched_at="2026-12-25T01:00:00+07:00",
            external_search_enabled=True, external_search_authorized=True,
            internal_search_enabled=True, internal_search_authorized=True,
        )
        self.assertEqual(result.external_status, "FAILED")
        self.assertEqual(result.external_error_type, "ValueError")
        self.assertEqual(events, ["EXTERNAL", "INTERNAL"])

    def test_rejects_missing_timezone_and_invalid_limits(self):
        with self.assertRaises(ValueError):
            self.search(searched_at="2026-12-25T01:00:00")
        with self.assertRaises(ValueError):
            self.search(limit=0)
        self.assertEqual(self.events, [])

    def test_duplicate_external_references_are_rejected_without_partial_hits(self):
        duplicate = [external_hit(), external_hit()]
        events = []
        circuit = MintraExternalFirstSearchCircuit(
            MINTRAAgent(self.provider), FakeExternal(events, duplicate),
            FakeInternal(events, [internal_hit()]),
        )
        with self.assertRaises(ValueError):
            circuit.search(
                "query", searched_at="2026-12-25T01:00:00+07:00",
                external_search_enabled=True, external_search_authorized=True,
                internal_search_enabled=True, internal_search_authorized=True,
            )

    def test_no_external_or_internal_adapter_is_called_without_both_permissions(self):
        with self.assertRaises(PermissionError):
            self.search(internal_search_authorized=False)
        self.assertEqual(self.events, [])

    def test_requested_action_is_not_executed_by_search_circuit(self):
        result = self.search(requested_action="send a message")
        self.assertEqual(
            result.agent_response.execution_status,
            "ACTION_NOT_EXECUTED_OWNER_APPROVAL_REQUIRED",
        )
        self.assertFalse(result.external_action_executed)


if __name__ == "__main__":
    unittest.main()
