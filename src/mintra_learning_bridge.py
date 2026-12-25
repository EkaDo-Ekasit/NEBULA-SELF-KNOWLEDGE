"""Bridge explicit human-reviewed intuition outcomes into MINTRA learning.

This module connects an existing intuition assessment to the existing
append-only learning ledger. It never changes triage weights or executes work.
"""
from __future__ import annotations

import hashlib
import json
from typing import Protocol


class ReviewedLearningAgent(Protocol):
    def record_learning_feedback(self, **feedback) -> dict: ...
    def propose_learning_from_experience(self, *, minimum_observations: int = 3) -> dict: ...


def _canonical(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _is_sha256(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(char in "0123456789abcdef" for char in value)
    )


def record_reviewed_intuition_outcome(
    agent: ReviewedLearningAgent,
    assessment: dict,
    *,
    outcome: str,
    reviewer_id: str,
    recorded_at: str,
) -> dict:
    """Append explicit reviewer feedback for a prior MINTRA intuition assessment.

    The learning pattern is derived only from the assessment's normalized
    category/severity/evidence-status tuples. Real evidence IDs must be present;
    signal IDs are never substituted for evidence references.
    """
    if not isinstance(assessment, dict):
        raise ValueError("assessment must be an object")
    if assessment.get("schema") != "nebula.mintra_intuition_assessment/1":
        raise ValueError("unsupported MINTRA intuition assessment schema")
    assessment_id = assessment.get("assessment_id")
    if not _is_sha256(assessment_id):
        raise ValueError("assessment_id must be a lowercase SHA-256 digest")
    signals = assessment.get("signals")
    if not isinstance(signals, list) or not signals:
        raise ValueError("assessment must contain at least one signal")

    signatures = set()
    evidence_ids = set()
    for signal in signals:
        if not isinstance(signal, dict):
            raise ValueError("each assessment signal must be an object")
        category = signal.get("category")
        severity = signal.get("severity")
        evidence_status = signal.get("evidence_status")
        if not all(isinstance(value, str) and value.strip()
                   for value in (category, severity, evidence_status)):
            raise ValueError("each signal requires category, severity, and evidence_status")
        signatures.add((category, severity, evidence_status))
        refs = signal.get("evidence_ids")
        if not isinstance(refs, list):
            raise ValueError("signal evidence_ids must be a list")
        if any(not isinstance(ref, str) or not ref.strip() for ref in refs):
            raise ValueError("signal evidence_ids must contain non-empty strings")
        evidence_ids.update(refs)

    if not evidence_ids:
        raise ValueError(
            "reviewed learning requires source evidence IDs; signal IDs are not evidence"
        )

    signature_payload = {
        "schema": "nebula.mintra_intuition_pattern/1",
        "signals": [
            {"category": category, "severity": severity,
             "evidence_status": evidence_status}
            for category, severity, evidence_status in sorted(signatures)
        ],
    }
    pattern_digest = hashlib.sha256(
        _canonical(signature_payload).encode("utf-8")
    ).hexdigest()
    feedback = agent.record_learning_feedback(
        pattern_key="intuition-pattern:" + pattern_digest,
        assessment_id=assessment_id,
        outcome=outcome,
        evidence_ids=sorted(evidence_ids),
        reviewer_id=reviewer_id,
        recorded_at=recorded_at,
    )
    return {
        "schema": "nebula.mintra_reviewed_intuition_feedback/1",
        "assessment_id": assessment_id,
        "pattern_key": "intuition-pattern:" + pattern_digest,
        "feedback": feedback,
        "reviewer_feedback_explicit": True,
        "source_evidence_ids_preserved": sorted(evidence_ids),
        "triage_rules_changed": False,
        "automatic_weight_updates": False,
        "external_actions_executed": False,
    }


def run_reviewed_intuition_learning_cycle(
    agent: ReviewedLearningAgent,
    assessment: dict,
    *,
    outcome: str,
    reviewer_id: str,
    recorded_at: str,
    minimum_observations: int = 3,
) -> dict:
    """Record one reviewed outcome and return proposals for owner review only."""
    feedback = record_reviewed_intuition_outcome(
        agent,
        assessment,
        outcome=outcome,
        reviewer_id=reviewer_id,
        recorded_at=recorded_at,
    )
    learning_cycle = agent.propose_learning_from_experience(
        minimum_observations=minimum_observations
    )
    return {
        "schema": "nebula.mintra_reviewed_intuition_learning_cycle/1",
        "assessment_id": feedback["assessment_id"],
        "feedback": feedback,
        "learning_cycle": learning_cycle,
        "status": "PROPOSALS_REQUIRE_OWNER_REVIEW",
        "learning_applied": False,
        "triage_rules_changed": False,
        "automatic_weight_updates": False,
        "execution_enabled": False,
        "external_actions_executed": False,
        "limitations": [
            "Only explicit reviewer outcomes enter the append-only learning ledger.",
            "Pattern grouping uses category, severity, and evidence-status labels only.",
            "Evidence IDs are references supplied by the assessment, not authenticated source content.",
            "Learning proposals are count-based heuristics and require owner review.",
            "No model weights, intuition rules, prompts, or external systems are modified.",
        ],
    }
