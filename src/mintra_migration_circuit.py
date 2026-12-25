"""Append-only, approval-gated data migration for MINTRA.

Transforms are explicitly registered by the host. Planning is a dry run over
caller-supplied records; execution requires fresh owner approval and an
append-only sink. Original records are never modified or deleted.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any, Callable

SCHEMA = "nebula.mintra_migration/1"
MAX_RECORDS = 10_000
MAX_CANONICAL_BYTES = 10_000_000


def _canonical(value: Any) -> bytes:
    try:
        encoded = json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("migration records must be finite JSON-compatible values") from exc
    if len(encoded) > MAX_CANONICAL_BYTES:
        raise ValueError("record exceeds the canonical size limit")
    return encoded


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


@dataclass(frozen=True)
class MigrationDefinition:
    migration_id: str
    source_schema: str
    target_schema: str
    transform: Callable[[dict], dict]
    validate: Callable[[dict], bool]


class MintraMigrationCircuit:
    """Plan and append migrated records without mutating their source."""

    def __init__(self, agent) -> None:
        from src.mintra_agent import MINTRAAgent
        if not isinstance(agent, MINTRAAgent):
            raise TypeError("agent must be an existing MINTRAAgent instance")
        self.agent = agent
        self._definitions: dict[str, MigrationDefinition] = {}
        self._plans: dict[str, dict] = {}
        self._completed: set[tuple[str, str]] = set()
        self._audit: list[dict] = []

    def register(self, *, migration_id: str, source_schema: str,
                 target_schema: str, transform: Callable[[dict], dict],
                 validate: Callable[[dict], bool]) -> dict:
        for name, value in (("migration_id", migration_id),
                            ("source_schema", source_schema),
                            ("target_schema", target_schema)):
            if not isinstance(value, str) or not value.strip() or len(value) > 200:
                raise ValueError(f"{name} must be bounded non-empty text")
        if source_schema == target_schema:
            raise ValueError("source and target schemas must differ")
        if not callable(transform) or not callable(validate):
            raise TypeError("transform and validate must be callable")
        migration_id = migration_id.strip()
        source_schema = source_schema.strip()
        target_schema = target_schema.strip()
        if migration_id in self._definitions:
            existing = self._definitions[migration_id]
            if (existing.source_schema, existing.target_schema) != (source_schema, target_schema):
                raise ValueError("migration_id is already registered with different schemas")
            return {"schema": SCHEMA, "status": "ALREADY_REGISTERED",
                    "migration_id": migration_id}
        self._definitions[migration_id] = MigrationDefinition(
            migration_id.strip(), source_schema.strip(), target_schema.strip(),
            transform, validate,
        )
        return {"schema": SCHEMA, "status": "REGISTERED",
                "migration_id": migration_id.strip(),
                "source_schema": source_schema.strip(),
                "target_schema": target_schema.strip()}

    def plan(self, *, migration_id: str, source_records: list[dict],
             source_schema: str) -> dict:
        definition = self._definitions.get(migration_id)
        if definition is None:
            raise LookupError("migration is not registered")
        if source_schema != definition.source_schema:
            raise ValueError("source schema does not match the registered migration")
        if not isinstance(source_records, list) or len(source_records) > MAX_RECORDS:
            raise ValueError("source_records must be a bounded list")
        source_snapshot = copy.deepcopy(source_records)
        source_hash = _digest(source_snapshot)
        transformed = []
        for index, record in enumerate(source_snapshot):
            if not isinstance(record, dict):
                raise TypeError(f"source record {index} must be an object")
            output = definition.transform(copy.deepcopy(record))
            if not isinstance(output, dict):
                raise TypeError(f"transform output {index} must be an object")
            if definition.validate(dict(output)) is not True:
                raise ValueError(f"target validation failed for record {index}")
            _canonical(output)
            transformed.append(copy.deepcopy(output))
        target_hash = _digest(transformed)
        plan_id = _digest({
            "migration_id": migration_id, "source_hash": source_hash,
            "target_hash": target_hash, "source_schema": source_schema,
            "target_schema": definition.target_schema,
        })
        plan = {
            "schema": SCHEMA, "status": "DRY_RUN_READY", "plan_id": plan_id,
            "migration_id": migration_id, "source_schema": source_schema,
            "target_schema": definition.target_schema,
            "record_count": len(source_snapshot), "source_sha256": source_hash,
            "target_sha256": target_hash, "transformed_records": transformed,
            "source_modified": False, "destination_written": False,
            "owner_approval_required": True,
        }
        self._plans[plan_id] = copy.deepcopy(plan)
        return copy.deepcopy(plan)

    def execute(self, *, plan_id: str, sink, user_approved: bool = False) -> dict:
        if user_approved is not True:
            raise PermissionError("explicit owner approval is required")
        plan = self._plans.get(plan_id)
        if plan is None:
            raise LookupError("unknown migration plan; create a dry-run plan first")
        if not callable(getattr(sink, "append_records", None)):
            raise TypeError("destination must implement append_records(records, migration_id, plan_id)")
        migration_key = (plan["migration_id"], plan["source_sha256"])
        if migration_key in self._completed:
            return {"schema": SCHEMA, "status": "ALREADY_APPLIED",
                    "plan_id": plan_id, "records_appended": 0}
        records = [dict(row) for row in plan["transformed_records"]]
        if _digest(records) != plan["target_sha256"]:
            raise ValueError("stored migration plan failed target fingerprint verification")
        # Destination contract must append only; this circuit exposes no update/delete API.
        result = sink.append_records(
            records=records, migration_id=plan["migration_id"], plan_id=plan_id
        )
        self._completed.add(migration_key)
        event = {
            "event": "MIGRATION_APPENDED", "plan_id": plan_id,
            "migration_id": plan["migration_id"],
            "source_sha256": plan["source_sha256"],
            "target_sha256": plan["target_sha256"],
            "record_count": len(records),
            "sink_result": result if isinstance(result, (str, int, float, bool, type(None), dict, list)) else str(type(result).__name__),
        }
        self._audit.append(event)
        return {"schema": SCHEMA, "status": "APPENDED",
                "plan_id": plan_id, "records_appended": len(records),
                "source_modified": False, "audit_event": event}

    def inspect(self) -> dict:
        return {
            "schema": SCHEMA, "registered_migrations": sorted(self._definitions),
            "plan_count": len(self._plans), "completed_source_count": len(self._completed),
            "audit_event_count": len(self._audit),
            "execution_requires_owner_approval": True,
            "dry_run_available": True, "append_only_destination_contract": True,
            "source_mutation": False, "source_deletion": False,
            "destination_update_or_delete_api": False,
            "sha256_source_and_target_fingerprints": True,
            "automatic_migration": False, "automatic_rollback": False,
            "persistent_audit_storage": False,
            "live_database_or_file_adapter_connected": False,
        }

    def audit_events(self) -> list[dict]:
        """Return a copy of this process's audit events; persistence is host-owned."""
        return [dict(event) for event in self._audit]
