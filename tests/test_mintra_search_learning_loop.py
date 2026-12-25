import unittest

from src.mintra_agent import MINTRAAgent
from src.mintra_circuit_hub import MintraCircuitHub
from src.mintra_external_first_search import MintraExternalFirstSearchCircuit
from src.mintra_search_source_learning import MintraSearchSourceLearning
from src.mintra_search_learning_loop import MintraSearchLearningLoop


def source(**overrides):
    item = {
        "source_id": "provider-a",
        "display_name": "Example Search",
        "endpoint_url": "https://api.example.test/search",
        "documentation_url": "https://docs.example.test/search",
        "access_method": "OFFICIAL_API",
        "auth_mode": "NONE",
        "capabilities": ["WEB_SEARCH"],
        "terms_status": "REVIEWED",
        "host_adapter_available": True,
        "enabled_by_owner": True,
    }
    item.update(overrides)
    return item


class FakeProvider:
    def generate(self, *, system_prompt, user_message, evidence):
        return "reviewed search context"


class FakeExternal:
    def __init__(self, events):
        self.events = events

    def search(self, *, query, limit):
        self.events.append("EXTERNAL")
        return [{
            "source_id": "web-1", "title": "External result",
            "snippet": "Unverified result", "url": "https://example.test/result",
        }]


class FakeInternal:
    def __init__(self, events):
        self.events = events

    def search(self, *, query, limit):
        self.events.append("INTERNAL")
        return [{
            "source_id": "kb-1", "title": "Internal result",
            "snippet": "Internal unverified result", "source_ref": "kb://record/1",
        }]


class MintraSearchLearningLoopTests(unittest.TestCase):
    def setUp(self):
        self.agent = MINTRAAgent(FakeProvider())
        events = []
        search = MintraExternalFirstSearchCircuit(
            self.agent, FakeExternal(events), FakeInternal(events)
        )
        self.hub = MintraCircuitHub(self.agent, search=search)
        self.learning = MintraSearchSourceLearning(self.agent)
        self.loop = MintraSearchLearningLoop(self.hub, self.learning)
        self.events = events
        self.plan = self.loop.discover([source()])

    def authorized(self):
        return {
            "external_search_enabled": True,
            "external_search_authorized": True,
            "internal_search_enabled": True,
            "internal_search_authorized": True,
            "searched_at": "2026-12-25T08:00:00+07:00",
        }

    def test_inspection_verifies_shared_agent_without_provider_probe(self):
        report = self.loop.inspect()
        self.assertTrue(report["shared_agent_instance_verified"])
        self.assertTrue(report["search_circuit_configured"])
        self.assertFalse(report["provider_probed"])

    def test_discovery_does_not_contact_provider(self):
        self.assertEqual(self.plan.candidates[0]["source_id"], "provider-a")
        self.assertEqual(self.events, [])

    def test_ready_selected_source_uses_existing_external_first_hub(self):
        result = self.loop.search(
            self.plan, selected_source_id="provider-a",
            adapter_binding_source_id="provider-a",
            query="test query", **self.authorized()
        )
        self.assertTrue(result.search_executed)
        self.assertEqual(self.events, ["EXTERNAL", "INTERNAL"])
        self.assertTrue(result.search_result.external_search_attempted_first)
        self.assertFalse(result.external_actions_executed)

    def test_mismatched_adapter_binding_is_rejected_before_search(self):
        with self.assertRaises(PermissionError):
            self.loop.search(
                self.plan, selected_source_id="provider-a",
                adapter_binding_source_id="different-provider",
                query="test query", **self.authorized()
            )
        self.assertEqual(self.events, [])

    def test_unready_source_is_blocked_without_search(self):
        plan = self.loop.discover([source(enabled_by_owner=False)])
        result = self.loop.search(
            plan, selected_source_id="provider-a",
            adapter_binding_source_id="provider-a",
            query="test query", **self.authorized()
        )
        self.assertEqual(result.status, "BLOCKED_SOURCE_NOT_READY")
        self.assertFalse(result.search_executed)
        self.assertEqual(self.events, [])

    def test_existing_authorization_gates_are_not_weakened(self):
        with self.assertRaises(PermissionError):
            self.loop.search(
                self.plan, selected_source_id="provider-a",
                adapter_binding_source_id="provider-a",
                query="test query",
                searched_at="2026-12-25T08:00:00+07:00",
                external_search_enabled=True,
                external_search_authorized=False,
                internal_search_enabled=True,
                internal_search_authorized=True,
            )
        self.assertEqual(self.events, [])

    def test_learning_feedback_requires_explicit_review_and_evidence(self):
        with self.assertRaises(RuntimeError):
            self.loop.record_reviewed_outcome(
                self.plan, source_id="provider-a",
                outcome="CONFIRMED_USEFUL", evidence_ids=[],
                reviewer_id="owner", recorded_at="2026-12-25T08:00:00+07:00",
            )

    def test_loop_rejects_learning_facade_bound_to_another_agent(self):
        with self.assertRaises(ValueError):
            MintraSearchLearningLoop(
                self.hub, MintraSearchSourceLearning(MINTRAAgent(FakeProvider()))
            )


if __name__ == "__main__":
    unittest.main()
