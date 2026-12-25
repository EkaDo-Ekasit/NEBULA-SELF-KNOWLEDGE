import os
import sqlite3
import tempfile
import unittest

from src.mintra_execution_ledger import SqliteExecutionLedger


class SqliteExecutionLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp_dir.name, "ledger.sqlite3")
        self.ledger = SqliteExecutionLedger(self.path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_reservation_survives_reopen_and_blocks_replay(self):
        args = dict(action_id="action-1", adapter_id="github",
                    idempotency_key_sha256="b" * 64, request_sha256="a" * 64,
                    recorded_at="2026-12-25T04:00:00+00:00")
        first = self.ledger.reserve(**args)
        self.assertTrue(first["reserved"])
        reopened = SqliteExecutionLedger(self.path)
        duplicate = reopened.reserve(**dict(args, action_id="action-2",
                                             request_sha256="c" * 64))
        self.assertFalse(duplicate["reserved"])
        self.assertEqual(duplicate["matched_event"]["action_id"], "action-1")
        self.assertEqual([e["event_type"] for e in reopened.get_events("action-2")],
                         ["REPLAY_BLOCKED"])

    def test_outcome_requires_reservation_and_events_cannot_be_updated_or_deleted(self):
        with self.assertRaises(ValueError):
            self.ledger.record_outcome(
                action_id="missing", adapter_id="github", request_sha256="a" * 64,
                execution_status="SUCCEEDED", execution_result_sha256=None,
                error_type=None, recorded_at="2026-12-25T04:00:00+00:00")
        self.ledger.reserve(
            action_id="action-3", adapter_id="github",
            idempotency_key_sha256=None, request_sha256="a" * 64,
            recorded_at="2026-12-25T04:00:00+00:00")
        self.ledger.record_outcome(
            action_id="action-3", adapter_id="github", request_sha256="a" * 64,
            execution_status="SUCCEEDED", execution_result_sha256="d" * 64,
            error_type=None, recorded_at="2026-12-25T04:00:01+00:00")
        self.assertEqual([e["event_type"] for e in self.ledger.get_events("action-3")],
                         ["RESERVATION", "EXECUTION_OUTCOME"])
        with sqlite3.connect(self.path) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE mintra_execution_ledger_events SET execution_status='X'")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM mintra_execution_ledger_events")

    def test_action_id_is_unique_even_without_idempotency_key(self):
        args = dict(action_id="action-4", adapter_id="github",
                    idempotency_key_sha256=None, request_sha256="a" * 64,
                    recorded_at="2026-12-25T04:00:00+00:00")
        self.assertTrue(self.ledger.reserve(**args)["reserved"])
        self.assertFalse(self.ledger.reserve(**args)["reserved"])


if __name__ == "__main__":
    unittest.main()


    def test_pending_reservation_is_listed_until_confirmed_reconciliation(self):
        self.ledger.reserve(
            action_id="action-pending", adapter_id="github",
            idempotency_key_sha256=None, request_sha256="a" * 64,
            recorded_at="2026-12-25T04:00:00+00:00")
        pending = self.ledger.list_pending_reconciliation()
        self.assertEqual([item["action_id"] for item in pending], ["action-pending"])
        recorded = self.ledger.record_reconciliation(
            action_id="action-pending", operator_id="operator-1",
            disposition="UNRESOLVED", evidence_reference_sha256="e" * 64,
            recorded_at="2026-12-25T04:01:00+00:00")
        self.assertFalse(recorded["retry_authorized"])
        self.assertEqual(self.ledger.list_pending_reconciliation()[0]["latest_disposition"],
                         "UNRESOLVED")
        self.ledger.record_reconciliation(
            action_id="action-pending", operator_id="operator-1",
            disposition="NO_REMOTE_EFFECT_CONFIRMED",
            evidence_reference_sha256="f" * 64,
            recorded_at="2026-12-25T04:02:00+00:00")
        self.assertEqual(self.ledger.list_pending_reconciliation(), [])

    def test_reconciliation_requires_reservation_and_is_append_only(self):
        with self.assertRaises(ValueError):
            self.ledger.record_reconciliation(
                action_id="missing", operator_id="operator-1",
                disposition="UNRESOLVED", evidence_reference_sha256="e" * 64,
                recorded_at="2026-12-25T04:00:00+00:00")
        self.ledger.reserve(
            action_id="action-reconcile", adapter_id="github",
            idempotency_key_sha256=None, request_sha256="a" * 64,
            recorded_at="2026-12-25T04:00:00+00:00")
        self.ledger.record_reconciliation(
            action_id="action-reconcile", operator_id="operator-1",
            disposition="UNRESOLVED", evidence_reference_sha256="e" * 64,
            recorded_at="2026-12-25T04:01:00+00:00")
        with sqlite3.connect(self.path) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE mintra_execution_reconciliation_events SET disposition='REMOTE_EFFECT_CONFIRMED'")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM mintra_execution_reconciliation_events")


class MintraRecoveryProposalLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp_dir.name, "ledger.sqlite3")
        self.ledger = SqliteExecutionLedger(self.path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _prepared_ledger(self, action_id="recovery-1"):
        self.ledger.reserve(
            action_id=action_id, adapter_id="github",
            idempotency_key_sha256=None, request_sha256="a" * 64,
            recorded_at="2026-12-25T04:00:00+00:00")
        self.ledger.record_reconciliation(
            action_id=action_id, operator_id="operator-1",
            disposition="NO_REMOTE_EFFECT_CONFIRMED",
            evidence_reference_sha256="b" * 64,
            recorded_at="2026-12-25T04:01:00+00:00")

    def test_proposal_requires_matching_reservation_and_latest_no_effect_declaration(self):
        with self.assertRaises(ValueError):
            self.ledger.record_recovery_proposal(
                action_id="missing", request_sha256="a" * 64,
                operator_id="operator-1", evidence_content_sha256="c" * 64,
                evidence_source_uri="https://evidence.example/item/1",
                target_state="NO_REMOTE_EFFECT_OBSERVED",
                evidence_observed_at="2026-12-25T04:02:00+00:00",
                recorded_at="2026-12-25T04:03:00+00:00")
        self._prepared_ledger()
        result = self.ledger.record_recovery_proposal(
            action_id="recovery-1", request_sha256="a" * 64,
            operator_id="operator-1", evidence_content_sha256="c" * 64,
            evidence_source_uri="https://evidence.example/item/1",
            target_state="NO_REMOTE_EFFECT_OBSERVED",
            evidence_observed_at="2026-12-25T04:02:00+00:00",
            recorded_at="2026-12-25T04:03:00+00:00")
        self.assertTrue(result["persisted"])
        self.assertFalse(result["retry_authorized"])
        self.assertFalse(result["execution_enabled"])
        self.assertEqual(len(self.ledger.list_recovery_proposals("recovery-1")), 1)

    def test_proposal_requires_exact_request_digest_and_append_only_storage(self):
        self._prepared_ledger("recovery-2")
        with self.assertRaises(ValueError):
            self.ledger.record_recovery_proposal(
                action_id="recovery-2", request_sha256="d" * 64,
                operator_id="operator-1", evidence_content_sha256="c" * 64,
                evidence_source_uri="https://evidence.example/item/2",
                target_state="NO_REMOTE_EFFECT_OBSERVED",
                evidence_observed_at="2026-12-25T04:02:00+00:00",
                recorded_at="2026-12-25T04:03:00+00:00")
        self.ledger.record_recovery_proposal(
            action_id="recovery-2", request_sha256="a" * 64,
            operator_id="operator-1", evidence_content_sha256="c" * 64,
            evidence_source_uri="https://evidence.example/item/2",
            target_state="NO_REMOTE_EFFECT_OBSERVED",
            evidence_observed_at="2026-12-25T04:02:00+00:00",
            recorded_at="2026-12-25T04:03:00+00:00")
        with sqlite3.connect(self.path) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE mintra_recovery_proposal_events SET target_state='STATE_UNKNOWN'")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM mintra_recovery_proposal_events")
