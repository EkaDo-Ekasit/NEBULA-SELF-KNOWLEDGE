"""Reviewed self-learning for discovering authorized external search access paths.

This module ranks explicitly supplied source-catalog entries and records
human-reviewed outcomes through MINTRA's existing append-only learning ledger.
It does not crawl, probe endpoints, discover credentials, bypass authentication,
or enable adapters.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import hashlib
import json
from typing import Protocol, Sequence
from urllib.parse import urlparse


MAX_CATALOG_ENTRIES = 100
MAX_TEXT = 500
ACCESS_METHODS = {"PUBLIC_HTTP", "OFFICIAL_API", "RSS_ATOM", "SEARCH_PROVIDER_ADAPTER"}
AUTH_MODES = {"NONE", "HOST_MANAGED_API_KEY", "HOST_MANAGED_OAUTH"}
REVIEW_STATUSES = {"REVIEWED", "NOT_REVIEWED", "REJECTED"}
REVIEW_OUTCOMES = {
    "CONFIRMED_USEFUL": "CONFIRMED_USEFUL",
    "ACCESS_FAILED": "FALSE_POSITIVE",
    "INCONCLUSIVE": "INCONCLUSIVE",
}


class ReviewedLearningAgent(Protocol):
    def record_learning_feedback(self, **feedback) -> dict: ...
    def propose_learning_from_experience(self, *, minimum_observations: int = 3) -> dict: ...


@dataclass(frozen=True)
class SearchAccessCandidate:
    source_id: str
    display_name: str
    endpoint_url: str
    documentation_url: str
    access_method: str
    auth_mode: str
    capabilities: tuple[str, ...]
    terms_status: str
    host_adapter_available: bool
    enabled_by_owner: bool

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class SearchAccessPlan:
    schema: str
    plan_id: str
    candidates: tuple[dict, ...]
    discovery_mode: str
    endpoints_probed: bool
    credentials_accessed: bool
    adapters_enabled: bool
    owner_review_required: bool
    limitations: tuple[str, ...]

    def to_dict(self) -> dict:
        return asdict(self)


def _text(value: object, name: str, maximum: int = MAX_TEXT) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(f"{name} must be non-empty text within {maximum} characters")
    return value.strip()


def _https_url(value: object, name: str) -> str:
    url = _text(value, name, 4_000)
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError(f"{name} must be an absolute HTTPS URL without embedded credentials")
    return url


def _canonical(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _digest(value: dict) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _aware_time(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("recorded_at must be a timezone-aware ISO-8601 timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("recorded_at must include a timezone offset")
    return parsed.isoformat()


def normalize_search_source_catalog(catalog: Sequence[dict]) -> tuple[SearchAccessCandidate, ...]:
    """Validate a host-supplied source catalog; never discover or contact endpoints."""
    if isinstance(catalog, (str, bytes)) or not isinstance(catalog, Sequence):
        raise ValueError("catalog must be a sequence of source manifest objects")
    if len(catalog) > MAX_CATALOG_ENTRIES:
        raise ValueError(f"catalog cannot exceed {MAX_CATALOG_ENTRIES} entries")

    normalized = []
    seen = set()
    for raw in catalog:
        if not isinstance(raw, dict):
            raise ValueError("each source manifest must be an object")
        source_id = _text(raw.get("source_id"), "source_id", 256)
        if source_id in seen:
            raise ValueError("duplicate source_id in catalog")
        seen.add(source_id)

        access_method = raw.get("access_method")
        if access_method not in ACCESS_METHODS:
            raise ValueError("unsupported access_method")
        auth_mode = raw.get("auth_mode")
        if auth_mode not in AUTH_MODES:
            raise ValueError("unsupported auth_mode")
        terms_status = raw.get("terms_status")
        if terms_status not in REVIEW_STATUSES:
            raise ValueError("unsupported terms_status")
        capabilities = raw.get("capabilities")
        if (not isinstance(capabilities, list) or not capabilities
                or any(not isinstance(item, str) or not item.strip() for item in capabilities)
                or len(set(capabilities)) != len(capabilities)):
            raise ValueError("capabilities must be a non-empty list of unique strings")
        for flag in ("host_adapter_available", "enabled_by_owner"):
            if type(raw.get(flag)) is not bool:
                raise ValueError(f"{flag} must be an explicit boolean")

        normalized.append(SearchAccessCandidate(
            source_id=source_id,
            display_name=_text(raw.get("display_name"), "display_name"),
            endpoint_url=_https_url(raw.get("endpoint_url"), "endpoint_url"),
            documentation_url=_https_url(raw.get("documentation_url"), "documentation_url"),
            access_method=access_method,
            auth_mode=auth_mode,
            capabilities=tuple(sorted(set(capabilities))),
            terms_status=terms_status,
            host_adapter_available=raw["host_adapter_available"],
            enabled_by_owner=raw["enabled_by_owner"],
        ))
    return tuple(normalized)


def discover_search_access_paths(
    catalog: Sequence[dict],
    *,
    required_capabilities: Sequence[str] = ("WEB_SEARCH",),
) -> SearchAccessPlan:
    """Rank access paths from a supplied catalog using explicit readiness facts.

    This is catalog discovery, not network endpoint discovery. No URL is fetched,
    DNS-resolved, scanned, or probed. A candidate is never enabled by this method.
    """
    if (not isinstance(required_capabilities, Sequence)
            or isinstance(required_capabilities, (str, bytes))
            or not required_capabilities
            or any(not isinstance(x, str) or not x.strip() for x in required_capabilities)):
        raise ValueError("required_capabilities must be a non-empty sequence of strings")

    entries = normalize_search_source_catalog(catalog)
    required = set(required_capabilities)
    candidates = []
    for entry in entries:
        missing = sorted(required - set(entry.capabilities))
        if missing:
            continue
        blockers = []
        if entry.terms_status != "REVIEWED":
            blockers.append("TERMS_REVIEW_REQUIRED")
        if not entry.enabled_by_owner:
            blockers.append("OWNER_ENABLEMENT_REQUIRED")
        if not entry.host_adapter_available:
            blockers.append("HOST_ADAPTER_REQUIRED")

        readiness = (
            "READY_FOR_EXPLICIT_HOST_CONNECTION" if not blockers
            else "CANDIDATE_REQUIRES_REVIEW_OR_CONFIGURATION"
        )
        candidates.append({
            **entry.to_dict(),
            "readiness": readiness,
            "blockers": blockers,
            "credential_handling": (
                "NO_CREDENTIAL_REQUIRED" if entry.auth_mode == "NONE"
                else "CREDENTIAL_MUST_REMAIN_IN_HOST_SECRET_STORE"
            ),
            "connection_attempted": False,
            "owner_enablement_changed": False,
        })

    # Deterministic readiness ordering; no success score is fabricated.
    candidates.sort(key=lambda item: (
        bool(item["blockers"]),
        item["auth_mode"] != "NONE",
        item["access_method"],
        item["source_id"],
    ))
    identity = {
        "schema": "nebula.mintra_search_access_plan/1",
        "required_capabilities": sorted(required),
        "candidates": candidates,
    }
    return SearchAccessPlan(
        schema=identity["schema"],
        plan_id=_digest(identity),
        candidates=tuple(candidates),
        discovery_mode="SUPPLIED_CATALOG_ONLY",
        endpoints_probed=False,
        credentials_accessed=False,
        adapters_enabled=False,
        owner_review_required=True,
        limitations=(
            "Only source manifests supplied by the host are considered; this module does not search the internet for new providers.",
            "Endpoint and documentation URLs are syntax-checked only; reachability, ownership, TLS behavior, and content are not verified.",
            "Terms status, adapter availability, and owner enablement are caller-supplied declarations.",
            "API keys and OAuth tokens are never accepted or stored; the host must manage secrets and authentication.",
            "Readiness is a configuration checklist, not a measured reliability score.",
        ),
    )


def record_reviewed_search_access_outcome(
    agent: ReviewedLearningAgent,
    plan: SearchAccessPlan | dict,
    *,
    source_id: str,
    outcome: str,
    evidence_ids: list[str],
    reviewer_id: str,
    recorded_at: str,
) -> dict:
    """Append a human-reviewed access result and return owner-reviewable learning proposals."""
    if not callable(getattr(agent, "record_learning_feedback", None)):
        raise TypeError("agent must expose MINTRA's reviewed learning interface")
    plan_data = plan.to_dict() if isinstance(plan, SearchAccessPlan) else plan
    if not isinstance(plan_data, dict) or plan_data.get("schema") != "nebula.mintra_search_access_plan/1":
        raise ValueError("unsupported search access plan")
    plan_id = plan_data.get("plan_id")
    if not isinstance(plan_id, str) or len(plan_id) != 64 or any(c not in "0123456789abcdef" for c in plan_id):
        raise ValueError("plan_id must be a lowercase SHA-256 digest")
    matches = [item for item in plan_data.get("candidates", [])
               if isinstance(item, dict) and item.get("source_id") == source_id]
    if len(matches) != 1:
        raise ValueError("source_id must identify exactly one candidate in the plan")
    if outcome not in REVIEW_OUTCOMES:
        raise ValueError("outcome must be CONFIRMED_USEFUL, ACCESS_FAILED, or INCONCLUSIVE")
    if (not isinstance(evidence_ids, list) or not evidence_ids
            or any(not isinstance(item, str) or not item.strip() for item in evidence_ids)
            or len(set(evidence_ids)) != len(evidence_ids)):
        raise ValueError("evidence_ids must be a non-empty list of unique source evidence references")
    reviewer_id = _text(reviewer_id, "reviewer_id", 256)
    recorded_at = _aware_time(recorded_at)

    candidate = matches[0]
    pattern_identity = {
        "source_id": source_id,
        "access_method": candidate.get("access_method"),
        "auth_mode": candidate.get("auth_mode"),
        "capabilities": sorted(candidate.get("capabilities", [])),
    }
    pattern_key = "search-access:" + _digest(pattern_identity)
    assessment_id = _digest({
        "plan_id": plan_id,
        "source_id": source_id,
        "outcome": outcome,
        "evidence_ids": sorted(evidence_ids),
    })
    feedback = agent.record_learning_feedback(
        pattern_key=pattern_key,
        assessment_id=assessment_id,
        outcome=REVIEW_OUTCOMES[outcome],
        evidence_ids=sorted(evidence_ids),
        reviewer_id=reviewer_id,
        recorded_at=recorded_at,
    )
    learning = agent.propose_learning_from_experience(minimum_observations=3)
    return {
        "schema": "nebula.mintra_search_access_learning/1",
        "source_id": source_id,
        "pattern_key": pattern_key,
        "reviewed_outcome": outcome,
        "feedback": feedback,
        "learning_proposals": learning,
        "reviewer_feedback_explicit": True,
        "append_only_ledger_used": True,
        "source_evidence_ids_preserved": sorted(evidence_ids),
        "access_path_automatically_changed": False,
        "credentials_discovered_or_stored": False,
        "adapters_enabled": False,
        "external_actions_executed": False,
        "limitations": (
            "Reviewer identity and outcome are caller assertions unless authenticated by the host.",
            "Evidence IDs are references; the learning ledger does not authenticate their source content.",
            "Learning proposals are heuristic counts and require owner review before any configuration change.",
            "No endpoint is contacted and no provider configuration, credentials, or model weights are changed.",
        ),
    }


class MintraSearchSourceLearning:
    """Agent-bound facade for MINTRA's reviewed search-source learning workflow."""

    def __init__(self, agent: ReviewedLearningAgent) -> None:
        if not callable(getattr(agent, "record_learning_feedback", None)):
            raise TypeError("agent must expose MINTRA's reviewed learning interface")
        if not callable(getattr(agent, "propose_learning_from_experience", None)):
            raise TypeError("agent must expose MINTRA's learning proposal interface")
        self.agent = agent

    def discover(self, catalog: Sequence[dict], *,
                 required_capabilities: Sequence[str] = ("WEB_SEARCH",)) -> SearchAccessPlan:
        return discover_search_access_paths(
            catalog, required_capabilities=required_capabilities
        )

    def record_reviewed_outcome(self, plan: SearchAccessPlan | dict, **review: object) -> dict:
        return record_reviewed_search_access_outcome(self.agent, plan, **review)
