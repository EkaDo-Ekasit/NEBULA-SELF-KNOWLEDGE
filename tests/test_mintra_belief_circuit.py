import unittest

from src.mintra_belief_circuit import (
    BeliefEvidence,
    assess_belief,
    compare_belief_assessments,
)


def ev(evidence_id, source_id, relation="SUPPORTS", status="SOURCE_VERIFIED",
       observed_at="2026-12-25T08:00:00+07:00", **kwargs):
    return BeliefEvidence(
        evidence_id=evidence_id,
        source_id=source_id,
        relation=relation,
        evidence_status=status,
        summary="A supplied evidence summary.",
        observed_at=observed_at,
        **kwargs,
    )


class MintraBeliefCircuitTests(unittest.TestCase):
    def test_no_evidence_is_insufficient(self):
        result = assess_belief("Claim A", [])
        self.assertEqual(result.epistemic_state, "INSUFFICIENT_EVIDENCE")
        self.assertIsNone(result.calibrated_probability)

    def test_one_verified_source_is_tentative(self):
        result = assess_belief("Claim A", [ev("e1", "publisher-a")])
        self.assertEqual(result.epistemic_state, "TENTATIVE")

    def test_two_declared_distinct_verified_sources_support_claim(self):
        result = assess_belief("Claim A", [
            ev("e1", "publisher-a"), ev("e2", "publisher-b")
        ])
        self.assertEqual(result.epistemic_state, "SUPPORTED")
        self.assertFalse(result.source_truth_authenticated)

    def test_verified_support_and_refutation_are_contested(self):
        result = assess_belief("Claim A", [
            ev("e1", "publisher-a"),
            ev("e2", "publisher-b", relation="REFUTES"),
        ])
        self.assertEqual(result.epistemic_state, "CONTESTED")
        self.assertTrue(result.contradictions_present)

    def test_refuting_evidence_without_support_is_refuted(self):
        result = assess_belief("Claim A", [
            ev("e1", "publisher-a", relation="REFUTES")
        ])
        self.assertEqual(result.epistemic_state, "REFUTED")

    def test_unverified_and_synthetic_data_do_not_establish_support(self):
        result = assess_belief("Claim A", [
            ev("e1", "source-a", status="SOURCE_UNVERIFIED"),
            ev("e2", "fixture", status="SYNTHETIC_FIXTURE"),
        ])
        self.assertEqual(result.epistemic_state, "UNVERIFIED")
        self.assertEqual(result.verified_evidence_count, 0)

    def test_duplicate_evidence_reference_is_rejected(self):
        with self.assertRaises(ValueError):
            assess_belief("Claim A", [ev("same", "a"), ev("same", "b")])

    def test_timezone_is_required(self):
        with self.assertRaises(ValueError):
            ev("e1", "a", observed_at="2026-12-25T08:00:00")

    def test_hash_match_is_not_treated_as_truth_authentication(self):
        result = assess_belief("Claim A", [
            ev("e1", "a", lineage_status="REGISTERED_CONTENT_HASH_MATCH",
               content_sha256="a" * 64)
        ])
        self.assertEqual(result.hash_matched_evidence_count, 1)
        self.assertFalse(result.source_truth_authenticated)
        self.assertEqual(result.epistemic_state, "TENTATIVE")

    def test_reassessment_preserves_prior_assessment_and_tracks_new_evidence(self):
        old = assess_belief("Claim A", [ev("e1", "a")])
        new = assess_belief("Claim A", [ev("e1", "a"), ev("e2", "b")])
        change = compare_belief_assessments(old, new)
        self.assertEqual(change["previous_state"], "TENTATIVE")
        self.assertEqual(change["current_state"], "SUPPORTED")
        self.assertTrue(change["prior_assessment_preserved"])
        self.assertEqual(change["new_evidence_ids"], ["e2"])

    def test_comparison_rejects_different_propositions(self):
        old = assess_belief("Claim A", [])
        new = assess_belief("Claim B", [])
        with self.assertRaises(ValueError):
            compare_belief_assessments(old, new)


if __name__ == "__main__":
    unittest.main()
