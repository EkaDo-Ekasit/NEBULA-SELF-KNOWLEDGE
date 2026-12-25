"""Evidence-grounded belief assessment for MINTRA.

"Belief" here means a revisable epistemic assessment of a proposition, not
consciousness, subjective conviction, or a claim that a statement is true.
Assessments are deterministic, provenance-aware, and non-persistent by default.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import hashlib
import json
import re
from typing import Sequence


SCHEMA = "nebula.mintra_belief_assessment/1"
MAX_CLAIM_CHARS = 4_000
MAX_EVIDENCE_ITEMS = 100
MAX_EVIDENCE_ID_CHARS = 512
MAX_SOURCE_ID_CHARS = 512
MAX_SUMMARY_CHARS = 8_000

RELATIONS = {"SUPPORTS", "REFUTES", "CONTEXT"}
EVIDENCE_STATUSES = {
    "SOURCE_VERIFIED",
    "STATIC_ANALYSIS_ONLY",
    "UNVALIDATED_STATIC_DECLARATION",
    "ALLOWLIST_DECLARATION_ONLY",
    "DECLARED_EVIDENCE_REFERENCE_ONLY",
    "SOURCE_UNVERIFIED",
    "SYNTHETIC_FIXTURE",
    "SIMULATION_ASSUMPTION",
    "NOT_AVAILABLE",
}
LINEAGE_STATUSES = {
    "NOT_ASSESSED",
    "REGISTERED_CONTENT_HASH_MATCH",
    "REGISTERED_CONTENT_HASH_MISMATCH",
    "NO_EXPLICIT_REGISTRY_BINDING",
    "REGISTRY_ENTRY_NOT_FOUND",
    "CONTENT_BYTES_NOT_SUPPLIED",
}
NON_FACTUAL_STATUSES = {
    "STATIC_ANALYSIS_ONLY",
    "UNVALIDATED_STATIC_DECLARATION",
    "ALLOWLIST_DECLARATION_ONLY",
    "DECLARED_EVIDENCE_REFERENCE_ONLY",
    "SOURCE_UNVERIFIED",
    "SYNTHETIC_FIXTURE",
    "SIMULATION_ASSUMPTION",
    "NOT_AVAILABLE",
}


def _text(value: object, field: str, maximum: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(f"{field} must be non-empty text within {maximum} characters")
    return value.strip()


def _timestamp(value: object) -> str:
    raw = _text(value, "observed_at", 128)
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("observed_at must be ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("observed_at must include a timezone offset")
    return parsed.isoformat()


def _digest(value: object) -> bool:
    return (
        isinstance(value, str) and len(value) == 64
        and re.fullmatch(r"[0-9a-f]{64}", value) is not None
    )


def _canonical_hash(value: dict) -> str:
    payload = json.dumps(
        value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


@dataclass(frozen=True)
class BeliefEvidence:
    evidence_id: str
    source_id: str
    relation: str
    evidence_status: str
    summary: str
    observed_at: str
    lineage_status: str = "NOT_ASSESSED"
    content_sha256: str | None = None

    def __post_init__(self) -> None:
        _text(self.evidence_id, "evidence_id", MAX_EVIDENCE_ID_CHARS)
        _text(self.source_id, "source_id", MAX_SOURCE_ID_CHARS)
        if self.relation not in RELATIONS:
            raise ValueError("relation must be SUPPORTS, REFUTES, or CONTEXT")
        if self.evidence_status not in EVIDENCE_STATUSES:
            raise ValueError("unsupported evidence_status")
        _text(self.summary, "summary", MAX_SUMMARY_CHARS)
        _timestamp(self.observed_at)
        if self.lineage_status not in LINEAGE_STATUSES:
            raise ValueError("unsupported lineage_status")
        if self.content_sha256 is not None and not _digest(self.content_sha256):
            raise ValueError("content_sha256 must be a lowercase SHA-256 digest")


@dataclass(frozen=True)
class MintraBeliefAssessment:
    schema: str
    proposition_id: str
    proposition: str
    epistemic_state: str
    assessment_id: str
    supporting_evidence_ids: tuple[str, ...]
    refuting_evidence_ids: tuple[str, ...]
    contextual_evidence_ids: tuple[str, ...]
    independent_supporting_sources: tuple[str, ...]
    independent_refuting_sources: tuple[str, ...]
    evidence_count: int
    verified_evidence_count: int
    hash_matched_evidence_count: int
    contradictions_present: bool
    source_truth_authenticated: bool
    calibrated_probability: None
    owner_review_required: bool
    limitations: tuple[str, ...]

    def to_dict(self) -> dict:
        return asdict(self)


def assess_belief(
    proposition: str,
    evidence: Sequence[BeliefEvidence | dict],
    *,
    minimum_independent_sources: int = 2,
) -> MintraBeliefAssessment:
    """Assess a proposition from explicit evidence; never infer missing evidence.

    SOURCE_VERIFIED is treated as a supplied status declaration. A local byte
    hash match establishes byte identity only, not source authenticity or truth.
    Distinct source_id values are counted as declared source groups, not
    independently authenticated publishers.
    """
    proposition = _text(proposition, "proposition", MAX_CLAIM_CHARS)
    if not isinstance(evidence, Sequence) or isinstance(evidence, (str, bytes)):
        raise ValueError("evidence must be a sequence")
    if len(evidence) > MAX_EVIDENCE_ITEMS:
        raise ValueError("too many evidence items")
    if (not isinstance(minimum_independent_sources, int)
            or isinstance(minimum_independent_sources, bool)
            or not 2 <= minimum_independent_sources <= 10):
        raise ValueError("minimum_independent_sources must be an integer from 2 to 10")

    normalized = []
    seen_ids = set()
    for item in evidence:
        if isinstance(item, dict):
            item = BeliefEvidence(**item)
        if not isinstance(item, BeliefEvidence):
            raise ValueError("each evidence item must be BeliefEvidence or a matching object")
        if item.evidence_id in seen_ids:
            raise ValueError("duplicate evidence_id; repeated references are not independent evidence")
        seen_ids.add(item.evidence_id)
        normalized.append(item)

    # Only explicitly SOURCE_VERIFIED items contribute to the primary
    # epistemic state. Hash matching is retained as a separate lineage fact.
    verified_support = [
        item for item in normalized
        if item.evidence_status == "SOURCE_VERIFIED" and item.relation == "SUPPORTS"
    ]
    verified_refute = [
        item for item in normalized
        if item.evidence_status == "SOURCE_VERIFIED" and item.relation == "REFUTES"
    ]
    support_sources = tuple(sorted({item.source_id for item in verified_support}))
    refute_sources = tuple(sorted({item.source_id for item in verified_refute}))
    conflicts = bool(verified_support and verified_refute)

    if conflicts:
        state = "CONTESTED"
    elif len(support_sources) >= minimum_independent_sources:
        state = "SUPPORTED"
    elif support_sources:
        state = "TENTATIVE"
    elif refute_sources:
        state = "REFUTED"
    elif normalized:
        state = "UNVERIFIED"
    else:
        state = "INSUFFICIENT_EVIDENCE"

    supporting_ids = tuple(sorted(item.evidence_id for item in normalized if item.relation == "SUPPORTS"))
    refuting_ids = tuple(sorted(item.evidence_id for item in normalized if item.relation == "REFUTES"))
    contextual_ids = tuple(sorted(item.evidence_id for item in normalized if item.relation == "CONTEXT"))
    identity = {
        "schema": SCHEMA,
        "proposition": proposition,
        "evidence": [
            {
                "evidence_id": item.evidence_id,
                "source_id": item.source_id,
                "relation": item.relation,
                "evidence_status": item.evidence_status,
                "observed_at": _timestamp(item.observed_at),
                "lineage_status": item.lineage_status,
                "content_sha256": item.content_sha256,
            }
            for item in sorted(normalized, key=lambda entry: entry.evidence_id)
        ],
        "minimum_independent_sources": minimum_independent_sources,
        "epistemic_state": state,
    }
    proposition_id = _canonical_hash({"proposition": proposition})
    assessment_id = _canonical_hash(identity)
    hash_matches = sum(
        item.lineage_status == "REGISTERED_CONTENT_HASH_MATCH"
        for item in normalized
    )
    return MintraBeliefAssessment(
        schema=SCHEMA,
        proposition_id=proposition_id,
        proposition=proposition,
        epistemic_state=state,
        assessment_id=assessment_id,
        supporting_evidence_ids=supporting_ids,
        refuting_evidence_ids=refuting_ids,
        contextual_evidence_ids=contextual_ids,
        independent_supporting_sources=support_sources,
        independent_refuting_sources=refute_sources,
        evidence_count=len(normalized),
        verified_evidence_count=len(verified_support) + len(verified_refute),
        hash_matched_evidence_count=hash_matches,
        contradictions_present=conflicts,
        source_truth_authenticated=False,
        calibrated_probability=None,
        owner_review_required=True,
        limitations=(
            "This is an evidence-grounded epistemic assessment, not consciousness or subjective belief.",
            "SOURCE_VERIFIED is a supplied status and is not independently authenticated by this circuit.",
            "A registered content hash match proves byte identity only within the stated registry scope, not source authenticity or factual truth.",
            "Distinct source_id values are caller-declared source groups; publisher independence is not independently established.",
            "Unverified, synthetic, simulation, and declaration-only evidence is retained but does not establish support or refutation.",
            "No numeric probability is produced because no calibrated statistical model is supplied.",
            "The assessment is computed in memory only; it does not persist memory, alter learning weights, or execute actions.",
            "New evidence requires a new assessment; prior assessments are not overwritten by this module.",
        ),
    )


def compare_belief_assessments(
    previous: MintraBeliefAssessment | dict,
    current: MintraBeliefAssessment | dict,
) -> dict:
    """Describe an explicit reassessment without overwriting either assessment."""
    old = previous.to_dict() if isinstance(previous, MintraBeliefAssessment) else previous
    new = current.to_dict() if isinstance(current, MintraBeliefAssessment) else current
    if not isinstance(old, dict) or not isinstance(new, dict):
        raise ValueError("both assessments must be objects")
    if old.get("schema") != SCHEMA or new.get("schema") != SCHEMA:
        raise ValueError("unsupported belief assessment schema")
    if old.get("proposition_id") != new.get("proposition_id"):
        raise ValueError("assessments must refer to the same proposition")
    return {
        "schema": "nebula.mintra_belief_change/1",
        "proposition_id": new["proposition_id"],
        "previous_assessment_id": old["assessment_id"],
        "current_assessment_id": new["assessment_id"],
        "previous_state": old["epistemic_state"],
        "current_state": new["epistemic_state"],
        "state_changed": old["epistemic_state"] != new["epistemic_state"],
        "new_evidence_ids": sorted(
            (
                set(new.get("supporting_evidence_ids", ()))
                | set(new.get("refuting_evidence_ids", ()))
                | set(new.get("contextual_evidence_ids", ()))
            ) - (
                set(old.get("supporting_evidence_ids", ()))
                | set(old.get("refuting_evidence_ids", ()))
                | set(old.get("contextual_evidence_ids", ()))
            )
        ),
        "prior_assessment_preserved": True,
        "automatic_belief_update": False,
        "owner_review_required": True,
    }
