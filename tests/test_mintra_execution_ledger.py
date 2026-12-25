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
