import unittest

from src.mintra_agent import (
    EVIDENCE_STATUSES,
    MINTRAAgent,
    MINTRA_IDENTITY,
    EvidenceItem,
    MintraRequest,
    identity_manifest,
)


class FakeProvider:
    def __init__(self, answer="Test response"):
        self.answer = answer
        self.calls = []

    def generate(self, *, system_prompt, user_message, evidence):
        self.calls.append({
            "system_prompt": system_prompt,
            "user_message": user_message,
            "evidence": evidence,
        })
        return self.answer


class MintraAgentTests(unittest.TestCase):
    def test_identity_declares_equal_gp_partnership(self):
        self.assertEqual(MINTRA_IDENTITY["name"], "MINTRA")
        self.assertIn("Equal", MINTRA_IDENTITY["relationship"])
        self.assertEqual(identity_manifest()["operating_mode"], "PUBLIC_READ_ONLY")

    def test_no_provider_means_no_fabricated_answer(self):
        result = MINTRAAgent().process(MintraRequest("Analyze this"))
        self.assertEqual(result.status, "MODEL_NOT_CONFIGURED")
        self.assertIsNone(result.answer)
        self.assertEqual(result.execution_status, "NO_EXTERNAL_ACTION_EXECUTED")

    def test_evidence_is_preserved_with_status(self):
        evidence = EvidenceItem(
            evidence_id="source-001",
            status="SOURCE_VERIFIED",
            summary="Observed local source bytes",
        )
        result = MINTRAAgent().process(MintraRequest("Review", (evidence,)))
        self.assertEqual(result.evidence_summary[0]["evidence_id"], "source-001")
        self.assertEqual(result.evidence_summary[0]["status"], "SOURCE_VERIFIED")

    def test_rejects_unknown_evidence_status(self):
        with self.assertRaises(ValueError):
            EvidenceItem("e-1", "INVENTED_STATUS", "Not allowed")

    def test_provider_is_explicitly_injected(self):
        provider = FakeProvider("Evidence-aware result")
        result = MINTRAAgent(provider).process(MintraRequest("Analyze"))
        self.assertEqual(result.answer, "Evidence-aware result")
        self.assertEqual(result.status, "MODEL_OUTPUT_REQUIRES_EVIDENCE_REVIEW")
        self.assertEqual(len(provider.calls), 1)
        self.assertIn("MINTRA", provider.calls[0]["system_prompt"])

    def test_requested_action_is_never_executed(self):
        provider = FakeProvider()
        result = MINTRAAgent(provider).process(
            MintraRequest("Create a deployment", requested_action="DEPLOY")
        )
        self.assertEqual(
            result.execution_status,
            "ACTION_NOT_EXECUTED_OWNER_APPROVAL_REQUIRED",
        )

    def test_empty_message_is_rejected(self):
        with self.assertRaises(ValueError):
            MintraRequest("   ")

    def test_evidence_status_registry_is_nonempty(self):
        self.assertIn("NOT_AVAILABLE", EVIDENCE_STATUSES)
        self.assertIn("SYNTHETIC_FIXTURE", EVIDENCE_STATUSES)


if __name__ == "__main__":
    unittest.main()
