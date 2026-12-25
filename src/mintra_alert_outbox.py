"""Durable append-only SQLite outbox for prepared MINTRA external alerts.

The outbox stores only the minimized public alert envelope. It never performs
network I/O, retries delivery, or interprets a queued alert as authorization.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime


ALERT_SCHEMA = "nebula.mintra_external_alert/1"
OUTBOX_SCHEMA = "nebula.mintra_alert_outbox_event/1"
ALLOWED_TRANSITIONS = {
    "QUEUED": {"DISPATCH_STARTED"},
    "DISPATCH_STARTED": {"DELIVERED", "FAILED"},
}


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _digest(value):
    raw = value if isinstance(value, bytes) else _canonical(value).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _timestamp(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(name + " must be an ISO-8601 timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(name + " must include a timezone offset")


def _text(value, name, limit=256):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(name + " must be a non-empty bounded string")
    return value.strip()


class SqliteAlertOutbox:
    """Append-only alert queue; dispatch is reserved and recorded separately."""

    def __init__(self, database_path, timeout_seconds=10.0):
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty path")
        if not isinstance(timeout_seconds, (int, float)) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self.database_path = database_path
        self.timeout_seconds = float(timeout_seconds)
        self.initialize()

    def _connect(self):
        db = sqlite3.connect(
            self.database_path, timeout=self.timeout_seconds,
            isolation_level=None,
        )
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout = %d" % int(self.timeout_seconds * 1000))
        return db

    @contextmanager
    def _connection(self):
        db = self._connect()
        try:
            yield db
        finally:
            db.close()

    def initialize(self):
        with self._connection() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS mintra_alert_outbox (
                    alert_id TEXT PRIMARY KEY,
                    destination_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    queued_at TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS mintra_alert_outbox_events (
                    event_id TEXT PRIMARY KEY,
                    alert_id TEXT NOT NULL,
                    event_type TEXT NOT NULL CHECK(event_type IN
                        ('QUEUED','DISPATCH_STARTED','DELIVERED','FAILED')),
                    recorded_at TEXT NOT NULL,
                    receipt_sha256 TEXT,
                    error_type TEXT,
                    FOREIGN KEY(alert_id) REFERENCES mintra_alert_outbox(alert_id)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS mintra_alert_outbox_events_by_alert
                ON mintra_alert_outbox_events(alert_id, recorded_at, event_id)
            """)
            for table, stem in (
                ("mintra_alert_outbox", "alert"),
                ("mintra_alert_outbox_events", "event"),
            ):
                db.execute(f"""
                    CREATE TRIGGER IF NOT EXISTS mintra_alert_outbox_{stem}_no_update
                    BEFORE UPDATE ON {table}
                    BEGIN SELECT RAISE(ABORT,'MINTRA alert outbox is append-only'); END
                """)
                db.execute(f"""
                    CREATE TRIGGER IF NOT EXISTS mintra_alert_outbox_{stem}_no_delete
                    BEFORE DELETE ON {table}
                    BEGIN SELECT RAISE(ABORT,'MINTRA alert outbox is append-only'); END
                """)

    @staticmethod
    def _validated_payload(alert):
        if not isinstance(alert, dict) or alert.get("schema") != ALERT_SCHEMA:
            raise ValueError("alert must use the MINTRA external alert schema")
        if alert.get("status") != "READY":
            raise ValueError("only READY alerts may enter the outbox")
        if alert.get("data_classification") != "PUBLIC":
            raise ValueError("only PUBLIC alerts may enter the external outbox")
        if alert.get("delivery_enabled") is not True or alert.get("owner_approved") is not True:
            raise ValueError("delivery and owner approval gates must be true")
        if alert.get("destination_allowlisted") is not True:
            raise ValueError("destination must be allowlisted")
        fields = (
            "schema", "event_id", "event_type", "source_component", "severity",
            "summary", "occurred_at", "data_classification", "destination_id",
        )
        payload = {key: alert.get(key) for key in fields}
        for key in fields:
            _text(payload[key], key, 500)
        _timestamp(payload["occurred_at"], "occurred_at")
        expected_id = _digest(payload)
        if alert.get("alert_id") != expected_id or alert.get("idempotency_key") != expected_id:
            raise ValueError("alert identity or idempotency key does not match canonical payload")
        return expected_id, payload

    def enqueue(self, alert, *, recorded_at):
        """Append one minimized READY alert; duplicate alert IDs are not requeued."""
        _timestamp(recorded_at, "recorded_at")
        alert_id, payload = self._validated_payload(alert)
        payload_json = _canonical(payload)
        payload_sha256 = _digest(payload_json.encode("utf-8"))
        destination_id = payload["destination_id"]
        queued_event = {
            "schema": OUTBOX_SCHEMA, "alert_id": alert_id,
            "event_type": "QUEUED", "recorded_at": recorded_at,
            "payload_sha256": payload_sha256,
        }
        event_id = _digest(queued_event)
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT alert_id,payload_sha256 FROM mintra_alert_outbox WHERE alert_id=?",
                (alert_id,),
            ).fetchone()
            if existing is not None:
                if existing["payload_sha256"] != payload_sha256:
                    raise ValueError("alert ID collision with different payload")
                db.commit()
                return {
                    "enqueued": False, "duplicate": True, "alert_id": alert_id,
                    "status": self.get_status(alert_id)["status"],
                }
            db.execute("""
                INSERT INTO mintra_alert_outbox
                (alert_id,destination_id,payload_json,payload_sha256,queued_at)
                VALUES (?,?,?,?,?)
            """, (alert_id, destination_id, payload_json, payload_sha256, recorded_at))
            db.execute("""
                INSERT INTO mintra_alert_outbox_events
                (event_id,alert_id,event_type,recorded_at)
                VALUES (?,?,?,?)
            """, (event_id, alert_id, "QUEUED", recorded_at))
            db.commit()
        return {"enqueued": True, "duplicate": False, "alert_id": alert_id,
                "event_id": event_id, "status": "QUEUED",
                "payload_sha256": payload_sha256}

    def reserve_dispatch(self, *, alert_id, recorded_at):
        """Atomically reserve the one permitted dispatch attempt; never retries."""
        _text(alert_id, "alert_id", 64)
        _timestamp(recorded_at, "recorded_at")
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""
                SELECT event_type FROM mintra_alert_outbox_events
                WHERE alert_id=? ORDER BY rowid DESC LIMIT 1
            """, (alert_id,)).fetchone()
            if row is None:
                db.rollback()
                raise ValueError("alert is not present in the outbox")
            current = row["event_type"]
            if "DISPATCH_STARTED" not in ALLOWED_TRANSITIONS.get(current, set()):
                db.commit()
                return {"reserved": False, "alert_id": alert_id,
                        "status": current, "reason": "NO_RETRY_OR_DUPLICATE_DISPATCH"}
            event = {
                "schema": OUTBOX_SCHEMA, "alert_id": alert_id,
                "event_type": "DISPATCH_STARTED", "recorded_at": recorded_at,
            }
            event_id = _digest(event)
            db.execute("""
                INSERT INTO mintra_alert_outbox_events
                (event_id,alert_id,event_type,recorded_at)
                VALUES (?,?,?,?)
            """, (event_id, alert_id, "DISPATCH_STARTED", recorded_at))
            db.commit()
        return {"reserved": True, "alert_id": alert_id,
                "event_id": event_id, "status": "DISPATCH_STARTED"}

    def record_delivery_outcome(self, *, alert_id, outcome, recorded_at,
                                receipt_sha256=None, error_type=None):
        """Append a terminal outcome after a reserved adapter attempt."""
        _text(alert_id, "alert_id", 64)
        _timestamp(recorded_at, "recorded_at")
        if outcome not in {"DELIVERED", "FAILED"}:
            raise ValueError("outcome must be DELIVERED or FAILED")
        if receipt_sha256 is not None and (
            not isinstance(receipt_sha256, str) or len(receipt_sha256) != 64
            or any(c not in "0123456789abcdef" for c in receipt_sha256)
        ):
            raise ValueError("receipt_sha256 must be a lowercase SHA-256 digest")
        if error_type is not None:
            error_type = _text(error_type, "error_type", 128)
        if outcome == "DELIVERED" and error_type is not None:
            raise ValueError("DELIVERED outcome cannot include error_type")
        if outcome == "FAILED" and receipt_sha256 is not None:
            raise ValueError("FAILED outcome cannot include receipt_sha256")
        event = {
            "schema": OUTBOX_SCHEMA, "alert_id": alert_id,
            "event_type": outcome, "recorded_at": recorded_at,
            "receipt_sha256": receipt_sha256, "error_type": error_type,
        }
        event_id = _digest(event)
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""
                SELECT event_type FROM mintra_alert_outbox_events
                WHERE alert_id=? ORDER BY rowid DESC LIMIT 1
            """, (alert_id,)).fetchone()
            if row is None or row["event_type"] != "DISPATCH_STARTED":
                db.rollback()
                raise ValueError("a reserved dispatch attempt is required for an outcome")
            db.execute("""
                INSERT INTO mintra_alert_outbox_events
                (event_id,alert_id,event_type,recorded_at,receipt_sha256,error_type)
                VALUES (?,?,?,?,?,?)
            """, (event_id, alert_id, outcome, recorded_at, receipt_sha256, error_type))
            db.commit()
        return {"recorded": True, "alert_id": alert_id,
                "event_id": event_id, "status": outcome,
                "retry_authorized": False}

    def get_status(self, alert_id):
        with self._connection() as db:
            row = db.execute("""
                SELECT event_type,event_id,recorded_at
                FROM mintra_alert_outbox_events
                WHERE alert_id=? ORDER BY rowid DESC LIMIT 1
            """, (alert_id,)).fetchone()
            if row is None:
                raise ValueError("alert is not present in the outbox")
            return {"alert_id": alert_id, "status": row["event_type"],
                    "latest_event_id": row["event_id"],
                    "updated_at": row["recorded_at"], "read_only": True,
                    "retry_authorized": False}

    def get_events(self, alert_id):
        with self._connection() as db:
            rows = db.execute("""
                SELECT event_id,alert_id,event_type,recorded_at,receipt_sha256,error_type
                FROM mintra_alert_outbox_events
                WHERE alert_id=? ORDER BY rowid
            """, (alert_id,)).fetchall()
            return [dict(row) for row in rows]

    def get_payload(self, alert_id):
        with self._connection() as db:
            row = db.execute("""
                SELECT payload_json,payload_sha256,destination_id
                FROM mintra_alert_outbox WHERE alert_id=?
            """, (alert_id,)).fetchone()
            if row is None:
                raise ValueError("alert is not present in the outbox")
            payload = json.loads(row["payload_json"])
            if _digest(payload) != row["payload_sha256"]:
                raise ValueError("stored outbox payload digest mismatch")
            return {"payload": payload, "payload_sha256": row["payload_sha256"],
                    "destination_id": row["destination_id"], "read_only": True}
