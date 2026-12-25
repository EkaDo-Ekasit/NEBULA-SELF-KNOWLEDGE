"""Owner-gated external alert preparation and adapter dispatch for MINTRA.

This module creates bounded notification envelopes. It performs no network I/O
unless an explicitly injected transport is called after all delivery gates pass.
Destinations are logical allowlisted IDs; URLs and credentials are host-managed.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any, Callable, Iterable


EVENT_SCHEMA = "nebula.mintra_alert_event/1"
ALERT_SCHEMA = "nebula.mintra_external_alert/1"
SEVERITIES = {"INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"}
CLASSIFICATIONS = {"PUBLIC", "INTERNAL", "CONFIDENTIAL", "RESTRICTED"}


def _canonical(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _sha256(value: dict) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _timestamp(value: Any, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(name + " must be an ISO-8601 timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(name + " must include a timezone offset")


def _nonempty(value: Any, name: str, limit: int = 256) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(name + " must be a non-empty bounded string")
    return value.strip()


def prepare_external_alert(
    event: dict,
    *,
    destination_id: str,
    allowed_destinations: Iterable[str] = (),
    delivery_enabled: bool = False,
    owner_approved: bool = False,
) -> dict:
    """Build a deterministic, data-minimized alert; never performs delivery.

    Event fields are explicit and allowlisted. Non-PUBLIC classifications are
    blocked from external delivery. Evidence identifiers are deliberately
    omitted from the outbound envelope.
    """
    if not isinstance(event, dict):
        raise ValueError("event must be an object")
    if event.get("schema") != EVENT_SCHEMA:
        raise ValueError("unsupported MINTRA alert event schema")

    event_id = _nonempty(event.get("event_id"), "event_id", 128)
    event_type = _nonempty(event.get("event_type"), "event_type", 128)
    component = _nonempty(event.get("source_component"), "source_component", 128)
    severity = event.get("severity")
    if severity not in SEVERITIES:
        raise ValueError("unsupported alert severity")
    summary = _nonempty(event.get("summary"), "summary", 500)
    occurred_at = event.get("occurred_at")
    _timestamp(occurred_at, "occurred_at")
    classification = event.get("data_classification")
    if classification not in CLASSIFICATIONS:
        raise ValueError("unsupported data classification")

    destination = _nonempty(destination_id, "destination_id", 128)
    allowed = set(allowed_destinations)
    if any(not isinstance(item, str) or not item.strip() for item in allowed):
        raise ValueError("allowed_destinations must contain non-empty strings")

    identity = {
        "schema": ALERT_SCHEMA,
        "event_id": event_id,
        "event_type": event_type,
        "source_component": component,
        "severity": severity,
        "summary": summary,
        "occurred_at": occurred_at,
        "data_classification": classification,
        "destination_id": destination,
    }
    alert_id = _sha256(identity)
    reasons = []
    if classification != "PUBLIC":
        reasons.append("NON_PUBLIC_DATA_CLASSIFICATION")
    if destination not in allowed:
        reasons.append("DESTINATION_NOT_ALLOWLISTED")
    if not delivery_enabled:
        reasons.append("DELIVERY_DISABLED")
    if not owner_approved:
        reasons.append("OWNER_APPROVAL_REQUIRED")

    ready = not reasons
    return {
        **identity,
        "alert_id": alert_id,
        "idempotency_key": alert_id,
        "status": "READY" if ready else "BLOCKED",
        "block_reasons": reasons,
        "delivery_enabled": bool(delivery_enabled),
        "owner_approved": bool(owner_approved),
        "destination_allowlisted": destination in allowed,
        "outbound_payload_minimized": True,
        "evidence_ids_included": False,
        "raw_evidence_included": False,
        "credentials_included": False,
        "network_request_performed": False,
        "external_action_executed": False,
        "append_only_persistence_required": True,
        "limitations": [
            "A READY alert is only a prepared envelope; it has not been delivered.",
            "Destination IDs must be mapped to authenticated adapters by the host application.",
            "Owner approval flags are caller assertions and require a trusted host authorization boundary in production.",
            "PUBLIC classification and summary content must be reviewed by the caller; this module cannot detect secrets or personal data.",
            "The alert is returned in memory; durable append-only event/outbox storage is not implemented here.",
        ],
    }


def dispatch_external_alert(
    alert: dict,
    *,
    transport: Callable[[dict], Any] | None = None,
) -> dict:
    """Call only an explicitly injected destination adapter for a READY alert."""
    if not isinstance(alert, dict) or alert.get("schema") != ALERT_SCHEMA:
        raise ValueError("alert must be a prepared MINTRA external alert")
    if alert.get("status") != "READY":
        return {
            "alert_id": alert.get("alert_id"),
            "status": "BLOCKED",
            "transport_invoked": False,
            "external_action_executed": False,
            "reason": "ALERT_DELIVERY_GATES_NOT_SATISFIED",
        }
    if not callable(transport):
        return {
            "alert_id": alert.get("alert_id"),
            "status": "READY",
            "transport_invoked": False,
            "external_action_executed": False,
            "reason": "NO_AUTHORIZED_TRANSPORT_ADAPTER_CONFIGURED",
        }

    # The adapter owns authentication, destination mapping, timeout and retry policy.
    try:
        receipt = transport(dict(alert))
    except Exception as exc:
        return {
            "alert_id": alert["alert_id"],
            "status": "FAILED",
            "transport_invoked": True,
            "external_action_executed": False,
            "error_type": type(exc).__name__,
            "receipt": None,
        }
    return {
        "alert_id": alert["alert_id"],
        "status": "DELIVERED",
        "transport_invoked": True,
        "external_action_executed": True,
        "receipt": receipt,
    }
