"""Append-only integration of MINTRA belief assessments and evidence lineage.

This circuit composes the existing belief and lineage checks with an immutable
SQLite event history. It records assessments and reviewer decisions as separate
events; it never changes an earlier assessment or automatically learns from it.
"""
from __future__ import annotations

from dataclasses import asdict, replace
from datetime import datetime
import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Sequence

from src.mintra_belief_circuit import (
    BeliefEvidence,
    MintraBeliefAssessment,
    assess_belief,
    compare_belief_assessments,
)
from src.mintra_evidence_lineage import REPORT_SCHEMA


EVENT_SCHEMA = "nebula.mintra_belief_memory_event/1"
REVIEW_DECISIONS = {"ACCEPT", "REJECT", "NEEDS_MORE_EVIDENCE"}


def _canonical(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _timestamp(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(name + " must be an ISO-8601 timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(name + " must include a timezone offset")
    return parsed.isoformat()


def _text(value: object, name: str, limit: int = 512) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(name + " must be non-empty bounded text")
    return value.strip()


class SqliteBeliefEventLedger:
    """SQLite append-only event ledger with a verifiable SHA-256 hash chain."""

    def __init__(self, database_path: str | Path, timeout_seconds: float = 10.0):
        self.database_path = str(database_path)
        if not self.database_path.strip():
            raise ValueError("database_path is required")
        if (isinstance(timeout_seconds, bool) or
                not isinstance(timeout_seconds, (int, float)) or timeout_seconds <= 0):
            raise ValueError("timeout_seconds must be positive")
        self.timeout_seconds = float(timeout_seconds)
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS belief_events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    event_type TEXT NOT NULL,
                    proposition_id TEXT NOT NULL,
                    assessment_id TEXT NOT NULL,
                    previous_assessment_id TEXT,
                    recorded_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    previous_event_hash TEXT,
                    event_hash TEXT NOT NULL UNIQUE
                )
            """)
            db.execute("""
                CREATE TRIGGER IF NOT EXISTS belief_events_no_update
                BEFORE UPDATE ON belief_events
                BEGIN SELECT RAISE(ABORT, 'belief event ledger is append-only'); END
            """)
            db.execute("""
                CREATE TRIGGER IF NOT EXISTS belief_events_no_delete
                BEFORE DELETE ON belief_events
                BEGIN SELECT RAISE(ABORT, 'belief event ledger is append-only'); END
            """)

    def _connect(self):
        return sqlite3.connect(self.database_path, timeout=self.timeout_seconds)

    @staticmethod
    def _event_hash(event: dict) -> str:
        return hashlib.sha256(_canonical(event).encode("utf-8")).hexdigest()

    def latest_assessment(self, proposition_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT payload_json FROM belief_events "
                "WHERE event_type='ASSESSMENT' AND proposition_id=? "
                "ORDER BY sequence DESC LIMIT 1", (proposition_id,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def append_assessment(self, assessment: dict, *, recorded_at: str,
                          previous_assessment_id: str | None = None) -> dict:
        if not isinstance(assessment, dict) or assessment.get("schema") != "nebula.mintra_belief_assessment/1":
            raise ValueError("assessment has an unsupported schema")
        recorded_at = _timestamp(recorded_at, "recorded_at")
        assessment_id = _text(assessment.get("assessment_id"), "assessment_id")
        proposition_id = _text(assessment.get("proposition_id"), "proposition_id")
        payload = dict(assessment)
        payload_json = _canonical(payload)
        event_identity = {
            "event_schema": EVENT_SCHEMA, "event_type": "ASSESSMENT",
            "proposition_id": proposition_id, "assessment_id": assessment_id,
            "previous_assessment_id": previous_assessment_id,
            "recorded_at": recorded_at, "payload_json": payload_json,
        }
        event_id = self._event_hash(event_identity)
        with self._connect() as db:
            duplicate = db.execute(
                "SELECT sequence FROM belief_events WHERE event_id=? OR assessment_id=?",
                (event_id, assessment_id)
            ).fetchone()
            if duplicate:
                return {"persisted": False, "status": "DUPLICATE_ASSESSMENT",
                        "event_id": event_id, "sequence": duplicate[0]}
            tail = db.execute(
                "SELECT event_hash FROM belief_events ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
            previous_hash = tail[0] if tail else None
            event = {**event_identity, "event_id": event_id,
                     "previous_event_hash": previous_hash}
            digest = self._event_hash(event)
            cursor = db.execute(
                "INSERT INTO belief_events "
                "(event_id,event_type,proposition_id,assessment_id,previous_assessment_id,"
                "recorded_at,payload_json,previous_event_hash,event_hash) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (event_id, "ASSESSMENT", proposition_id, assessment_id,
                 previous_assessment_id, recorded_at, payload_json, previous_hash, digest)
            )
            return {"persisted": True, "status": "APPENDED",
                    "event_id": event_id, "event_hash": digest,
                    "sequence": cursor.lastrowid}

    def append_review(self, *, assessment_id: str, reviewer_id: str,
                      decision: str, reviewed_at: str, notes: str = "") -> dict:
        assessment_id = _text(assessment_id, "assessment_id")
        reviewer_id = _text(reviewer_id, "reviewer_id")
        if decision not in REVIEW_DECISIONS:
            raise ValueError("unsupported reviewer decision")
        reviewed_at = _timestamp(reviewed_at, "reviewed_at")
        if not isinstance(notes, str) or len(notes) > 4000:
            raise ValueError("notes must be text within 4000 characters")
        with self._connect() as db:
            target = db.execute(
                "SELECT proposition_id FROM belief_events "
                "WHERE event_type='ASSESSMENT' AND assessment_id=? "
                "ORDER BY sequence DESC LIMIT 1", (assessment_id,)
            ).fetchone()
            if not target:
                raise ValueError("review must reference an existing assessment")
            proposition_id = target[0]
            identity = {
                "event_schema": EVENT_SCHEMA, "event_type": "REVIEW",
                "proposition_id": proposition_id, "assessment_id": assessment_id,
                "reviewer_id": reviewer_id, "decision": decision,
                "reviewed_at": reviewed_at, "notes": notes,
            }
            event_id = self._event_hash(identity)
            if db.execute("SELECT 1 FROM belief_events WHERE event_id=?", (event_id,)).fetchone():
                return {"persisted": False, "status": "DUPLICATE_REVIEW",
                        "event_id": event_id}
            tail = db.execute(
                "SELECT event_hash FROM belief_events ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
            previous_hash = tail[0] if tail else None
            payload_json = _canonical(identity)
            event = {**identity, "event_id": event_id,
                     "previous_event_hash": previous_hash}
            digest = self._event_hash(event)
            cursor = db.execute(
                "INSERT INTO belief_events "
                "(event_id,event_type,proposition_id,assessment_id,previous_assessment_id,"
                "recorded_at,payload_json,previous_event_hash,event_hash) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (event_id, "REVIEW", proposition_id, assessment_id, None,
                 reviewed_at, payload_json, previous_hash, digest)
            )
            return {"persisted": True, "status": "APPENDED",
                    "event_id": event_id, "event_hash": digest,
                    "sequence": cursor.lastrowid,
                    "reviewer_identity_authenticated": False}

    def verify_chain(self) -> dict:
        with self._connect() as db:
            rows = db.execute(
                "SELECT event_id,event_type,proposition_id,assessment_id,"
                "previous_assessment_id,recorded_at,payload_json,"
                "previous_event_hash,event_hash FROM belief_events ORDER BY sequence"
            ).fetchall()
        previous_hash = None
        for row in rows:
            (event_id,event_type,proposition_id,assessment_id,previous_assessment_id,
             recorded_at,payload_json,stored_previous,stored_hash) = row
            if stored_previous != previous_hash:
                return {"valid": False, "events_checked": 0,
                        "failed_event_id": event_id, "reason": "PREVIOUS_HASH_MISMATCH"}
            if event_type == "ASSESSMENT":
                identity = {
                    "event_schema": EVENT_SCHEMA, "event_type": event_type,
                    "proposition_id": proposition_id, "assessment_id": assessment_id,
                    "previous_assessment_id": previous_assessment_id,
                    "recorded_at": recorded_at, "payload_json": payload_json,
                }
            else:
                identity = json.loads(payload_json)
            event = {**identity, "event_id": event_id,
                     "previous_event_hash": stored_previous}
            if self._event_hash(event) != stored_hash:
                return {"valid": False, "events_checked": 0,
                        "failed_event_id": event_id, "reason": "EVENT_HASH_MISMATCH"}
            previous_hash = stored_hash
        return {"valid": True, "events_checked": len(rows),
                "head_hash": previous_hash, "tampering_detected": False}


class MintraBeliefMemoryCircuit:
    """Compose lineage-aware belief assessment, history, and explicit review."""

    def __init__(self, agent, ledger: SqliteBeliefEventLedger):
        if not callable(getattr(agent, "process", None)):
            raise TypeError("agent must expose MINTRAAgent.process")
        if not isinstance(ledger, SqliteBeliefEventLedger):
            raise TypeError("ledger must be SqliteBeliefEventLedger")
        self.agent = agent
        self.ledger = ledger

    @staticmethod
    def _apply_lineage(evidence: Sequence[BeliefEvidence | dict],
                       lineage_report: dict | None) -> list[BeliefEvidence | dict]:
        if lineage_report is None:
            return list(evidence)
        if not isinstance(lineage_report, dict) or lineage_report.get("schema") != REPORT_SCHEMA:
            raise ValueError("lineage_report has an unsupported schema")
        results = lineage_report.get("results")
        if not isinstance(results, list):
            raise ValueError("lineage report results must be a list")
        by_id = {}
        for result in results:
            if not isinstance(result, dict):
                raise ValueError("lineage result must be an object")
            evidence_id = _text(result.get("evidence_id"), "lineage evidence_id")
            if evidence_id in by_id:
                raise ValueError("duplicate evidence ID in lineage report")
            by_id[evidence_id] = result
        enriched = []
        seen = set()
        for item in evidence:
            normalized = item if isinstance(item, BeliefEvidence) else BeliefEvidence(**item)
            if normalized.evidence_id in seen:
                raise ValueError("duplicate evidence ID")
            seen.add(normalized.evidence_id)
            result = by_id.get(normalized.evidence_id)
            if result is None:
                enriched.append(normalized)
                continue
            status = result.get("status")
            allowed = {"REGISTERED_CONTENT_HASH_MATCH", "REGISTERED_CONTENT_HASH_MISMATCH",
                       "NO_EXPLICIT_REGISTRY_BINDING", "REGISTRY_ENTRY_NOT_FOUND",
                       "CONTENT_BYTES_NOT_SUPPLIED"}
            if status not in allowed:
                raise ValueError("unsupported lineage result status")
            digest = result.get("observed_sha256")
            enriched.append(replace(normalized, lineage_status=status,
                                    content_sha256=digest if status == "REGISTERED_CONTENT_HASH_MATCH" else None))
        return enriched

    def assess_and_record(self, proposition: str,
                          evidence: Sequence[BeliefEvidence | dict], *,
                          recorded_at: str, minimum_independent_sources: int = 2,
                          lineage_report: dict | None = None) -> dict:
        recorded_at = _timestamp(recorded_at, "recorded_at")
        enriched = self._apply_lineage(evidence, lineage_report)
        assessment = assess_belief(
            proposition, enriched,
            minimum_independent_sources=minimum_independent_sources,
        )
        previous = self.ledger.latest_assessment(assessment.proposition_id)
        comparison = (compare_belief_assessments(previous, assessment.to_dict())
                      if previous else None)
        persistence = self.ledger.append_assessment(
            assessment.to_dict(), recorded_at=recorded_at,
            previous_assessment_id=previous["assessment_id"] if previous else None,
        )
        return {
            "schema": "nebula.mintra_belief_memory_result/1",
            "assessment": assessment.to_dict(),
            "comparison": comparison,
            "persistence": persistence,
            "lineage_report_id": lineage_report.get("report_id") if lineage_report else None,
            "source_truth_authenticated": False,
            "automatic_learning_performed": False,
            "automatic_belief_update": False,
            "external_actions_executed": False,
            "owner_review_required": True,
        }

    def record_review(self, *, assessment_id: str, reviewer_id: str,
                      decision: str, reviewed_at: str, notes: str = "") -> dict:
        result = self.ledger.append_review(
            assessment_id=assessment_id, reviewer_id=reviewer_id,
            decision=decision, reviewed_at=reviewed_at, notes=notes,
        )
        return {
            "schema": "nebula.mintra_belief_review_result/1",
            **result,
            "reviewer_identity_authenticated": False,
            "assessment_mutated": False,
            "learning_weights_changed": False,
            "external_actions_executed": False,
        }

    def inspect_history(self, proposition_id: str) -> dict:
        _text(proposition_id, "proposition_id")
        latest = self.ledger.latest_assessment(proposition_id)
        return {
            "schema": "nebula.mintra_belief_history_inspection/1",
            "latest_assessment": latest,
            "ledger_integrity": self.ledger.verify_chain(),
            "history_is_append_only": True,
        }
