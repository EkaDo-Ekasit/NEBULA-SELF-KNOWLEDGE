import unittest

from src.mintra_intuition import analyze_intuition_signals
from src.mintra_agent import MINTRAAgent


class MintraIntuitionCircuitTests(unittest.TestCase):
    def test_empty_input_is_not_interpreted_as_safe(self):
        result = analyze_intuition_signals([])
        self.assertEqual(result["decision"], "INSUFFICIENT_SIGNAL")
        self.assertFalse(result["autonomous_decision_authorized"])
        self.assertFalse(result["persistent_memory_written"])

    def test_verified_critical_signal_holds_and_escalates(self):
        result = MINTRAAgent.analyze_intuition_signals([{
            "signal_id": "signal-critical-1",
            "category": "ANOMALY",
            "severity": "CRITICAL",
            "evidence_status": "SOURCE_VERIFIED",
            "summary": "A verified critical anomaly requires review.",
            "evidence_ids": ["evidence-1"],
        }])
        self.assertEqual(result["decision"], "HOLD_AND_ESCALATE")
        self.assertTrue(result["owner_review_required"])
        self.assertFalse(result["execution_enabled"])

    def test_unverified_critical_signal_requires_review_but_not_verified_escalation(self):
        result = analyze_intuition_signals([{
            "signal_id": "signal-critical-2",
            "category": "ANOMALY",
            "severity": "CRITICAL",
            "evidence_status": "SOURCE_UNVERIFIED",
            "summary": "Unverified critical signal.",
            "evidence_ids": [],
        }])
        self.assertEqual(result["decision"], "REVIEW_REQUIRED")
        self.assertFalse(result["source_verification_performed"])

    def test_verified_conflict_holds(self):
        result = analyze_intuition_signals([{
            "signal_id": "conflict-1",
            "category": "CONFLICT",
            "severity": "MEDIUM",
            "evidence_status": "SOURCE_VERIFIED",
            "summary": "Two source-backed observations conflict.",
            "evidence_ids": ["e1", "e2"],
        }])
        self.assertEqual(result["decision"], "HOLD_AND_ESCALATE")

    def test_weights_are_explicit_and_not_probability(self):
        observations = [{
            "signal_id": "low-1",
            "category": "CHANGE",
            "severity": "LOW",
            "evidence_status": "SOURCE_VERIFIED",
            "summary": "A low severity change.",
            "evidence_ids": ["e1"],
        }, {
            "signal_id": "low-2",
            "category": "CHANGE",
            "severity": "LOW",
            "evidence_status": "SOURCE_UNVERIFIED",
            "summary": "An unverified low severity change.",
            "evidence_ids": ["e2"],
        }]
        result = analyze_intuition_signals(observations)
        self.assertEqual(result["triage_points"], 1.25)
        self.assertEqual(result["interpretation"],
                         "DETERMINISTIC_EARLY_WARNING_NOT_PROBABILITY_NOT_TRUTH")

    def test_duplicate_ids_and_invalid_categories_are_rejected(self):
        item = {
            "signal_id": "same", "category": "CHANGE", "severity": "LOW",
            "evidence_status": "SOURCE_VERIFIED", "summary": "Signal",
            "evidence_ids": [],
        }
        with self.assertRaises(ValueError):
            analyze_intuition_signals([item, item])
        invalid = dict(item, signal_id="bad", category="MAGIC")
        with self.assertRaises(ValueError):
            analyze_intuition_signals([invalid])

    def test_result_is_deterministic_and_does_not_execute(self):
        item = {
            "signal_id": "stable", "category": "DEPENDENCY", "severity": "MEDIUM",
            "evidence_status": "STATIC_ANALYSIS_ONLY", "summary": "Static dependency change.",
            "evidence_ids": ["registry-1"],
        }
        first = analyze_intuition_signals([item])
        second = analyze_intuition_signals([item])
        self.assertEqual(first["assessment_id"], second["assessment_id"])
        self.assertFalse(first["external_actions_executed"])
        self.assertFalse(first["execution_enabled"])


if __name__ == "__main__":
    unittest.main()
