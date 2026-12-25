"""Tests for MINTRA's append-only belief-memory integration."""
from datetime import datetime, timezone
import tempfile
import unittest
from pathlib import Path

from src.mintra_agent import MINTRAAgent
from src.mintra_belief_circuit import BeliefEvidence
from src.mintra_belief_memory import (
    MintraBeliefMemoryCircuit,
    SqliteBeliefEventLedger,
)


NOW = "2026-12-25T08:00:00+07:00"


class BeliefMemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ledger = SqliteBeliefEventLedger(Path(self.temp.name) / "belief.sqlite")
        self.agent = MINTRAAgent()
        self.circuit = MintraBeliefMemoryCircuit(self.agent, self.ledger)

    def evidence(self, suffix="1", relation="SUPPORTS", source="publisher-a"):
        return BeliefEvidence(
            evidence_id="evidence-" + suffix,
            source_id=source,
            relation=relation,
            evidence_status="SOURCE_VERIFIED",
            summary="Explicitly supplied evidence summary",
            observed_at=NOW,
        )

    def test_assessment_is_persisted_and_chain_valid(self):
        result = self.circuit.assess_and_record(
            "A test proposition", [self.evidence()], recorded_at=NOW
        )
        self.assertTrue(result["persistence"]["persisted"])
        self.assertTrue(self.ledger.verify_chain()["valid"])
        self.assertEqual(self.ledger.verify_chain()["events_checked"], 1)

    def test_reassessment_preserves_previous_assessment(self):
        first = self.circuit.assess_and_record(
            "A test proposition", [self.evidence()], recorded_at=NOW
        )
        second = self.circuit.assess_and_record(
            "A test proposition",
            [self.evidence(), self.evidence("2", source="publisher-b")],
            recorded_at="2026-12-25T08:05:00+07:00",
        )
        self.assertEqual(second["comparison"]["previous_assessment_id"],
                         first["assessment"]["assessment_id"])
        self.assertTrue(second["comparison"]["prior_assessment_preserved"])
        self.assertEqual(second["persistence"]["status"], "APPENDED")

    def test_duplicate_assessment_is_not_written_twice(self):
        first = self.circuit.assess_and_record(
            "A test proposition", [self.evidence()], recorded_at=NOW
        )
        second = self.circuit.assess_and_record(
            "A test proposition", [self.evidence()], recorded_at=NOW
        )
        self.assertTrue(first["persistence"]["persisted"])
        self.assertEqual(second["persistence"]["status"], "DUPLICATE_ASSESSMENT")

    def test_review_is_a_separate_immutable_event(self):
        result = self.circuit.assess_and_record(
            "A test proposition", [self.evidence()], recorded_at=NOW
        )
        review = self.circuit.record_review(
            assessment_id=result["assessment"]["assessment_id"],
            reviewer_id="reviewer-1", decision="NEEDS_MORE_EVIDENCE",
            reviewed_at=NOW, notes="Request independent source",
        )
        self.assertTrue(review["persisted"])
        self.assertFalse(review["assessment_mutated"])
        self.assertTrue(self.ledger.verify_chain()["valid"])
        self.assertEqual(self.ledger.verify_chain()["events_checked"], 2)

    def test_review_requires_existing_assessment(self):
        with self.assertRaises(ValueError):
            self.circuit.record_review(
                assessment_id="missing", reviewer_id="reviewer-1",
                decision="ACCEPT", reviewed_at=NOW,
            )

    def test_invalid_lineage_schema_is_rejected(self):
        with self.assertRaises(ValueError):
            self.circuit.assess_and_record(
                "A test proposition", [self.evidence()], recorded_at=NOW,
                lineage_report={"schema": "wrong", "results": []},
            )

    def test_lineage_hash_match_is_attached_without_authenticating_truth(self):
        report = {
            "schema": "nebula.mintra_evidence_lineage_report/1",
            "report_id": "report-1",
            "results": [{
                "evidence_id": "evidence-1",
                "status": "REGISTERED_CONTENT_HASH_MATCH",
                "observed_sha256": "a" * 64,
            }],
        }
        result = self.circuit.assess_and_record(
            "A test proposition", [self.evidence()], recorded_at=NOW,
            lineage_report=report,
        )
        self.assertEqual(result["assessment"]["hash_matched_evidence_count"], 1)
        self.assertFalse(result["source_truth_authenticated"])

    def test_lineage_mismatch_does_not_become_hash_match(self):
        report = {
            "schema": "nebula.mintra_evidence_lineage_report/1",
            "report_id": "report-2",
            "results": [{
                "evidence_id": "evidence-1",
                "status": "REGISTERED_CONTENT_HASH_MISMATCH",
                "observed_sha256": "b" * 64,
            }],
        }
        result = self.circuit.assess_and_record(
            "A test proposition", [self.evidence()], recorded_at=NOW,
            lineage_report=report,
        )
        self.assertEqual(result["assessment"]["hash_matched_evidence_count"], 0)

    def test_duplicate_lineage_entries_are_rejected(self):
        report = {
            "schema": "nebula.mintra_evidence_lineage_report/1",
            "results": [
                {"evidence_id": "evidence-1", "status": "CONTENT_BYTES_NOT_SUPPLIED"},
                {"evidence_id": "evidence-1", "status": "CONTENT_BYTES_NOT_SUPPLIED"},
            ],
        }
        with self.assertRaises(ValueError):
            self.circuit.assess_and_record(
                "A test proposition", [self.evidence()], recorded_at=NOW,
                lineage_report=report,
            )

    def test_unverified_evidence_stays_unverified(self):
        item = BeliefEvidence(
            evidence_id="evidence-u", source_id="unverified",
            relation="SUPPORTS", evidence_status="SOURCE_UNVERIFIED",
            summary="Unverified claim", observed_at=NOW,
        )
        result = self.circuit.assess_and_record(
            "A test proposition", [item], recorded_at=NOW
        )
        self.assertEqual(result["assessment"]["epistemic_state"], "UNVERIFIED")

    def test_naive_timestamp_is_rejected(self):
        with self.assertRaises(ValueError):
            self.circuit.assess_and_record(
                "A test proposition", [self.evidence()],
                recorded_at="2026-12-25T08:00:00",
            )

    def test_append_only_trigger_blocks_mutation(self):
        result = self.circuit.assess_and_record(
            "A test proposition", [self.evidence()], recorded_at=NOW
        )
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):
            with self.ledger._connect() as db:
                db.execute("DELETE FROM belief_events")
        self.assertTrue(self.ledger.verify_chain()["valid"])


if __name__ == "__main__":
    unittest.main()
