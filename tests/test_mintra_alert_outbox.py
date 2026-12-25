import os
import sqlite3
import tempfile
import unittest

from src.mintra_external_alert import EVENT_SCHEMA, prepare_external_alert
from src.mintra_alert_outbox import SqliteAlertOutbox


def ready_alert():
    event = {
        "schema": EVENT_SCHEMA,
        "event_id": "evt-100",
        "event_type": "EVIDENCE_LINEAGE_CHANGED",
        "source_component": "mintra_evidence_lineage",
        "severity": "HIGH",
        "summary": "Registered evidence digest changed.",
        "occurred_at": "2026-12-25T08:00:00+07:00",
        "data_classification": "PUBLIC",
    }
    return prepare_external_alert(
        event, destination_id="ops",
        allowed_destinations=["ops"], delivery_enabled=True,
        owner_approved=True,
    )


class MintraAlertOutboxTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp.name, "outbox.sqlite3")
        self.outbox = SqliteAlertOutbox(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_enqueue_persists_minimized_payload_and_survives_reopen(self):
        alert = ready_alert()
        result = self.outbox.enqueue(alert, recorded_at="2026-12-25T01:00:00+00:00")
        self.assertTrue(result["enqueued"])
        reopened = SqliteAlertOutbox(self.path)
        self.assertEqual(reopened.get_status(alert["alert_id"])["status"], "QUEUED")
        payload = reopened.get_payload(alert["alert_id"])["payload"]
        self.assertNotIn("evidence_ids", payload)
        self.assertNotIn("raw_evidence", payload)

    def test_duplicate_enqueue_is_idempotent(self):
        alert = ready_alert()
        first = self.outbox.enqueue(alert, recorded_at="2026-12-25T01:00:00+00:00")
        second = self.outbox.enqueue(alert, recorded_at="2026-12-25T01:01:00+00:00")
        self.assertTrue(first["enqueued"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(len(self.outbox.get_events(alert["alert_id"])), 1)

    def test_blocked_or_non_public_alert_is_rejected(self):
        alert = prepare_external_alert(
            {"schema": EVENT_SCHEMA, "event_id": "evt-2",
             "event_type": "X", "source_component": "mintra",
             "severity": "LOW", "summary": "internal",
             "occurred_at": "2026-12-25T08:00:00+07:00",
             "data_classification": "INTERNAL"},
            destination_id="ops", allowed_destinations=["ops"],
            delivery_enabled=True, owner_approved=True,
        )
        with self.assertRaises(ValueError):
            self.outbox.enqueue(alert, recorded_at="2026-12-25T01:00:00+00:00")

    def test_dispatch_reservation_and_terminal_outcome_are_single_use(self):
        alert = ready_alert()
        self.outbox.enqueue(alert, recorded_at="2026-12-25T01:00:00+00:00")
        reserved = self.outbox.reserve_dispatch(
            alert_id=alert["alert_id"], recorded_at="2026-12-25T01:01:00+00:00")
        self.assertTrue(reserved["reserved"])
        duplicate = self.outbox.reserve_dispatch(
            alert_id=alert["alert_id"], recorded_at="2026-12-25T01:02:00+00:00")
        self.assertFalse(duplicate["reserved"])
        self.outbox.record_delivery_outcome(
            alert_id=alert["alert_id"], outcome="DELIVERED",
            recorded_at="2026-12-25T01:03:00+00:00", receipt_sha256="a" * 64)
        self.assertEqual(self.outbox.get_status(alert["alert_id"])["status"], "DELIVERED")
        self.assertFalse(self.outbox.reserve_dispatch(
            alert_id=alert["alert_id"], recorded_at="2026-12-25T01:04:00+00:00")["reserved"])

    def test_outcome_requires_reserved_dispatch_and_is_terminal(self):
        alert = ready_alert()
        self.outbox.enqueue(alert, recorded_at="2026-12-25T01:00:00+00:00")
        with self.assertRaises(ValueError):
            self.outbox.record_delivery_outcome(
                alert_id=alert["alert_id"], outcome="DELIVERED",
                recorded_at="2026-12-25T01:01:00+00:00", receipt_sha256="a" * 64)
        self.outbox.reserve_dispatch(
            alert_id=alert["alert_id"], recorded_at="2026-12-25T01:01:00+00:00")
        with self.assertRaises(ValueError):
            self.outbox.record_delivery_outcome(
                alert_id=alert["alert_id"], outcome="FAILED",
                recorded_at="2026-12-25T01:02:00+00:00", error_type="TimeoutError")
        self.outbox.record_delivery_outcome(
            alert_id=alert["alert_id"], outcome="FAILED",
            recorded_at="2026-12-25T01:02:00+00:00", error_type="TimeoutError")
        self.assertEqual(self.outbox.get_status(alert["alert_id"])["status"], "FAILED")

    def test_events_and_payload_cannot_be_updated_or_deleted(self):
        alert = ready_alert()
        self.outbox.enqueue(alert, recorded_at="2026-12-25T01:00:00+00:00")
        with sqlite3.connect(self.path) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE mintra_alert_outbox SET destination_id='other'")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM mintra_alert_outbox")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE mintra_alert_outbox_events SET event_type='FAILED'")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM mintra_alert_outbox_events")

    def test_invalid_identity_and_timezone_are_rejected(self):
        alert = ready_alert()
        alert["alert_id"] = "0" * 64
        with self.assertRaises(ValueError):
            self.outbox.enqueue(alert, recorded_at="2026-12-25T01:00:00+00:00")
        with self.assertRaisesRegex(ValueError, "timezone"):
            self.outbox.enqueue(ready_alert(), recorded_at="2026-12-25T01:00:00")


if __name__ == "__main__":
    unittest.main()
