import unittest

from src.mintra_search_source_learning import (
    MintraSearchSourceLearning,
    discover_search_access_paths,
    normalize_search_source_catalog,
    record_reviewed_search_access_outcome,
)


def source(**overrides):
    value = {
        "source_id": "provider-a",
        "display_name": "Example Search",
        "endpoint_url": "https://api.example.test/search",
        "documentation_url": "https://docs.example.test/search",
        "access_method": "OFFICIAL_API",
        "auth_mode": "HOST_MANAGED_API_KEY",
        "capabilities": ["WEB_SEARCH"],
        "terms_status": "REVIEWED",
        "host_adapter_available": True,
        "enabled_by_owner": True,
    }
    value.update(overrides)
    return value


class FakeLearningAgent:
    def __init__(self):
        self.feedback = []
        self.proposal_calls = []

    def record_learning_feedback(self, **feedback):
        self.feedback.append(feedback)
        return {"status": "RECORDED", "persisted": True, "append_only": True}

    def propose_learning_from_experience(self, *, minimum_observations=3):
        self.proposal_calls.append(minimum_observations)
        return {"proposals": [], "minimum_observations": minimum_observations}


class SearchSourceLearningTests(unittest.TestCase):
    def test_discovery_ranks_ready_public_path_without_claiming_probe(self):
        catalog = [
            source(source_id="api-key", auth_mode="HOST_MANAGED_API_KEY"),
            source(
                source_id="public-feed",
                access_method="RSS_ATOM",
                auth_mode="NONE",
            ),
        ]
        plan = discover_search_access_paths(catalog)
        self.assertEqual(plan.candidates[0]["source_id"], "public-feed")
        self.assertFalse(plan.endpoints_probed)
        self.assertFalse(plan.credentials_accessed)
        self.assertFalse(plan.adapters_enabled)

    def test_candidates_require_owner_and_terms_review(self):
        plan = discover_search_access_paths([
            source(enabled_by_owner=False, terms_status="NOT_REVIEWED")
        ])
        candidate = plan.candidates[0]
        self.assertEqual(
            candidate["blockers"],
            ["TERMS_REVIEW_REQUIRED", "OWNER_ENABLEMENT_REQUIRED"],
        )

    def test_missing_host_adapter_is_not_marked_ready(self):
        plan = discover_search_access_paths([source(host_adapter_available=False)])
        self.assertIn("HOST_ADAPTER_REQUIRED", plan.candidates[0]["blockers"])

    def test_filters_by_required_capability(self):
        plan = discover_search_access_paths(
            [source(capabilities=["NEWS_FEED"])],
            required_capabilities=["WEB_SEARCH"],
        )
        self.assertEqual(plan.candidates, ())

    def test_rejects_non_https_or_embedded_credentials(self):
        for url in ("http://example.test/search", "https://user:pass@example.test/search"):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    normalize_search_source_catalog([source(endpoint_url=url)])

    def test_rejects_duplicate_sources_and_unknown_access_methods(self):
        with self.assertRaises(ValueError):
            normalize_search_source_catalog([source(), source()])
        with self.assertRaises(ValueError):
            normalize_search_source_catalog([source(access_method="GUESS_AND_SCAN")])

    def test_reviewed_outcome_appends_learning_and_returns_proposals(self):
        agent = FakeLearningAgent()
        plan = discover_search_access_paths([source()])
        result = record_reviewed_search_access_outcome(
            agent, plan,
            source_id="provider-a",
            outcome="CONFIRMED_USEFUL",
            evidence_ids=["evidence:official-docs-001"],
            reviewer_id="owner-review",
            recorded_at="2026-12-25T08:00:00+07:00",
        )
        self.assertTrue(result["append_only_ledger_used"])
        self.assertEqual(agent.feedback[0]["outcome"], "CONFIRMED_USEFUL")
        self.assertEqual(agent.proposal_calls, [3])
        self.assertFalse(result["adapters_enabled"])

    def test_rejects_feedback_without_source_evidence(self):
        agent = FakeLearningAgent()
        plan = discover_search_access_paths([source()])
        with self.assertRaises(ValueError):
            record_reviewed_search_access_outcome(
                agent, plan,
                source_id="provider-a",
                outcome="CONFIRMED_USEFUL",
                evidence_ids=[],
                reviewer_id="owner-review",
                recorded_at="2026-12-25T08:00:00+07:00",
            )


    def test_agent_bound_facade_uses_existing_learning_agent(self):
        agent = FakeLearningAgent()
        learning = MintraSearchSourceLearning(agent)
        plan = learning.discover([source()])
        result = learning.record_reviewed_outcome(
            plan,
            source_id="provider-a",
            outcome="CONFIRMED_USEFUL",
            evidence_ids=["evidence:official-docs-001"],
            reviewer_id="owner-review",
            recorded_at="2026-12-25T08:00:00+07:00",
        )
        self.assertEqual(result["source_id"], "provider-a")
        self.assertEqual(len(agent.feedback), 1)

    def test_rejects_unreviewed_or_unknown_outcome_and_source(self):
        agent = FakeLearningAgent()
        plan = discover_search_access_paths([source()])
        common = {
            "evidence_ids": ["evidence:official-docs-001"],
            "reviewer_id": "owner-review",
            "recorded_at": "2026-12-25T08:00:00+07:00",
        }
        with self.assertRaises(ValueError):
            record_reviewed_search_access_outcome(
                agent, plan, source_id="unknown", outcome="CONFIRMED_USEFUL", **common
            )
        with self.assertRaises(ValueError):
            record_reviewed_search_access_outcome(
                agent, plan, source_id="provider-a", outcome="AUTO_SUCCESS", **common
            )


if __name__ == "__main__":
    unittest.main()
