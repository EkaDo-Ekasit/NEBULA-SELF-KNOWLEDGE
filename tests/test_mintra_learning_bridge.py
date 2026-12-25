import hashlib
import os
import tempfile
import unittest

from src.mintra_agent import MINTRAAgent
from src.mintra_learning import SqliteLearningLedger
from src.mintra_intuition import analyze_intuition_signals
from src.mintra_learning_bridge import (
    validate_intuition_assessment,
    record_reviewed_intuition_outcome,
    run_reviewed_intuition_learning_cycle,
)


class ReviewedIntuitionLearningBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.ledger = SqliteLearningLedger(
            os.path.join(self.temp_dir.name, "learning.sqlite3")
        )
        self.agent = MINTRAAgent(learning_ledger=self.ledger)

    def tearDown(self):
        self.temp_dir.cleanup()

    def assessment(self, index):
        return analyze_intuition_signals([{
            "signal_id": "signal-" + str(index),
            "category": "ANOMALY",
            "severity": "HIGH",
            "evidence_status": "SOURCE_UNVERIFIED",
            "summary": "Reviewed fixture signal",
            "evidence_ids": ["source-evidence-" + str(index)],
        }])

    def test_explicit_feedback_is_recorded_and_chain_verified(self):
        result = record_reviewed_intuition_outcome(
            self.agent, self.assessment(1),
            outcome="CONFIRMED_USEFUL",
            reviewer_id="reviewer-fixture",
            recorded_at="2026-12-25T08:00:00+07:00",
        )
        self.assertEqual(result["feedback"]["status"], "RECORDED")
        self.assertEqual(result["source_evidence_ids_preserved"], ["source-evidence-1"])
        self.assertTrue(self.ledger.verify_chain()["valid"])
        self.assertFalse(result["triage_rules_changed"])

    def test_repeated_reviewed_misses_create_proposal_not_rule_change(self):
        for index in range(3):
            result = run_reviewed_intuition_learning_cycle(
                self.agent, self.assessment(index),
                outcome="MISSED_SIGNAL",
                reviewer_id="reviewer-fixture",
                recorded_at=f"2026-12-25T08:0{index}:00+07:00",
            )
        cycle = result["learning_cycle"]
        self.assertEqual(cycle["proposal_count"], 1)
        self.assertEqual(
            cycle["proposals"][0]["proposal"], "INVESTIGATE_MISSING_PATTERN"
        )
        self.assertFalse(result["learning_applied"])
        self.assertFalse(result["triage_rules_changed"])
        self.assertFalse(result["execution_enabled"])

    def test_signal_ids_are_not_accepted_as_evidence(self):
        assessment = self.assessment(1)
        assessment["signals"][0]["evidence_ids"] = []
        with self.assertRaisesRegex(ValueError, "source evidence IDs"):
            record_reviewed_intuition_outcome(
                self.agent, assessment,
                outcome="CONFIRMED_USEFUL",
                reviewer_id="reviewer-fixture",
                recorded_at="2026-12-25T08:00:00+07:00",
            )
        self.assertEqual(self.ledger.verify_chain()["verified_event_count"], 0)

    def test_assessment_digest_and_signal_consistency_are_verified(self):
        assessment = self.assessment(7)
        self.assertTrue(validate_intuition_assessment(assessment)["valid"])
        tampered = dict(assessment)
        tampered["signals"] = [dict(assessment["signals"][0])]
        tampered["signals"][0]["signal_id"] = "tampered-signal"
        with self.assertRaisesRegex(ValueError, "signal_ids"):
            validate_intuition_assessment(tampered)

    def test_assessment_decision_mismatch_fails_before_ledger_write(self):
        assessment = self.assessment(8)
        assessment["decision"] = "HOLD_AND_ESCALATE"
        with self.assertRaisesRegex(ValueError, "decision"):
            record_reviewed_intuition_outcome(
                self.agent, assessment, outcome="CONFIRMED_USEFUL",
                reviewer_id="reviewer-fixture",
                recorded_at="2026-12-25T08:00:00+07:00",
            )
        self.assertEqual(self.ledger.verify_chain()["verified_event_count"], 0)

    def test_invalid_assessment_schema_fails_closed(self):
        with self.assertRaises(ValueError):
            record_reviewed_intuition_outcome(
                self.agent, {"schema": "unknown"},
                outcome="CONFIRMED_USEFUL",
                reviewer_id="reviewer-fixture",
                recorded_at="2026-12-25T08:00:00+07:00",
            )


if __name__ == "__main__":
    unittest.main()
