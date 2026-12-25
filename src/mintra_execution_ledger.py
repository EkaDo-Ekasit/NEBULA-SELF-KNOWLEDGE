"""Durable append-only SQLite execution ledger for MINTRA.

SQLite reservations are atomic across processes sharing one local database file.
This is not a distributed multi-host ledger. Raw idempotency keys and adapter
results are never stored.
"""
from __future__ import annotations
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime


class SqliteExecutionLedger:
    """Persist reservations and outcomes; inject explicitly into MINTRA."""

    def __init__(self, database_path: str, timeout_seconds: float = 10.0):
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty path")
        if not isinstance(timeout_seconds, (int, float)) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self.database_path = database_path
        self.timeout_seconds = float(timeout_seconds)
        self.initialize()

    def _connect(self):
        connection = sqlite3.connect(
            self.database_path, timeout=self.timeout_seconds, isolation_level=None
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = %d" % int(self.timeout_seconds * 1000))
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            yield connection
        finally:
            connection.close()

    @staticmethod
    def _timestamp(value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("recorded_at must be an ISO-8601 timestamp")
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("recorded_at must include a timezone offset")

    @staticmethod
    def _digest(payload):
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @staticmethod
    def _validate_digest(name, value, optional=False):
        if optional and value is None:
            return
        if (not isinstance(value, str) or len(value) != 64
                or any(char not in "0123456789abcdef" for char in value)):
            raise ValueError(name + " must be a lowercase SHA-256 digest")

    def initialize(self):
        with self._connection() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS mintra_execution_reconciliation_events (
                    event_id TEXT PRIMARY KEY,
                    action_id TEXT NOT NULL,
                    operator_id TEXT NOT NULL,
                    disposition TEXT NOT NULL CHECK(disposition IN
                        ('REMOTE_EFFECT_CONFIRMED','NO_REMOTE_EFFECT_CONFIRMED','UNRESOLVED')),
                    evidence_reference_sha256 TEXT NOT NULL,
                    recorded_at TEXT NOT NULL
                )
            """)
            db.execute("""CREATE TRIGGER IF NOT EXISTS mintra_reconciliation_no_update
                BEFORE UPDATE ON mintra_execution_reconciliation_events
                BEGIN SELECT RAISE(ABORT,'MINTRA reconciliation ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS mintra_reconciliation_no_delete
                BEFORE DELETE ON mintra_execution_reconciliation_events
                BEGIN SELECT RAISE(ABORT,'MINTRA reconciliation ledger is append-only'); END""")
            db.execute("""
                CREATE TABLE IF NOT EXISTS mintra_execution_ledger_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL CHECK(event_type IN
                        ('RESERVATION','EXECUTION_OUTCOME','REPLAY_BLOCKED')),
                    action_id TEXT NOT NULL,
                    adapter_id TEXT NOT NULL,
                    idempotency_key_sha256 TEXT,
                    request_sha256 TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    execution_status TEXT NOT NULL,
                    execution_result_sha256 TEXT,
                    error_type TEXT
                )
            """)
            db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS mintra_unique_action_reservation
                ON mintra_execution_ledger_events(action_id)
                WHERE event_type='RESERVATION'""")
            db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS mintra_unique_adapter_idempotency
                ON mintra_execution_ledger_events(adapter_id,idempotency_key_sha256)
                WHERE event_type='RESERVATION' AND idempotency_key_sha256 IS NOT NULL""")
            db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS mintra_unique_action_outcome
                ON mintra_execution_ledger_events(action_id)
                WHERE event_type='EXECUTION_OUTCOME'""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS mintra_ledger_no_update
                BEFORE UPDATE ON mintra_execution_ledger_events
                BEGIN SELECT RAISE(ABORT,'MINTRA execution ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS mintra_ledger_no_delete
                BEFORE DELETE ON mintra_execution_ledger_events
                BEGIN SELECT RAISE(ABORT,'MINTRA execution ledger is append-only'); END""")
            db.execute("""
                CREATE TABLE IF NOT EXISTS mintra_recovery_proposal_events (
                    event_id TEXT PRIMARY KEY,
                    proposal_id TEXT NOT NULL UNIQUE,
                    action_id TEXT NOT NULL,
                    request_sha256 TEXT NOT NULL,
                    operator_id TEXT NOT NULL,
                    evidence_content_sha256 TEXT NOT NULL,
                    evidence_source_uri TEXT NOT NULL,
                    target_state TEXT NOT NULL CHECK(target_state='NO_REMOTE_EFFECT_OBSERVED'),
                    evidence_observed_at TEXT NOT NULL,
                    recorded_at TEXT NOT NULL
                )
            """)
            db.execute("""CREATE TRIGGER IF NOT EXISTS mintra_recovery_proposal_no_update
                BEFORE UPDATE ON mintra_recovery_proposal_events
                BEGIN SELECT RAISE(ABORT,'MINTRA recovery proposal ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS mintra_recovery_proposal_no_delete
                BEFORE DELETE ON mintra_recovery_proposal_events
                BEGIN SELECT RAISE(ABORT,'MINTRA recovery proposal ledger is append-only'); END""")

            db.execute("""
                CREATE TABLE IF NOT EXISTS mintra_recovery_owner_decision_events (
                    event_id TEXT PRIMARY KEY,
                    proposal_id TEXT NOT NULL,
                    action_id TEXT NOT NULL,
                    request_sha256 TEXT NOT NULL,
                    owner_id TEXT NOT NULL,
                    decision TEXT NOT NULL CHECK(decision IN ('APPROVE','REJECT','REVOKE')),
                    approval_scope TEXT NOT NULL CHECK(approval_scope='RECOVERY_OF_ORIGINAL_ACTION'),
                    authorization_reference_sha256 TEXT NOT NULL,
                    decision_at TEXT NOT NULL,
                    expires_at TEXT,
                    recorded_at TEXT NOT NULL
                )
            """)
            db.execute("""CREATE INDEX IF NOT EXISTS mintra_owner_decision_by_proposal
                ON mintra_recovery_owner_decision_events(proposal_id, rowid)""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS mintra_owner_decision_no_update
                BEFORE UPDATE ON mintra_recovery_owner_decision_events
                BEGIN SELECT RAISE(ABORT,'MINTRA owner decision ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS mintra_owner_decision_no_delete
                BEFORE DELETE ON mintra_recovery_owner_decision_events
                BEGIN SELECT RAISE(ABORT,'MINTRA owner decision ledger is append-only'); END""")

    def reserve(self, *, action_id, adapter_id, idempotency_key_sha256,
                request_sha256, recorded_at):
        for name, value in (("action_id", action_id), ("adapter_id", adapter_id)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(name + " must be non-empty")
        self._validate_digest("request_sha256", request_sha256)
        self._validate_digest("idempotency_key_sha256", idempotency_key_sha256, optional=True)
        self._timestamp(recorded_at)
        row_data = {
            "event_type": "RESERVATION", "action_id": action_id,
            "adapter_id": adapter_id, "idempotency_key_sha256": idempotency_key_sha256,
            "request_sha256": request_sha256, "recorded_at": recorded_at,
            "execution_status": "RESERVED",
        }
        event_id = self._digest(row_data)
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            match = db.execute("""
                SELECT * FROM mintra_execution_ledger_events
                WHERE (event_type='RESERVATION' AND action_id=?)
                   OR (event_type='RESERVATION' AND adapter_id=?
                       AND idempotency_key_sha256=?)
                ORDER BY rowid LIMIT 1
            """, (action_id, adapter_id, idempotency_key_sha256)).fetchone()
            if match is not None:
                replay = dict(row_data, event_type="REPLAY_BLOCKED",
                              execution_status="BLOCKED_IDEMPOTENCY_REPLAY")
                db.execute("""
                    INSERT OR IGNORE INTO mintra_execution_ledger_events
                    (event_id,event_type,action_id,adapter_id,idempotency_key_sha256,
                     request_sha256,recorded_at,execution_status)
                    VALUES (?,?,?,?,?,?,?,?)
                """, (self._digest(replay), "REPLAY_BLOCKED", action_id, adapter_id,
                      idempotency_key_sha256, request_sha256, recorded_at,
                      "BLOCKED_IDEMPOTENCY_REPLAY"))
                db.commit()
                return {"reserved": False, "matched_event": dict(match)}
            db.execute("""
                INSERT INTO mintra_execution_ledger_events
                (event_id,event_type,action_id,adapter_id,idempotency_key_sha256,
                 request_sha256,recorded_at,execution_status)
                VALUES (?,?,?,?,?,?,?,?)
            """, (event_id, "RESERVATION", action_id, adapter_id,
                  idempotency_key_sha256, request_sha256, recorded_at, "RESERVED"))
            db.commit()
        return {"reserved": True, "event_id": event_id}

    def record_outcome(self, *, action_id, adapter_id, request_sha256,
                       execution_status, execution_result_sha256, error_type,
                       recorded_at):
        self._timestamp(recorded_at)
        for name, value in (("action_id", action_id), ("adapter_id", adapter_id),
                            ("execution_status", execution_status)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(name + " must be non-empty")
        self._validate_digest("request_sha256", request_sha256)
        self._validate_digest("execution_result_sha256", execution_result_sha256, optional=True)
        payload = {
            "event_type": "EXECUTION_OUTCOME", "action_id": action_id,
            "adapter_id": adapter_id, "request_sha256": request_sha256,
            "recorded_at": recorded_at, "execution_status": execution_status,
            "execution_result_sha256": execution_result_sha256, "error_type": error_type,
        }
        event_id = self._digest(payload)
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            reservation = db.execute("""
                SELECT 1 FROM mintra_execution_ledger_events
                WHERE event_type='RESERVATION' AND action_id=? AND adapter_id=?
                  AND request_sha256=?
            """, (action_id, adapter_id, request_sha256)).fetchone()
            if reservation is None:
                raise ValueError("outcome has no matching durable reservation")
            existing = db.execute("""
                SELECT 1 FROM mintra_execution_ledger_events
                WHERE event_type='EXECUTION_OUTCOME' AND action_id=?
            """, (action_id,)).fetchone()
            if existing:
                raise ValueError("outcome already recorded for action_id")
            db.execute("""
                INSERT INTO mintra_execution_ledger_events
                (event_id,event_type,action_id,adapter_id,request_sha256,recorded_at,
                 execution_status,execution_result_sha256,error_type)
                VALUES (?,?,?,?,?,?,?,?,?)
            """, (event_id, "EXECUTION_OUTCOME", action_id, adapter_id,
                  request_sha256, recorded_at, execution_status,
                  execution_result_sha256, error_type))
            db.commit()
        return {"persisted": True, "event_id": event_id}

    def get_events(self, action_id):
        with self._connection() as db:
            rows = db.execute("""
                SELECT * FROM mintra_execution_ledger_events
                WHERE action_id=? ORDER BY rowid
            """, (action_id,)).fetchall()
        return [dict(row) for row in rows]


    def record_reconciliation(self, *, action_id, operator_id, disposition,
                              evidence_reference_sha256, recorded_at):
        """Append an operator-supplied reconciliation record; never authorizes retry.

        The evidence reference is represented only by its SHA-256 digest. A
        disposition is an operator declaration, not independent verification.
        """
        self._timestamp(recorded_at)
        for name, value in (("action_id", action_id), ("operator_id", operator_id)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(name + " must be non-empty")
        allowed = {"REMOTE_EFFECT_CONFIRMED", "NO_REMOTE_EFFECT_CONFIRMED", "UNRESOLVED"}
        if disposition not in allowed:
            raise ValueError("unsupported reconciliation disposition")
        self._validate_digest("evidence_reference_sha256", evidence_reference_sha256)
        payload = {
            "action_id": action_id, "operator_id": operator_id,
            "disposition": disposition,
            "evidence_reference_sha256": evidence_reference_sha256,
            "recorded_at": recorded_at,
        }
        event_id = self._digest(payload)
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            reservation = db.execute("""
                SELECT 1 FROM mintra_execution_ledger_events
                WHERE event_type='RESERVATION' AND action_id=?
            """, (action_id,)).fetchone()
            if reservation is None:
                raise ValueError("reconciliation has no matching reservation")
            outcome = db.execute("""
                SELECT 1 FROM mintra_execution_ledger_events
                WHERE event_type='EXECUTION_OUTCOME' AND action_id=?
            """, (action_id,)).fetchone()
            if outcome is not None:
                raise ValueError("execution already has a recorded outcome")
            db.execute("""
                INSERT INTO mintra_execution_reconciliation_events
                (event_id,action_id,operator_id,disposition,
                 evidence_reference_sha256,recorded_at)
                VALUES (?,?,?,?,?,?)
            """, (event_id, action_id, operator_id, disposition,
                  evidence_reference_sha256, recorded_at))
            db.commit()
        return {"persisted": True, "event_id": event_id,
                "disposition": disposition, "retry_authorized": False}

    def list_pending_reconciliation(self):
        """List reservations without outcomes and without a confirmed disposition.

        This is a read-only review queue. It does not contact a target service,
        infer whether an effect occurred, or authorize execution/retry.
        """
        with self._connection() as db:
            rows = db.execute("""
                SELECT r.*,
                    (SELECT disposition
                     FROM mintra_execution_reconciliation_events x
                     WHERE x.action_id=r.action_id
                     ORDER BY rowid DESC LIMIT 1) AS latest_disposition,
                    (SELECT event_id
                     FROM mintra_execution_reconciliation_events x
                     WHERE x.action_id=r.action_id
                     ORDER BY rowid DESC LIMIT 1) AS latest_reconciliation_event_id
                FROM mintra_execution_ledger_events r
                WHERE r.event_type='RESERVATION'
                  AND NOT EXISTS (
                    SELECT 1 FROM mintra_execution_ledger_events o
                    WHERE o.event_type='EXECUTION_OUTCOME'
                      AND o.action_id=r.action_id
                  )
                ORDER BY r.rowid
            """).fetchall()
        confirmed = {"REMOTE_EFFECT_CONFIRMED", "NO_REMOTE_EFFECT_CONFIRMED"}
        return [
            dict(row) for row in rows
            if row["latest_disposition"] not in confirmed
        ]


    def record_recovery_proposal(self, *, action_id, request_sha256, operator_id,
                                 evidence_content_sha256, evidence_source_uri,
                                 target_state, evidence_observed_at, recorded_at):
        """Persist a non-executable recovery proposal after evidence checks.

        The source content is not stored. Its digest identifies the exact bytes
        supplied to MINTRA; it does not establish source authenticity or truth.
        """
        self._timestamp(evidence_observed_at)
        self._timestamp(recorded_at)
        for name, value in (("action_id", action_id), ("operator_id", operator_id)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(name + " must be non-empty")
        self._validate_digest("request_sha256", request_sha256)
        self._validate_digest("evidence_content_sha256", evidence_content_sha256)
        if (not isinstance(evidence_source_uri, str) or len(evidence_source_uri) > 2048
                or not evidence_source_uri.startswith(("https://", "http://"))):
            raise ValueError("evidence_source_uri must be an HTTP(S) source URI")
        if target_state != "NO_REMOTE_EFFECT_OBSERVED":
            raise ValueError("recovery proposal requires NO_REMOTE_EFFECT_OBSERVED")
        payload = {
            "action_id": action_id, "request_sha256": request_sha256,
            "operator_id": operator_id,
            "evidence_content_sha256": evidence_content_sha256,
            "evidence_source_uri": evidence_source_uri,
            "target_state": target_state,
            "evidence_observed_at": evidence_observed_at,
            "recorded_at": recorded_at,
        }
        event_id = self._digest(payload)
        proposal_id = self._digest({"kind": "MINTRA_RECOVERY_PROPOSAL", **payload})
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            reservation = db.execute("""
                SELECT 1 FROM mintra_execution_ledger_events
                WHERE event_type='RESERVATION' AND action_id=? AND request_sha256=?
            """, (action_id, request_sha256)).fetchone()
            if reservation is None:
                raise ValueError("recovery proposal has no matching action/request reservation")
            outcome = db.execute("""
                SELECT 1 FROM mintra_execution_ledger_events
                WHERE event_type='EXECUTION_OUTCOME' AND action_id=?
            """, (action_id,)).fetchone()
            if outcome is not None:
                raise ValueError("execution already has a recorded outcome")
            latest = db.execute("""
                SELECT disposition FROM mintra_execution_reconciliation_events
                WHERE action_id=? ORDER BY rowid DESC LIMIT 1
            """, (action_id,)).fetchone()
            if latest is None or latest["disposition"] != "NO_REMOTE_EFFECT_CONFIRMED":
                raise ValueError("latest reconciliation must declare NO_REMOTE_EFFECT_CONFIRMED")
            db.execute("""
                INSERT OR IGNORE INTO mintra_recovery_proposal_events
                (event_id,proposal_id,action_id,request_sha256,operator_id,
                 evidence_content_sha256,evidence_source_uri,target_state,
                 evidence_observed_at,recorded_at)
                VALUES (?,?,?,?,?,?,?,?,?,?)
            """, (event_id, proposal_id, action_id, request_sha256, operator_id,
                  evidence_content_sha256, evidence_source_uri, target_state,
                  evidence_observed_at, recorded_at))
            db.commit()
        return {"persisted": True, "event_id": event_id, "proposal_id": proposal_id,
                "proposal_status": "PROPOSED", "owner_approval_required": True,
                "retry_authorized": False, "execution_enabled": False}

    def list_recovery_proposals(self, action_id=None):
        """Return persisted proposals without granting approval or execution."""
        with self._connection() as db:
            if action_id is None:
                rows = db.execute("""
                    SELECT * FROM mintra_recovery_proposal_events ORDER BY rowid
                """).fetchall()
            else:
                rows = db.execute("""
                    SELECT * FROM mintra_recovery_proposal_events
                    WHERE action_id=? ORDER BY rowid
                """, (action_id,)).fetchall()
        return [dict(row) for row in rows]

    def record_recovery_owner_decision(self, *, proposal_id, action_id,
                                       request_sha256, owner_id, decision,
                                       authorization_reference_sha256,
                                       decision_at, recorded_at, expires_at=None):
        """Append an owner-declared decision bound to one exact recovery proposal.

        owner_id is an asserted identity. This ledger does not authenticate the
        operator, validate the authorization reference, or enable execution.
        """
        for name, value in (("proposal_id", proposal_id), ("action_id", action_id),
                            ("owner_id", owner_id)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(name + " must be non-empty")
        if decision not in {"APPROVE", "REJECT", "REVOKE"}:
            raise ValueError("decision must be APPROVE, REJECT, or REVOKE")
        if decision != "APPROVE" and expires_at is not None:
            raise ValueError("expires_at is only valid for APPROVE decisions")
        self._validate_digest("request_sha256", request_sha256)
        self._validate_digest("authorization_reference_sha256",
                              authorization_reference_sha256)
        self._timestamp(decision_at)
        self._timestamp(recorded_at)
        if expires_at is not None:
            self._timestamp(expires_at)
        parsed_decision = datetime.fromisoformat(decision_at.replace("Z", "+00:00"))
        parsed_recorded = datetime.fromisoformat(recorded_at.replace("Z", "+00:00"))
        if parsed_recorded < parsed_decision:
            raise ValueError("recorded_at must not precede decision_at")
        if decision == "APPROVE":
            if expires_at is None:
                raise ValueError("APPROVE requires an explicit expires_at")
            parsed_expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
            if parsed_expiry <= parsed_decision:
                raise ValueError("expires_at must be later than decision_at")
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            proposal = db.execute("""
                SELECT proposal_id, action_id, request_sha256
                FROM mintra_recovery_proposal_events WHERE proposal_id=?
            """, (proposal_id,)).fetchone()
            if proposal is None:
                raise ValueError("owner decision has no matching recovery proposal")
            if proposal["action_id"] != action_id or proposal["request_sha256"] != request_sha256:
                raise ValueError("owner decision does not match exact proposal action/request digest")
            if decision == "REVOKE":
                latest = db.execute("""
                    SELECT decision FROM mintra_recovery_owner_decision_events
                    WHERE proposal_id=? ORDER BY rowid DESC LIMIT 1
                """, (proposal_id,)).fetchone()
                if latest is None or latest["decision"] != "APPROVE":
                    raise ValueError("REVOKE requires a latest APPROVE decision")
            payload = {
                "proposal_id": proposal_id, "action_id": action_id,
                "request_sha256": request_sha256, "owner_id": owner_id,
                "decision": decision, "approval_scope": "RECOVERY_OF_ORIGINAL_ACTION",
                "authorization_reference_sha256": authorization_reference_sha256,
                "decision_at": decision_at, "expires_at": expires_at,
                "recorded_at": recorded_at,
            }
            event_id = self._digest(payload)
            db.execute("""
                INSERT INTO mintra_recovery_owner_decision_events
                (event_id,proposal_id,action_id,request_sha256,owner_id,decision,
                 approval_scope,authorization_reference_sha256,decision_at,expires_at,recorded_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """, (event_id, proposal_id, action_id, request_sha256, owner_id,
                  decision, "RECOVERY_OF_ORIGINAL_ACTION",
                  authorization_reference_sha256, decision_at, expires_at, recorded_at))
            db.commit()
        return {
            "persisted": True, "event_id": event_id, "proposal_id": proposal_id,
            "decision": decision, "approval_scope": "RECOVERY_OF_ORIGINAL_ACTION",
            "owner_identity_authenticated": False,
            "retry_authorized": False, "execution_enabled": False,
        }

    def review_recovery_owner_decision(self, *, proposal_id, evaluated_at):
        """Read the latest decision for one proposal without authorizing execution."""
        self._timestamp(evaluated_at)
        with self._connection() as db:
            proposal = db.execute("""
                SELECT proposal_id, action_id, request_sha256
                FROM mintra_recovery_proposal_events WHERE proposal_id=?
            """, (proposal_id,)).fetchone()
            if proposal is None:
                raise ValueError("unknown recovery proposal")
            row = db.execute("""
                SELECT * FROM mintra_recovery_owner_decision_events
                WHERE proposal_id=? ORDER BY rowid DESC LIMIT 1
            """, (proposal_id,)).fetchone()
        status = "NOT_REVIEWED"
        if row is not None:
            status = row["decision"]
            if status == "APPROVE":
                expiry = datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00"))
                evaluation = datetime.fromisoformat(evaluated_at.replace("Z", "+00:00"))
                if evaluation >= expiry:
                    status = "EXPIRED"
        return {
            "schema": "nebula.mintra_recovery_owner_decision_review/1",
            "proposal_id": proposal_id,
            "action_id": proposal["action_id"],
            "request_sha256": proposal["request_sha256"],
            "decision_status": status,
            "latest_event_id": row["event_id"] if row is not None else None,
            "owner_id": row["owner_id"] if row is not None else None,
            "approval_scope": row["approval_scope"] if row is not None else None,
            "decision_at": row["decision_at"] if row is not None else None,
            "expires_at": row["expires_at"] if row is not None else None,
            "owner_identity_authenticated": False,
            "authorization_reference_verified": False,
            "retry_authorized": False,
            "execution_enabled": False,
            "read_only": True,
        }

