"""Evidence lineage checks for MINTRA assessments.

This module consumes explicit evidence-to-registry bindings and the existing
NEBULA code_registry.record/1 shape. It verifies supplied bytes against the
registered local-file digest; it does not fetch or authenticate remote sources.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any, Iterable


REGISTRY_SCHEMA = "nebula.code_registry.record/1"
REPORT_SCHEMA = "nebula.mintra_evidence_lineage_report/1"


def _canonical(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _is_sha256(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(char in "0123456789abcdef" for char in value)
    )


def _validate_registry_record(record: Any) -> None:
    if not isinstance(record, dict):
        raise ValueError("registry record must be an object")
    if record.get("schema") != REGISTRY_SCHEMA:
        raise ValueError("unsupported registry record schema")
    path = record.get("path")
    if not isinstance(path, str) or not path.strip():
        raise ValueError("registry record path must be a non-empty string")
    if path.startswith("/") or "\\" in path or ".." in path.split("/"):
        raise ValueError("registry record path must be a normalized relative path")
    if not _is_sha256(record.get("sha256")):
        raise ValueError("registry record sha256 must be a lowercase SHA-256 digest")
    size = record.get("size_bytes")
    if isinstance(size, bool) or not isinstance(size, int) or size < 0:
        raise ValueError("registry record size_bytes must be a non-negative integer")
    observed_at = record.get("observed_at")
    if not isinstance(observed_at, str) or not observed_at.strip():
        raise ValueError("registry record observed_at is required")
    parsed = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("registry record observed_at must include a timezone offset")
    if record.get("verification_scope") != "LOCAL_FILE_BYTES_ONLY":
        raise ValueError("registry record has an unsupported verification scope")
    if record.get("evidence_status") != "SOURCE_VERIFIED":
        raise ValueError("registry record is not marked SOURCE_VERIFIED")


def assess_evidence_lineage(
    evidence_ids: Iterable[str],
    registry_records: Iterable[dict],
    evidence_bindings: Iterable[dict],
    evidence_bytes_by_id: dict[str, bytes],
) -> dict:
    """Compare explicitly bound evidence bytes with registered local-file digests.

    Each binding has exactly the conceptual fields evidence_id and registry_path.
    No implicit mapping from an evidence ID to a path is attempted.
    """
    if isinstance(evidence_ids, (str, bytes)):
        raise ValueError("evidence_ids must be an iterable of identifiers")
    ids = list(evidence_ids)
    if any(not isinstance(item, str) or not item.strip() for item in ids):
        raise ValueError("evidence_ids must contain non-empty strings")
    if len(set(ids)) != len(ids):
        raise ValueError("evidence_ids must not contain duplicates")
    if not isinstance(evidence_bytes_by_id, dict):
        raise ValueError("evidence_bytes_by_id must be an object")

    records_by_path: dict[str, dict] = {}
    for record in registry_records:
        _validate_registry_record(record)
        path = record["path"]
        if path in records_by_path:
            raise ValueError("registry contains duplicate paths")
        records_by_path[path] = record

    bindings_by_id: dict[str, str] = {}
    for binding in evidence_bindings:
        if not isinstance(binding, dict):
            raise ValueError("each evidence binding must be an object")
        evidence_id = binding.get("evidence_id")
        registry_path = binding.get("registry_path")
        if not isinstance(evidence_id, str) or not evidence_id.strip():
            raise ValueError("binding evidence_id must be a non-empty string")
        if not isinstance(registry_path, str) or not registry_path.strip():
            raise ValueError("binding registry_path must be a non-empty string")
        if evidence_id in bindings_by_id:
            raise ValueError("duplicate evidence_id binding")
        bindings_by_id[evidence_id] = registry_path

    results = []
    for evidence_id in sorted(ids):
        registry_path = bindings_by_id.get(evidence_id)
        if registry_path is None:
            status = "NO_EXPLICIT_REGISTRY_BINDING"
            expected_digest = None
            actual_digest = None
        elif registry_path not in records_by_path:
            status = "REGISTRY_ENTRY_NOT_FOUND"
            expected_digest = None
            actual_digest = None
        else:
            record = records_by_path[registry_path]
            expected_digest = record["sha256"]
            raw = evidence_bytes_by_id.get(evidence_id)
            if raw is None:
                status = "CONTENT_BYTES_NOT_SUPPLIED"
                actual_digest = None
            elif not isinstance(raw, bytes):
                raise ValueError("evidence content must be bytes")
            else:
                actual_digest = hashlib.sha256(raw).hexdigest()
                status = (
                    "REGISTERED_CONTENT_HASH_MATCH"
                    if actual_digest == expected_digest
                    else "REGISTERED_CONTENT_HASH_MISMATCH"
                )
                if len(raw) != record["size_bytes"] and status == "REGISTERED_CONTENT_HASH_MATCH":
                    raise ValueError("registry size_bytes conflicts with matching content digest")

        results.append({
            "evidence_id": evidence_id,
            "registry_path": registry_path,
            "status": status,
            "expected_sha256": expected_digest,
            "observed_sha256": actual_digest,
        })

    counts: dict[str, int] = {}
    for item in results:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    identity = {
        "schema": REPORT_SCHEMA,
        "results": results,
        "status_counts": dict(sorted(counts.items())),
    }
    report_id = hashlib.sha256(_canonical(identity).encode("utf-8")).hexdigest()
    return {
        **identity,
        "report_id": report_id,
        "all_evidence_hashes_match": bool(results) and all(
            item["status"] == "REGISTERED_CONTENT_HASH_MATCH" for item in results
        ),
        "registry_reference_integrity_checked": True,
        "source_authenticity_verified": False,
        "source_truth_verified": False,
        "remote_source_fetched": False,
        "persistent_event_written": False,
        "append_only_persistence_required": True,
        "limitations": [
            "Evidence-to-path relationships must be supplied explicitly; no identifier inference is performed.",
            "The registry schema records local file bytes and does not authenticate a publisher or remote source.",
            "A matching SHA-256 digest establishes byte consistency only, not authorship, completeness, relevance, or truth.",
            "The caller supplies registry records and evidence bytes; this function does not fetch external sources.",
            "The report is returned in memory; a separately authorized append-only ledger integration is required for persistence.",
        ],
    }
