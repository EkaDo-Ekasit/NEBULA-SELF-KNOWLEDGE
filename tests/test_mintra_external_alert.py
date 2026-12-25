import unittest

from src.mintra_external_alert import (
    EVENT_SCHEMA,
    dispatch_external_alert,
    prepare_external_alert,
)


def event(**overrides):
    value = {
        "schema": EVENT_SCHEMA,
        "event_id": "event-001",
        "event_type": "EVIDENCE_LINEAGE_CHANGED",
        "source_component": "mintra_evidence_lineage",
        "severity": "HIGH",
        "summary": "Evidence bytes differ from the registered digest.",
        "occurred_at": "2026-12-25T08:00:00+07:00",
        "data_classification": "PUBLIC",
        "evidence_ids": ["private-evidence-reference"],
        "raw_evidence": "must never leave MINTRA",
    }
    value.update(overrides)
    return value


class MintraExternalAlertTests(unittest.TestCase):
    def test_delivery_is_blocked_by_default(self):
        alert = prepare_external_alert(event(), destination_id="ops-webhook")
        self.assertEqual(alert["status"], "BLOCKED")
        self.assertIn("DELIVERY_DISABLED", alert["block_reasons"])
        result = dispatch_external_alert(alert, transport=lambda payload: "sent")
        self.assertFalse(result["transport_invoked"])

    def test_non_allowlisted_destination_is_blocked(self):
        alert = prepare_external_alert(
            event(), destination_id="unknown",
            allowed_destinations=["ops-webhook"],
            delivery_enabled=True, owner_approved=True,
        )
        self.assertEqual(alert["status"], "BLOCKED")
        self.assertIn("DESTINATION_NOT_ALLOWLISTED", alert["block_reasons"])

    def test_non_public_data_is_blocked(self):
        alert = prepare_external_alert(
            event(data_classification="CONFIDENTIAL"),
            destination_id="ops-webhook",
            allowed_destinations=["ops-webhook"],
            delivery_enabled=True, owner_approved=True,
        )
        self.assertEqual(alert["status"], "BLOCKED")
        self.assertIn("NON_PUBLIC_DATA_CLASSIFICATION", alert["block_reasons"])

    def test_ready_alert_contains_only_allowlisted_minimal_fields(self):
        alert = prepare_external_alert(
            event(), destination_id="ops-webhook",
            allowed_destinations=["ops-webhook"],
            delivery_enabled=True, owner_approved=True,
        )
        self.assertEqual(alert["status"], "READY")
        self.assertNotIn("evidence_ids", alert)
        self.assertNotIn("raw_evidence", alert)
        self.assertFalse(alert["credentials_included"])
        self.assertFalse(alert["network_request_performed"])

    def test_dispatch_invokes_only_injected_transport(self):
        alert = prepare_external_alert(
            event(), destination_id="ops-webhook",
            allowed_destinations=["ops-webhook"],
            delivery_enabled=True, owner_approved=True,
        )
        received = []
        result = dispatch_external_alert(
            alert, transport=lambda payload: received.append(payload["alert_id"]) or {"id": "receipt-1"}
        )
        self.assertEqual(result["status"], "DELIVERED")
        self.assertEqual(received, [alert["alert_id"]])
        self.assertTrue(result["external_action_executed"])

    def test_transport_failure_is_reported_without_claiming_delivery(self):
        alert = prepare_external_alert(
            event(), destination_id="ops-webhook",
            allowed_destinations=["ops-webhook"],
            delivery_enabled=True, owner_approved=True,
        )
        def fail(_payload):
            raise TimeoutError("fixture timeout")
        result = dispatch_external_alert(alert, transport=fail)
        self.assertEqual(result["status"], "FAILED")
        self.assertFalse(result["external_action_executed"])

    def test_alert_identity_is_deterministic(self):
        first = prepare_external_alert(
            event(), destination_id="ops-webhook",
            allowed_destinations=["ops-webhook"],
            delivery_enabled=True, owner_approved=True,
        )
        second = prepare_external_alert(
            event(), destination_id="ops-webhook",
            allowed_destinations=["ops-webhook"],
            delivery_enabled=True, owner_approved=True,
        )
        self.assertEqual(first["alert_id"], second["alert_id"])
        self.assertEqual(first["idempotency_key"], second["idempotency_key"])

    def test_invalid_event_and_timezone_fail_closed(self):
        with self.assertRaises(ValueError):
            prepare_external_alert({"schema": "unknown"}, destination_id="ops-webhook")
        with self.assertRaisesRegex(ValueError, "timezone"):
            prepare_external_alert(
                event(occurred_at="2026-12-25T08:00:00"),
                destination_id="ops-webhook",
            )


if __name__ == "__main__":
    unittest.main()
