"""Tests for MINTRA's deterministic self-reflection circuit."""
import unittest

from src.mintra_agent import MINTRAAgent
from src.mintra_belief_circuit import assess_belief, BeliefEvidence
from src.mintra_self_reflection import MintraSelfReflectionCircuit


NOW = "2026-12-25T08:00:00+07:00"


def make_assessment(state="TENTATIVE", extra=False):
    evidence = [BeliefEvidence(
        evidence_id="ev-1", source_id="source-a", relation="SUPPORTS",
        evidence_status="SOURCE_VERIFIED", summary="Evidence A", observed_at=NOW,
    )]
    if extra:
        evidence.append(BeliefEvidence(
            evidence_id="ev-2", source_id="source-b", relation="SUPPORTS",
            evidence_status="SOURCE_VERIFIED", summary="Evidence B", observed_at=NOW,
        ))
    result = assess_belief("A bounded test proposition", evidence).to_dict()
    if state == "CONTESTED":
        evidence.append(BeliefEvidence(
            evidence_id="ev-r", source_id="source-c", relation="REFUTES",
            evidence_status="SOURCE_VERIFIED", summary="Refuting evidence", observed_at=NOW,
        ))
        result = assess_belief("A bounded test proposition", evidence).to_dict()
    return result


class MintraSelfReflectionTests(unittest.TestCase):
    def setUp(self):
        self.agent = MINTRAAgent()
        self.circuit = MintraSelfReflectionCircuit(self.agent)

    def test_tentative_assessment_produces_evidence_gap(self):
        result = self.circuit.reflect(make_assessment(), reflected_at=NOW)
        self.assertIn("SUPPORT_EXISTS_BUT_SOURCE_THRESHOLD_NOT_MET", result["findings"])
        self.assertTrue(result["owner_review_required"])

    def test_supported_assessment_checks_declared_source_count(self):
        result = self.circuit.reflect(
            make_assessment("SUPPORTED", extra=True), reflected_at=NOW
        )
        self.assertIn("SUPPORT_THRESHOLD_REPORTED_AS_MET", result["findings"])

    def test_contested_assessment_requests_conflict_review(self):
        result = self.circuit.reflect(
            make_assessment("CONTESTED"), reflected_at=NOW
        )
        self.assertIn("VERIFIED_SUPPORT_AND_REFUTATION_PRESENT", result["findings"])

    def test_change_summary_is_bound_to_same_assessment(self):
        previous = make_assessment()
        current = make_assessment("SUPPORTED", extra=True)
        from src.mintra_belief_circuit import compare_belief_assessments
        comparison = compare_belief_assessments(previous, current)
        result = self.circuit.reflect(
            current, previous_assessment=previous,
            comparison=comparison, reflected_at=NOW,
        )
        self.assertTrue(result["change_summary"]["state_changed"])
        self.assertFalse(result["prior_assessment_mutated"])

    def test_reviewer_feedback_is_only_a_review_signal(self):
        assessment = make_assessment()
        result = self.circuit.reflect(
            assessment, reflected_at=NOW,
            reviewer_decisions=[{
                "assessment_id": assessment["assessment_id"],
                "reviewer_id": "reviewer-1",
                "decision": "NEEDS_MORE_EVIDENCE",
                "reviewed_at": NOW,
                "notes": "Need a separate source",
            }],
        )
        self.assertIn("REVIEWER_REQUESTED_MORE_EVIDENCE", result["findings"])
        self.assertFalse(result["reviewer_identity_authenticated"])
        self.assertFalse(result["automatic_learning_performed"])

    def test_wrong_assessment_in_comparison_is_rejected(self):
        assessment = make_assessment()
        with self.assertRaises(ValueError):
            self.circuit.reflect(
                assessment, reflected_at=NOW,
                comparison={"schema": "nebula.mintra_belief_change/1",
                            "current_assessment_id": "wrong"},
            )

    def test_reviewer_for_another_assessment_is_rejected(self):
        assessment = make_assessment()
        with self.assertRaises(ValueError):
            self.circuit.reflect(
                assessment, reflected_at=NOW,
                reviewer_decisions=[{
                    "assessment_id": "wrong", "reviewer_id": "reviewer-1",
                    "decision": "ACCEPT", "reviewed_at": NOW,
                }],
            )

    def test_naive_reflection_timestamp_is_rejected(self):
        with self.assertRaises(ValueError):
            self.circuit.reflect(make_assessment(), reflected_at="2026-12-25T08:00:00")

    def test_invalid_assessment_schema_is_rejected(self):
        with self.assertRaises(ValueError):
            self.circuit.reflect({"schema": "wrong"}, reflected_at=NOW)

    def test_reflection_is_deterministic_for_same_inputs(self):
        assessment = make_assessment()
        first = self.circuit.reflect(assessment, reflected_at=NOW)
        second = self.circuit.reflect(assessment, reflected_at=NOW)
        self.assertEqual(first["reflection_id"], second["reflection_id"])

    def test_no_persistence_or_external_action_is_claimed(self):
        result = self.circuit.reflect(make_assessment(), reflected_at=NOW)
        self.assertFalse(result["persistent_reflection_written"])
        self.assertFalse(result["external_actions_executed"])


if __name__ == "__main__":
    unittest.main()
