"""Evidence-bound, allowlist-only repository relationship inventory.

This module reads a local JSONL manifest. It does not contact GitHub, enumerate
repositories, clone content, or infer relationships from names or metadata.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
RELATIONSHIP_STATUSES = {
    "VERIFIED", "COMPANY_REPORTED", "HISTORICAL_LINK", "UNVERIFIED_CLAIM"
}


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(str(path))
    records = []
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
                if not isinstance(item, dict):
                    raise ValueError("record must be an object")
                records.append(item)
            except (json.JSONDecodeError, ValueError) as exc:
                raise ValueError(f"Invalid JSONL at line {line_number}") from exc
    return records


def build_repository_inventory(records: list[dict]) -> dict:
    """Validate explicit repository allowlist records and declared evidence links."""
    repositories: dict[str, dict] = {}
    for index, record in enumerate(records, 1):
        full_name = record.get("full_name")
        if not isinstance(full_name, str) or not REPOSITORY_PATTERN.fullmatch(full_name):
            raise ValueError(f"Record {index}: invalid owner/repository full_name")
        if full_name in repositories:
            raise ValueError(f"Record {index}: duplicate repository {full_name}")
        if record.get("access") != "READ_ONLY":
            raise ValueError(f"Record {index}: access must be READ_ONLY")
        if record.get("allowlisted") is not True:
            raise ValueError(f"Record {index}: repository is not explicitly allowlisted")
        repositories[full_name] = record

    entries = []
    relationships = []
    for full_name in sorted(repositories):
        record = repositories[full_name]
        entries.append({
            "full_name": full_name,
            "access": "READ_ONLY",
            "allowlisted": True,
            "repository_role": record.get("repository_role"),
            "evidence_status": "ALLOWLIST_DECLARATION_ONLY",
        })
        declared = record.get("relationships", [])
        if not isinstance(declared, list):
            raise ValueError(f"{full_name}: relationships must be a list")
        for relation_index, relation in enumerate(declared, 1):
            if not isinstance(relation, dict):
                raise ValueError(f"{full_name}: relationship {relation_index} must be an object")
            target = relation.get("target")
            relation_type = relation.get("relationship_type")
            status = relation.get("status")
            evidence_ids = relation.get("evidence_ids")
            if target not in repositories:
                raise ValueError(f"{full_name}: target is not in the explicit allowlist: {target}")
            if not isinstance(relation_type, str) or not relation_type.strip():
                raise ValueError(f"{full_name}: relationship_type is required")
            if status not in RELATIONSHIP_STATUSES:
                raise ValueError(f"{full_name}: unsupported relationship status")
            if not isinstance(evidence_ids, list) or not evidence_ids or any(
                not isinstance(item, str) or not item.strip() for item in evidence_ids
            ):
                raise ValueError(f"{full_name}: at least one evidence_id is required")
            identity = "\0".join([
                full_name, target, relation_type, status, *sorted(evidence_ids)
            ]).encode("utf-8")
            relationships.append({
                "relationship_id": hashlib.sha256(identity).hexdigest(),
                "source": full_name,
                "target": target,
                "relationship_type": relation_type,
                "status": status,
                "evidence_ids": sorted(set(evidence_ids)),
                "evidence_status": "DECLARED_EVIDENCE_REFERENCE_ONLY",
                "ownership_verified": False,
            })

    relationships.sort(key=lambda item: (
        item["source"], item["target"], item["relationship_type"], item["relationship_id"]
    ))
    return {
        "schema": "nebula.repository_inventory/1",
        "repository_count": len(entries),
        "relationship_count": len(relationships),
        "repositories": entries,
        "relationships": relationships,
        "limitations": [
            "Only repositories explicitly present in the local allowlist are represented.",
            "No GitHub API, remote enumeration, cloning, or repository content scan is performed.",
            "Relationship edges are copied only from explicit manifest declarations; names and similarity never create edges.",
            "Evidence IDs are references, not independently verified source documents.",
            "No ownership, control, affiliation, access permission, or runtime capability is inferred.",
            "READ_ONLY is a declared operating policy, not a live permission audit.",
        ],
    }


def snapshot_manifest(manifest: Path, output: Path) -> dict:
    manifest = manifest.resolve(strict=True)
    output = output.resolve()
    if output == manifest:
        raise ValueError("Inventory output must differ from source manifest")
    raw = manifest.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    report = build_repository_inventory(read_jsonl(manifest))
    seen = set()
    if output.exists():
        for item in read_jsonl(output):
            previous = item.get("source_manifest_sha256")
            if isinstance(previous, str):
                seen.add(previous)
    output.parent.mkdir(parents=True, exist_ok=True)
    if digest in seen:
        return {
            "records_appended": 0,
            "duplicate_snapshot_skipped": True,
            "source_manifest_sha256": digest,
            "repository_count": report["repository_count"],
            "relationship_count": report["relationship_count"],
        }
    entry = {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "source_manifest_sha256": digest,
        "evidence_status": "ALLOWLIST_DECLARATION_ONLY",
        **report,
    }
    with output.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
        stream.flush()
    return {
        "records_appended": 1,
        "duplicate_snapshot_skipped": False,
        "source_manifest_sha256": digest,
        "repository_count": report["repository_count"],
        "relationship_count": report["relationship_count"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="NEBULA allowlist-only repository intelligence")
    parser.add_argument("manifest", type=Path)
    parser.add_argument(
        "--output", type=Path,
        default=Path("registry/repository_inventory.jsonl")
    )
    args = parser.parse_args()
    print(json.dumps(snapshot_manifest(args.manifest, args.output), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
