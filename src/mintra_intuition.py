"""Deterministic, evidence-bounded MINTRA intuition circuit.

"Intuition" here means early-warning pattern triage over explicit observations.
It is not consciousness, a probability of truth, a learned model, or autonomous
decision-making. The circuit is deterministic, stateless, and read-only.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any


SEVERITY_POINTS = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 5}
EVIDENCE_MULTIPLIERS = {
    "SOURCE_VERIFIED": 1.0,
    "STATIC_ANALYSIS_ONLY": 0.75,
    "ALLOWLIST_DECLARATION_ONLY": 0.5,
    "DECLARED_EVIDENCE_REFERENCE_ONLY": 0.5,
    "UNVALIDATED_STATIC_DECLARATION": 0.35,
    "SOURCE_UNVERIFIED": 0.25,
    "SYNTHETIC_FIXTURE": 0.1,
    "SIMULATION_ASSUMPTION": 0.1,
    "NOT_AVAILABLE": 0.0,
}
SIGNAL_CATEGORIES = {"CHANGE", "ANOMALY", "CONFLICT", "GAP", "DEPENDENCY"}


def analyze_intuition_signals(observations: list[dict[str, Any]]) -> dict:
    """Create a deterministic early-warning assessment from caller-supplied signals.

    Each observation requires signal_id, category, severity, evidence_status,
    summary, and evidence_ids (a list of strings). Scores are transparent
    triage points, not probabilities, truth scores, or scientific measurements.
    No persistence, network access, source verification, or action is performed.
    """
    if not isinstance(observations, list):
        raise ValueError("observations must be a list of objects")

    normalized: list[dict] = []
    seen_ids: set[str] = set()
    for index, item in enumerate(observations):
        if not isinstance(item, dict):
            raise ValueError(f"observation at index {index} must be an object")
        signal_id = item.get("signal_id")
        category = item.get("category")
        severity = item.get("severity")
        evidence_status = item.get("evidence_status")
        summary = item.get("summary")
        evidence_ids = item.get("evidence_ids")
        if not isinstance(signal_id, str) or not signal_id.strip():
            raise ValueError("signal_id must be a non-empty string")
        if signal_id in seen_ids:
            raise ValueError(f"duplicate signal_id: {signal_id}")
        seen_ids.add(signal_id)
        if category not in SIGNAL_CATEGORIES:
            raise ValueError(f"unsupported signal category for {signal_id}")
        if severity not in SEVERITY_POINTS:
            raise ValueError(f"unsupported severity for {signal_id}")
        if evidence_status not in EVIDENCE_MULTIPLIERS:
            raise ValueError(f"unsupported evidence_status for {signal_id}")
        if not isinstance(summary, str) or not summary.strip():
            raise ValueError(f"summary is required for {signal_id}")
        if (not isinstance(evidence_ids, list)
                or any(not isinstance(value, str) or not value.strip()
                       for value in evidence_ids)):
            raise ValueError(f"evidence_ids must be a list of non-empty strings for {signal_id}")
        if len(set(evidence_ids)) != len(evidence_ids):
            raise ValueError(f"duplicate evidence_ids for {signal_id}")

        multiplier = EVIDENCE_MULTIPLIERS[evidence_status]
        points = round(SEVERITY_POINTS[severity] * multiplier, 2)
        normalized.append({
            "signal_id": signal_id,
            "category": category,
            "severity": severity,
            "evidence_status": evidence_status,
            "evidence_ids": sorted(evidence_ids),
            "summary": summary.strip(),
            "triage_points": points,
        })

    normalized.sort(key=lambda row: row["signal_id"])
    total_points = round(sum(row["triage_points"] for row in normalized), 2)
    verified_critical = any(
        row["severity"] == "CRITICAL" and row["evidence_status"] == "SOURCE_VERIFIED"
        for row in normalized
    )
    verified_conflict = any(
        row["category"] == "CONFLICT" and row["evidence_status"] == "SOURCE_VERIFIED"
        for row in normalized
    )
    any_critical = any(row["severity"] == "CRITICAL" for row in normalized)
    any_conflict = any(row["category"] == "CONFLICT" for row in normalized)
    verified_high_anomaly = any(
        row["category"] == "ANOMALY" and row["severity"] in {"HIGH", "CRITICAL"}
        and row["evidence_status"] == "SOURCE_VERIFIED"
        for row in normalized
    )

    if verified_critical or verified_conflict:
        decision = "HOLD_AND_ESCALATE"
        rationale = "A critical verified signal or verified evidence conflict requires human review."
    elif any_critical or any_conflict or verified_high_anomaly or total_points >= 5:
        decision = "REVIEW_REQUIRED"
        rationale = "Signals cross a deterministic review threshold; no conclusion is asserted."
    elif normalized:
        decision = "MONITOR"
        rationale = "Signals are present but do not cross the review threshold."
    else:
        decision = "INSUFFICIENT_SIGNAL"
        rationale = "No observations were supplied; absence of signals is not evidence of safety."

    identity = {
        "schema": "nebula.mintra_intuition_assessment/1",
        "decision": decision,
        "signal_ids": [row["signal_id"] for row in normalized],
        "triage_points": total_points,
    }
    canonical = json.dumps(identity, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return {
        **identity,
        "assessment_id": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        "signal_count": len(normalized),
        "signals": normalized,
        "rationale": rationale,
        "interpretation": "DETERMINISTIC_EARLY_WARNING_NOT_PROBABILITY_NOT_TRUTH",
        "owner_review_required": decision in {"HOLD_AND_ESCALATE", "REVIEW_REQUIRED"},
        "autonomous_decision_authorized": False,
        "execution_enabled": False,
        "external_actions_executed": False,
        "persistent_memory_written": False,
        "source_verification_performed": False,
        "limitations": [
            "Triage points are transparent rule weights, not calibrated probabilities or scientific measurements.",
            "SOURCE_VERIFIED is trusted as a caller-supplied label; this function does not authenticate evidence.",
            "A signal summary is supplied text and is not independently fact-checked.",
            "No observations may mean missing input, not absence of risk.",
            "This circuit is stateless and does not learn from prior runs.",
        ],
    }


def analyze_repository_review_intuition(workflow: dict[str, Any]) -> dict:
    """Feed an existing MINTRA repository-review workflow into the intuition circuit.

    Only findings and review-task references already present in the supplied
    workflow are consumed. This adapter does not read repositories, verify
    sources, persist assessments, or execute review tasks.
    """
    if not isinstance(workflow, dict):
        raise ValueError("workflow must be an object")
    if workflow.get("schema") != "nebula.mintra_repository_review/1":
        raise ValueError("unsupported MINTRA repository review workflow schema")
    report = workflow.get("intelligence_report")
    plan = workflow.get("review_plan")
    if not isinstance(report, dict) or report.get("schema") != "nebula.mintra_intelligence_report/1":
        raise ValueError("workflow must contain a supported intelligence report")
    if not isinstance(plan, dict) or plan.get("schema") != "nebula.mintra_review_plan/1":
        raise ValueError("workflow must contain a supported review plan")
    findings = report.get("findings")
    tasks = plan.get("tasks")
    if not isinstance(findings, list) or any(not isinstance(row, dict) for row in findings):
        raise ValueError("intelligence report findings must be a list of objects")
    if not isinstance(tasks, list) or any(not isinstance(row, dict) for row in tasks):
        raise ValueError("review plan tasks must be a list of objects")

    task_refs: dict[str, list[dict[str, str]]] = {}
    for task in tasks:
        finding = task.get("finding")
        task_id = task.get("task_id")
        task_type = task.get("task_type")
        priority = task.get("priority")
        if not all(isinstance(value, str) and value.strip()
                   for value in (finding, task_id, task_type, priority)):
            raise ValueError("review task is missing a valid finding or task reference")
        if priority not in {"LOW", "MEDIUM", "HIGH"}:
            raise ValueError("review task has an unsupported priority")
        task_refs.setdefault(finding, []).append({
            "task_id": task_id, "task_type": task_type, "priority": priority,
        })

    mapping = {
        "UNRESOLVED_STATIC_IMPORTS": ("DEPENDENCY", "MEDIUM"),
        "AMBIGUOUS_LOCAL_IMPORT_MATCHES": ("CONFLICT", "MEDIUM"),
        "UNVALIDATED_STATIC_DECLARATIONS": ("GAP", "MEDIUM"),
        "DECLARED_REPOSITORY_RELATIONSHIPS": ("GAP", "HIGH"),
    }
    observations = []
    for index, finding in enumerate(findings):
        name = finding.get("finding")
        count = finding.get("count")
        status = finding.get("evidence_status")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("each finding requires a non-empty finding name")
        if isinstance(count, bool) or not isinstance(count, int) or count <= 0:
            raise ValueError(f"finding {name} must have a positive integer count")
        if status not in EVIDENCE_MULTIPLIERS:
            raise ValueError(f"finding {name} has an unsupported evidence status")
        category, default_severity = mapping.get(name, ("ANOMALY", "HIGH"))
        linked_tasks = sorted(task_refs.get(name, []), key=lambda row: row["task_id"])
        priority_severities = [row["priority"] for row in linked_tasks]
        severity = (
            "HIGH" if "HIGH" in priority_severities else
            "MEDIUM" if "MEDIUM" in priority_severities else
            "LOW" if "LOW" in priority_severities else default_severity
        )
        identity = {"finding": name, "count": count, "evidence_status": status, "index": index}
        canonical = json.dumps(identity, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        signal_id = "repository-review:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        meaning = finding.get("meaning")
        summary = meaning.strip() if isinstance(meaning, str) and meaning.strip() else (
            f"Repository review reported {name} with count {count}."
        )
        observations.append({
            "signal_id": signal_id,
            "category": category,
            "severity": severity,
            "evidence_status": status,
            "summary": summary,
            "evidence_ids": [],
        })

    assessment = analyze_intuition_signals(observations)
    return {
        **assessment,
        "integration_schema": "nebula.mintra_repository_review_intuition/1",
        "source_workflow_id": workflow.get("workflow_id"),
        "source_report_schema": report["schema"],
        "source_review_plan_id": plan.get("plan_id"),
        "review_task_reference_count": len(tasks),
        "review_task_references_are_evidence": False,
        "source_verification_performed": False,
        "persistent_memory_written": False,
        "execution_enabled": False,
        "external_actions_executed": False,
        "limitations": assessment["limitations"] + [
            "This adapter consumes only findings already present in the supplied workflow.",
            "Review task IDs are planning references, not source evidence or proof of task completion.",
            "Findings without direct evidence references remain evidence_ids=[]; no references are invented.",
            "The adapter does not fetch repository state, verify source claims, or learn/calibrate from outcomes.",
        ],
    }
