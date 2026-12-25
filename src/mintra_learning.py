"""Append-only, human-reviewed experience memory for MINTRA.

The ledger stores explicit reviewer feedback and derives bounded learning
proposals. It never changes intuition rules or executes actions automatically.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime


OUTCOMES = {"CONFIRMED_USEFUL", "FALSE_POSITIVE", "MISSED_SIGNAL", "INCONCLUSIVE"}


def _canonical(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _digest(value: dict) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _validate_sha256(name: str, value: str) -> None:
    if (not isinstance(value, str) or len(value) != 64
            or any(char not in "0123456789abcdef" for char in value)):
        raise ValueError(name + " must be a lowercase SHA-256 digest")


def _validate_time(value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("recorded_at must be an ISO-8601 timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("recorded_at must include a timezone offset")


class SqliteLearningLedger:
    """Local append-only store for explicitly reviewed MINTRA experiences.

    A database path must be explicitly injected. Reviewer identity and outcome
    are caller declarations, not independently authenticated facts.
    """

    def __init__(self, database_path: str, timeout_seconds: float = 10.0):
        if not isinstance(database_path, str) or not database_path.strip():
            raise ValueError("database_path must be a non-empty path")
        if not isinstance(timeout_seconds, (int, float)) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self.database_path = database_path
        self.timeout_seconds = float(timeout_seconds)
        self.initialize()

    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=self.timeout_seconds,
                             isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout = %d" % int(self.timeout_seconds * 1000))
        return db

    def initialize(self) -> None:
        with closing(self._connect()) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS mintra_reviewed_experience_events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    feedback_id TEXT NOT NULL UNIQUE,
                    payload_json TEXT NOT NULL,
                    previous_event_sha256 TEXT,
                    event_sha256 TEXT NOT NULL UNIQUE
                )
            """)
            db.execute("""
                CREATE TRIGGER IF NOT EXISTS mintra_learning_no_update
                BEFORE UPDATE ON mintra_reviewed_experience_events
                BEGIN SELECT RAISE(ABORT,'MINTRA learning ledger is append-only'); END
            """)
            db.execute("""
                CREATE TRIGGER IF NOT EXISTS mintra_learning_no_delete
                BEFORE DELETE ON mintra_reviewed_experience_events
                BEGIN SELECT RAISE(ABORT,'MINTRA learning ledger is append-only'); END
            """)

    def record_feedback(self, *, pattern_key: str, assessment_id: str,
                        outcome: str, evidence_ids: list[str], reviewer_id: str,
                        recorded_at: str) -> dict:
        if not isinstance(pattern_key, str) or not pattern_key.strip():
            raise ValueError("pattern_key must be a non-empty string")
        _validate_sha256("assessment_id", assessment_id)
        if outcome not in OUTCOMES:
            raise ValueError("unsupported reviewed outcome")
        if (not isinstance(evidence_ids, list) or not evidence_ids
                or any(not isinstance(item, str) or not item.strip()
                       for item in evidence_ids)):
            raise ValueError("evidence_ids must be a non-empty list of strings")
        if len(set(evidence_ids)) != len(evidence_ids):
            raise ValueError("evidence_ids must not contain duplicates")
        if not isinstance(reviewer_id, str) or not reviewer_id.strip():
            raise ValueError("reviewer_id must be a non-empty string")
        _validate_time(recorded_at)

        payload = {
            "schema": "nebula.mintra_reviewed_experience/1",
            "pattern_key": pattern_key.strip(),
            "assessment_id": assessment_id,
            "outcome": outcome,
            "evidence_ids": sorted(evidence_ids),
            "evidence_reference_sha256": hashlib.sha256(
                _canonical({"evidence_ids": sorted(evidence_ids)}).encode("utf-8")
            ).hexdigest(),
            "reviewer_id": reviewer_id.strip(),
            "recorded_at": recorded_at,
            "reviewer_assertion_authenticated": False,
        }
        payload_json = _canonical(payload)
        feedback_id = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()

        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT event_sha256 FROM mintra_reviewed_experience_events WHERE feedback_id=?",
                (feedback_id,),
            ).fetchone()
            if existing:
                db.execute("COMMIT")
                return {
                    "feedback_id": feedback_id,
                    "event_sha256": existing["event_sha256"],
                    "status": "DUPLICATE_IGNORED",
                    "persisted": True,
                    "append_only": True,
                }
            previous = db.execute(
                "SELECT event_sha256 FROM mintra_reviewed_experience_events "
                "ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
            previous_hash = previous["event_sha256"] if previous else None
            event_sha256 = _digest({
                "payload": payload,
                "previous_event_sha256": previous_hash,
            })
            db.execute(
                "INSERT INTO mintra_reviewed_experience_events "
                "(feedback_id,payload_json,previous_event_sha256,event_sha256) "
                "VALUES (?,?,?,?)",
                (feedback_id, payload_json, previous_hash, event_sha256),
            )
            db.execute("COMMIT")
        return {
            "feedback_id": feedback_id,
            "event_sha256": event_sha256,
            "status": "RECORDED",
            "persisted": True,
            "append_only": True,
            "reviewer_assertion_authenticated": False,
        }

    def record_ci_validation(
            self, *, run_id: int, run_number: int, repository: str,
            commit_sha: str, workflow_name: str, conclusion: str,
            job_name: str, job_conclusion: str, run_url: str,
            observed_at: str) -> dict:
        """Append a CI result as validation evidence, never as reviewer feedback."""
        if isinstance(run_id, bool) or not isinstance(run_id, int) or run_id <= 0:
            raise ValueError("run_id must be a positive integer")
        if isinstance(run_number, bool) or not isinstance(run_number, int) or run_number <= 0:
            raise ValueError("run_number must be a positive integer")
        if not isinstance(repository, str) or not repository.strip() or len(repository) > 256:
            raise ValueError("repository must be non-empty text within 256 characters")
        if (not isinstance(commit_sha, str) or len(commit_sha) not in (40, 64)
                or any(char not in "0123456789abcdef" for char in commit_sha)):
            raise ValueError("commit_sha must be a lowercase Git SHA")
        for name, value in (("workflow_name", workflow_name), ("job_name", job_name)):
            if not isinstance(value, str) or not value.strip() or len(value) > 256:
                raise ValueError(name + " must be non-empty text within 256 characters")
        allowed_conclusions = {
            "success", "failure", "cancelled", "timed_out", "action_required",
            "neutral", "skipped", "stale", "startup_failure",
        }
        if conclusion not in allowed_conclusions or job_conclusion not in allowed_conclusions:
            raise ValueError("unsupported GitHub Actions conclusion")
        if (not isinstance(run_url, str) or len(run_url) > 2048
                or not run_url.startswith("https://")):
            raise ValueError("run_url must be an HTTPS URL")
        _validate_time(observed_at)
        payload = {
            "schema": "nebula.mintra_ci_validation/1",
            "event_type": "CI_VALIDATION",
            "provider": "GITHUB_ACTIONS",
            "run_id": run_id,
            "run_number": run_number,
            "repository": repository.strip(),
            "commit_sha": commit_sha,
            "workflow_name": workflow_name.strip(),
            "conclusion": conclusion,
            "job_name": job_name.strip(),
            "job_conclusion": job_conclusion,
            "run_url": run_url,
            "observed_at": observed_at,
            "result_independently_fetched_by_ledger": False,
            "interpretation": "CALLER_SUPPLIED_CI_RESULT_RECORDED_AS_VALIDATION_EVIDENCE_ONLY",
        }
        payload_json = _canonical(payload)
        feedback_id = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT event_sha256 FROM mintra_reviewed_experience_events WHERE feedback_id=?",
                (feedback_id,),
            ).fetchone()
            if existing:
                db.execute("COMMIT")
                return {
                    "feedback_id": feedback_id,
                    "event_sha256": existing["event_sha256"],
                    "status": "DUPLICATE_IGNORED",
                    "persisted": True,
                    "append_only": True,
                    "event_type": "CI_VALIDATION",
                }
            previous = db.execute(
                "SELECT event_sha256 FROM mintra_reviewed_experience_events "
                "ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
            previous_hash = previous["event_sha256"] if previous else None
            event_sha256 = _digest({
                "payload": payload,
                "previous_event_sha256": previous_hash,
            })
            db.execute(
                "INSERT INTO mintra_reviewed_experience_events "
                "(feedback_id,payload_json,previous_event_sha256,event_sha256) "
                "VALUES (?,?,?,?)",
                (feedback_id, payload_json, previous_hash, event_sha256),
            )
            db.execute("COMMIT")
        return {
            "feedback_id": feedback_id,
            "event_sha256": event_sha256,
            "status": "RECORDED",
            "persisted": True,
            "append_only": True,
            "event_type": "CI_VALIDATION",
            "result_independently_fetched_by_ledger": False,
        }

    def review_ci_validation_history(self) -> dict:
        """Read CI validation events from the same append-only hash chain."""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT payload_json,event_sha256 FROM mintra_reviewed_experience_events "
                "ORDER BY sequence"
            ).fetchall()
        events = []
        for row in rows:
            payload = json.loads(row["payload_json"])
            if payload.get("schema") == "nebula.mintra_ci_validation/1":
                events.append({
                    "run_id": payload["run_id"],
                    "run_number": payload["run_number"],
                    "repository": payload["repository"],
                    "commit_sha": payload["commit_sha"],
                    "conclusion": payload["conclusion"],
                    "job_name": payload["job_name"],
                    "job_conclusion": payload["job_conclusion"],
                    "event_sha256": row["event_sha256"],
                })
        chain = self.verify_chain()
        return {
            "schema": "nebula.mintra_ci_validation_history/1",
            "validation_count": len(events),
            "events": events,
            "ledger_chain_valid": chain["valid"],
            "ledger_event_count": chain["verified_event_count"],
            "learning_rule_changes_applied": False,
            "limitations": [
                "The ledger records caller-supplied CI metadata and does not fetch GitHub Actions itself.",
                "A recorded CI success validates the tested revision and workflow only; it does not prove runtime correctness or autonomous learning.",
            ],
        }

    def verify_chain(self) -> dict:
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT * FROM mintra_reviewed_experience_events ORDER BY sequence"
            ).fetchall()
        previous_hash = None
        for row in rows:
            payload = json.loads(row["payload_json"])
            if row["previous_event_sha256"] != previous_hash:
                return {"valid": False, "verified_event_count": 0,
                        "failed_sequence": row["sequence"]}
            expected = _digest({
                "payload": payload,
                "previous_event_sha256": previous_hash,
            })
            if expected != row["event_sha256"]:
                return {"valid": False, "verified_event_count": 0,
                        "failed_sequence": row["sequence"]}
            if hashlib.sha256(row["payload_json"].encode("utf-8")).hexdigest() != row["feedback_id"]:
                return {"valid": False, "verified_event_count": 0,
                        "failed_sequence": row["sequence"]}
            previous_hash = row["event_sha256"]
        return {
            "valid": True,
            "verified_event_count": len(rows),
            "head_event_sha256": previous_hash,
            "interpretation": "LOCAL_HASH_CHAIN_INTEGRITY_NOT_REVIEWER_AUTHENTICITY",
        }

    def propose_learning(self, *, minimum_observations: int = 3) -> dict:
        if (isinstance(minimum_observations, bool)
                or not isinstance(minimum_observations, int)
                or minimum_observations < 2):
            raise ValueError("minimum_observations must be an integer >= 2")
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT payload_json FROM mintra_reviewed_experience_events ORDER BY sequence"
            ).fetchall()

        counts: dict[str, dict[str, int]] = {}
        ci_validation_count = 0
        for row in rows:
            payload = json.loads(row["payload_json"])
            if payload.get("schema") == "nebula.mintra_ci_validation/1":
                ci_validation_count += 1
                continue
            if payload.get("schema") != "nebula.mintra_reviewed_experience/1":
                continue
            pattern = payload["pattern_key"]
            counts.setdefault(pattern, {outcome: 0 for outcome in OUTCOMES})
            counts[pattern][payload["outcome"]] += 1

        proposals = []
        for pattern in sorted(counts):
            values = counts[pattern]
            useful = values["CONFIRMED_USEFUL"]
            false_positive = values["FALSE_POSITIVE"]
            missed = values["MISSED_SIGNAL"]
            candidate = None
            rationale = None
            if missed >= minimum_observations and missed > useful:
                candidate = "INVESTIGATE_MISSING_PATTERN"
                rationale = "Repeated reviewed misses justify investigating this pattern."
            elif false_positive >= minimum_observations and false_positive > useful:
                candidate = "REVIEW_PRIORITY_REDUCTION"
                rationale = "Repeated reviewed false positives justify reviewing alert priority."
            elif useful >= minimum_observations and useful > false_positive + missed:
                candidate = "REVIEW_PATTERN_REINFORCEMENT"
                rationale = "Repeated useful detections justify considering a documented pattern."
            if candidate:
                identity = {
                    "schema": "nebula.mintra_learning_proposal/1",
                    "pattern_key": pattern,
                    "proposal": candidate,
                    "counts": values,
                    "minimum_observations": minimum_observations,
                }
                proposals.append({
                    **identity,
                    "proposal_id": _digest(identity),
                    "status": "PROPOSED_OWNER_REVIEW",
                    "rationale": rationale,
                    "rule_change_applied": False,
                    "autonomous_learning_applied": False,
                })

        chain = self.verify_chain()
        return {
            "schema": "nebula.mintra_learning_cycle/1",
            "experience_count": sum(sum(values.values()) for values in counts.values()),
            "ledger_event_count": len(rows),
            "ci_validation_count": ci_validation_count,
            "pattern_count": len(counts),
            "proposals": proposals,
            "proposal_count": len(proposals),
            "minimum_observations": minimum_observations,
            "experience_chain_valid": chain["valid"],
            "experience_chain": chain,
            "memory_mode": "INJECTED_APPEND_ONLY_REVIEWED_EXPERIENCE_LEDGER",
            "rule_changes_applied": False,
            "automatic_weight_updates": False,
            "external_actions_executed": False,
            "limitations": [
                "Only explicitly recorded reviewer feedback informs pattern proposals; CI validation events are tracked separately and never counted as reviewer outcomes.",
                "No background observation occurs; CI metadata must be explicitly supplied by an authorized caller.",
                "Reviewer identity and outcome are caller-supplied declarations, not authenticated facts.",
                "Evidence identifiers and their hash establish reference consistency, not source authenticity or claim truth.",
                "Proposals are pattern-count heuristics, not calibrated learning or scientific conclusions.",
                "No proposal changes rules, weights, prompts, providers, or external systems.",
                "The database is local SQLite storage; it is not synchronized or distributed.",
            ],
        }
