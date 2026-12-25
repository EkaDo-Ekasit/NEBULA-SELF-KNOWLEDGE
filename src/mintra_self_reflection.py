"""Deterministic, evidence-bounded self-reflection for MINTRA.

Reflection means checking an existing assessment for gaps, contradictions,
changes, and explicit reviewer feedback. It is not consciousness, free-form
introspection, or an independent verification of source truth.
"""
from __future__ import annotations

from datetime import datetime
import hashlib
import json
from typing import Sequence


ASSESSMENT_SCHEMA = "nebula.mintra_belief_assessment/1"
CHANGE_SCHEMA = "nebula.mintra_belief_change/1"
REFLECTION_SCHEMA = "nebula.mintra_self_reflection/1"
REVIEW_DECISIONS = {"ACCEPT", "REJECT", "NEEDS_MORE_EVIDENCE"}
EPISTEMIC_STATES = {
    "INSUFFICIENT_EVIDENCE", "UNVERIFIED", "TENTATIVE",
    "SUPPORTED", "REFUTED", "CONTESTED",
}


def _canonical(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _digest(value: dict) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _text(value: object, name: str, limit: int = 512) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(name + " must be non-empty bounded text")
    return value.strip()


def _timestamp(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(name + " must be an ISO-8601 timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(name + " must include a timezone offset")
    return parsed.isoformat()


def _assessment(value: dict, name: str) -> dict:
    if not isinstance(value, dict) or value.get("schema") != ASSESSMENT_SCHEMA:
        raise ValueError(name + " has an unsupported assessment schema")
    _text(value.get("proposition_id"), name + ".proposition_id")
    _text(value.get("assessment_id"), name + ".assessment_id")
    _text(value.get("proposition"), name + ".proposition", 4000)
    if value.get("epistemic_state") not in EPISTEMIC_STATES:
        raise ValueError(name + " has an unsupported epistemic state")
    for field in ("supporting_evidence_ids", "refuting_evidence_ids",
                  "contextual_evidence_ids", "independent_supporting_sources",
                  "independent_refuting_sources"):
        items = value.get(field)
        if not isinstance(items, (list, tuple)) or any(
            not isinstance(item, str) or not item.strip() for item in items
        ):
            raise ValueError(name + "." + field + " must be a sequence of non-empty strings")
    for field in ("evidence_count", "verified_evidence_count",
                  "hash_matched_evidence_count"):
        number = value.get(field)
        if isinstance(number, bool) or not isinstance(number, int) or number < 0:
            raise ValueError(name + "." + field + " must be a non-negative integer")
    if value["verified_evidence_count"] > value["evidence_count"]:
        raise ValueError(name + " verified evidence count exceeds total")
    if value["hash_matched_evidence_count"] > value["evidence_count"]:
        raise ValueError(name + " hash-match count exceeds total")
    return value


class MintraSelfReflectionCircuit:
    """Review an assessment and explicit feedback without changing either."""

    def __init__(self, agent):
        if not callable(getattr(agent, "process", None)):
            raise TypeError("agent must expose MINTRAAgent.process")
        self.agent = agent

    def reflect(
        self,
        assessment: dict,
        *,
        reflected_at: str,
        previous_assessment: dict | None = None,
        comparison: dict | None = None,
        reviewer_decisions: Sequence[dict] = (),
    ) -> dict:
        current = _assessment(assessment, "assessment")
        reflected_at = _timestamp(reflected_at, "reflected_at")
        previous = (_assessment(previous_assessment, "previous_assessment")
                    if previous_assessment is not None else None)

        if comparison is not None:
            if not isinstance(comparison, dict) or comparison.get("schema") != CHANGE_SCHEMA:
                raise ValueError("comparison has an unsupported schema")
            if comparison.get("current_assessment_id") != current["assessment_id"]:
                raise ValueError("comparison does not reference the current assessment")
            if previous and comparison.get("previous_assessment_id") != previous["assessment_id"]:
                raise ValueError("comparison does not reference the supplied previous assessment")
            if comparison.get("proposition_id") != current["proposition_id"]:
                raise ValueError("comparison proposition does not match assessment")

        if not isinstance(reviewer_decisions, Sequence) or isinstance(
            reviewer_decisions, (str, bytes)
        ):
            raise ValueError("reviewer_decisions must be a sequence")

        findings = []
        recommendations = []
        state = current["epistemic_state"]
        support = current["independent_supporting_sources"]
        refute = current["independent_refuting_sources"]

        if state == "CONTESTED":
            findings.append("VERIFIED_SUPPORT_AND_REFUTATION_PRESENT")
            recommendations.append("REQUEST_INDEPENDENT_REVIEW_OF_CONFLICTING_EVIDENCE")
        elif state == "INSUFFICIENT_EVIDENCE":
            findings.append("NO_EVIDENCE_ITEMS_AVAILABLE")
            recommendations.append("COLLECT_TRACEABLE_EVIDENCE_BEFORE_CONCLUSION")
        elif state == "UNVERIFIED":
            findings.append("NO_VERIFIED_SUPPORT_OR_REFUTATION")
            recommendations.append("VERIFY_SOURCE_AND_LINEAGE_BEFORE_REASSESSMENT")
        elif state == "TENTATIVE":
            findings.append("SUPPORT_EXISTS_BUT_SOURCE_THRESHOLD_NOT_MET")
            recommendations.append("SEEK_ADDITIONAL_DECLARED_INDEPENDENT_SOURCES")
        elif state == "SUPPORTED":
            if len(set(support)) < 2:
                findings.append("STATE_SOURCE_COUNT_REQUIRES_REVIEW")
                recommendations.append("RECHECK_ASSESSMENT_CONFIGURATION_AND_SOURCE_GROUPS")
            else:
                findings.append("SUPPORT_THRESHOLD_REPORTED_AS_MET")
        elif state == "REFUTED":
            findings.append("VERIFIED_REFUTING_EVIDENCE_PRESENT")
            recommendations.append("REVIEW_REFUTING_EVIDENCE_AND_PROPOSITION_SCOPE")

        if current.get("contradictions_present") != (bool(support) and bool(refute)):
            findings.append("ASSESSMENT_CONTRADICTION_FLAG_INCONSISTENT")
            recommendations.append("RECOMPUTE_ASSESSMENT_FROM_EXPLICIT_EVIDENCE")

        if current["source_truth_authenticated"] is not False:
            findings.append("SOURCE_AUTHENTICITY_CLAIM_REQUIRES_EXTERNAL_VERIFICATION")
        if current.get("calibrated_probability") is not None:
            findings.append("CALIBRATED_PROBABILITY_PRESENT_WITHOUT_MODEL_CONTEXT")

        change_summary = None
        if comparison is not None:
            change_summary = {
                "previous_assessment_id": comparison["previous_assessment_id"],
                "current_assessment_id": comparison["current_assessment_id"],
                "state_changed": bool(comparison.get("state_changed")),
                "new_evidence_ids": sorted(set(comparison.get("new_evidence_ids", []))),
            }
            if change_summary["state_changed"]:
                findings.append("EPISTEMIC_STATE_CHANGED_SINCE_PREVIOUS_ASSESSMENT")
                recommendations.append("REVIEW_CAUSES_OF_STATE_TRANSITION")
            if not comparison.get("prior_assessment_preserved", False):
                findings.append("PRIOR_ASSESSMENT_PRESERVATION_NOT_CONFIRMED")

        normalized_reviews = []
        for index, review in enumerate(reviewer_decisions):
            if not isinstance(review, dict):
                raise ValueError("reviewer decision entries must be objects")
            if review.get("assessment_id") != current["assessment_id"]:
                raise ValueError("reviewer decision must reference the current assessment")
            reviewer_id = _text(review.get("reviewer_id"), "reviewer_id")
            decision = review.get("decision")
            if decision not in REVIEW_DECISIONS:
                raise ValueError("unsupported reviewer decision")
            reviewed_at = _timestamp(review.get("reviewed_at"), "reviewed_at")
            notes = review.get("notes", "")
            if not isinstance(notes, str) or len(notes) > 4000:
                raise ValueError("review notes must be text within 4000 characters")
            normalized_reviews.append({
                "assessment_id": current["assessment_id"],
                "reviewer_id": reviewer_id,
                "decision": decision,
                "reviewed_at": reviewed_at,
                "notes": notes,
            })
            if decision == "NEEDS_MORE_EVIDENCE":
                findings.append("REVIEWER_REQUESTED_MORE_EVIDENCE")
                recommendations.append("COLLECT_REQUESTED_EVIDENCE_AND_CREATE_NEW_ASSESSMENT")
            elif decision == "REJECT":
                findings.append("REVIEWER_REJECTED_ASSESSMENT")
                recommendations.append("PRESERVE_REJECTION_AND_REQUEST_REASONS_OR_REASSESSMENT")
            else:
                findings.append("REVIEWER_ACCEPTED_ASSESSMENT_FOR_REVIEW_PURPOSES")

        findings = sorted(set(findings))
        recommendations = sorted(set(recommendations))
        identity = {
            "schema": REFLECTION_SCHEMA,
            "proposition_id": current["proposition_id"],
            "assessment_id": current["assessment_id"],
            "previous_assessment_id": previous["assessment_id"] if previous else None,
            "reflected_at": reflected_at,
            "findings": findings,
            "recommendations": recommendations,
            "change_summary": change_summary,
            "reviewer_decisions": normalized_reviews,
        }
        return {
            **identity,
            "reflection_id": _digest(identity),
            "epistemic_state_reviewed": state,
            "source_truth_authenticated": False,
            "reviewer_identity_authenticated": False,
            "automatic_belief_update": False,
            "automatic_learning_performed": False,
            "learning_weights_changed": False,
            "prior_assessment_mutated": False,
            "external_actions_executed": False,
            "persistent_reflection_written": False,
            "owner_review_required": True,
            "limitations": [
                "Reflection is deterministic structural review, not consciousness or subjective introspection.",
                "The circuit only evaluates fields explicitly supplied by the caller.",
                "Reviewer IDs and decisions are caller-supplied and are not authenticated here.",
                "It does not independently verify source identity, publisher independence, or factual truth.",
                "Recommendations are proposals; no belief, rule, weight, or external system is changed.",
            ],
        }
