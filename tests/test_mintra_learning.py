import os
import sqlite3
import tempfile
import unittest

from src.mintra_learning import SqliteLearningLedger
from src.mintra_agent import MINTRAAgent


class SqliteLearningLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.ledger = SqliteLearningLedger(
            os.path.join(self.temp_dir.name, "learning.sqlite3")
        )
        self.assessment = "a" * 64

    def tearDown(self):
        self.temp_dir.cleanup()

    def record(self, outcome, index):
        return self.ledger.record_feedback(
            pattern_key="repeated-timeout",
            assessment_id=self.assessment,
            outcome=outcome,
            evidence_ids=["evidence-" + str(index)],
            reviewer_id="reviewer-fixture",
            recorded_at="2026-12-25T05:00:00+07:00",
        )

    def test_feedback_is_persisted_and_hash_chain_verifies(self):
        result = self.record("CONFIRMED_USEFUL", 1)
        self.assertEqual(result["status"], "RECORDED")
        self.assertTrue(self.ledger.verify_chain()["valid"])
        self.assertEqual(self.ledger.verify_chain()["verified_event_count"], 1)

    def test_duplicate_feedback_is_idempotent(self):
        first = self.record("FALSE_POSITIVE", 1)
        second = self.record("FALSE_POSITIVE", 1)
        self.assertEqual(first["feedback_id"], second["feedback_id"])
        self.assertEqual(second["status"], "DUPLICATE_IGNORED")
        self.assertEqual(self.ledger.verify_chain()["verified_event_count"], 1)

    def test_repeated_misses_create_proposal_without_rule_change(self):
        for index in range(3):
            self.record("MISSED_SIGNAL", index)
        result = self.ledger.propose_learning()
        self.assertEqual(result["proposal_count"], 1)
        proposal = result["proposals"][0]
        self.assertEqual(proposal["proposal"], "INVESTIGATE_MISSING_PATTERN")
        self.assertFalse(proposal["rule_change_applied"])
        self.assertFalse(result["rule_changes_applied"])

    def test_mixed_feedback_does_not_force_a_proposal(self):
        self.record("CONFIRMED_USEFUL", 1)
        self.record("FALSE_POSITIVE", 2)
        self.record("INCONCLUSIVE", 3)
        self.assertEqual(self.ledger.propose_learning()["proposal_count"], 0)

    def test_ledger_rejects_update_and_delete(self):
        self.record("CONFIRMED_USEFUL", 1)
        with sqlite3.connect(self.ledger.database_path) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE mintra_reviewed_experience_events SET payload_json='{}'")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM mintra_reviewed_experience_events")

    def test_mintra_agent_uses_only_an_explicitly_injected_ledger(self):
        agent = MINTRAAgent(learning_ledger=self.ledger)
        result = agent.record_learning_feedback(
            pattern_key="agent-pattern", assessment_id=self.assessment,
            outcome="CONFIRMED_USEFUL", evidence_ids=["agent-evidence"],
            reviewer_id="reviewer-fixture",
            recorded_at="2026-12-25T05:00:00+07:00",
        )
        self.assertEqual(result["status"], "RECORDED")
        self.assertEqual(agent.propose_learning_from_experience()["experience_count"], 1)

    def test_agent_without_ledger_cannot_claim_learning(self):
        agent = MINTRAAgent()
        with self.assertRaises(RuntimeError):
            agent.propose_learning_from_experience()

    def test_run_287_success_is_recorded_as_ci_validation_not_feedback(self):
        result = self.ledger.record_ci_validation(
            run_id=51706513860,
            run_number=287,
            repository="EkaDo-Ekasit/NEBULA-SELF-KNOWLEDGE",
            commit_sha="98da234134f94ea064132fb76802bcfdf8422145",
            workflow_name="NEBULA Self-Knowledge CI",
            conclusion="success",
            job_name="unit-tests",
            job_conclusion="success",
            run_url="https://github.com/EkaDo-Ekasit/NEBULA-SELF-KNOWLEDGE/actions/runs/51706513860",
            observed_at="2026-12-25T02:04:53+00:00",
        )
        self.assertEqual(result["status"], "RECORDED")
        self.assertEqual(result["event_type"], "CI_VALIDATION")
        history = self.ledger.review_ci_validation_history()
        self.assertEqual(history["validation_count"], 1)
        self.assertEqual(history["events"][0]["run_number"], 287)
        self.assertTrue(history["ledger_chain_valid"])
        cycle = self.ledger.propose_learning()
        self.assertEqual(cycle["ci_validation_count"], 1)
        self.assertEqual(cycle["experience_count"], 0)
        self.assertEqual(cycle["proposal_count"], 0)

    def test_ci_validation_is_idempotent_and_part_of_append_only_chain(self):
        args = dict(
            run_id=51706513860, run_number=287,
            repository="EkaDo-Ekasit/NEBULA-SELF-KNOWLEDGE",
            commit_sha="98da234134f94ea064132fb76802bcfdf8422145",
            workflow_name="NEBULA Self-Knowledge CI",
            conclusion="success", job_name="unit-tests",
            job_conclusion="success",
            run_url="https://github.com/EkaDo-Ekasit/NEBULA-SELF-KNOWLEDGE/actions/runs/51706513860",
            observed_at="2026-12-25T02:04:53+00:00",
        )
        first = self.ledger.record_ci_validation(**args)
        second = self.ledger.record_ci_validation(**args)
        self.assertEqual(first["feedback_id"], second["feedback_id"])
        self.assertEqual(second["status"], "DUPLICATE_IGNORED")
        self.assertEqual(self.ledger.verify_chain()["verified_event_count"], 1)

    def test_agent_exposes_ci_validation_learning_circuit(self):
        agent = MINTRAAgent(learning_ledger=self.ledger)
        recorded = agent.record_ci_validation(
            run_id=51706513860, run_number=287,
            repository="EkaDo-Ekasit/NEBULA-SELF-KNOWLEDGE",
            commit_sha="98da234134f94ea064132fb76802bcfdf8422145",
            workflow_name="NEBULA Self-Knowledge CI",
            conclusion="success", job_name="unit-tests",
            job_conclusion="success",
            run_url="https://github.com/EkaDo-Ekasit/NEBULA-SELF-KNOWLEDGE/actions/runs/51706513860",
            observed_at="2026-12-25T02:04:53+00:00",
        )
        self.assertEqual(recorded["event_type"], "CI_VALIDATION")
        self.assertEqual(agent.review_ci_validation_history()["validation_count"], 1)

    def test_invalid_feedback_is_rejected(self):
        with self.assertRaises(ValueError):
            self.ledger.record_feedback(
                pattern_key="x", assessment_id="not-a-digest",
                outcome="CONFIRMED_USEFUL", evidence_ids=["e1"],
                reviewer_id="r", recorded_at="2026-12-25T05:00:00+07:00",
            )


if __name__ == "__main__":
    unittest.main()
