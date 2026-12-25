"""Append-only file/data catalog over MINTRA's permission-scoped file access.

This circuit organizes metadata and integrity fingerprints for files that the
existing OS-mediated provider circuit can already list/read. It does not create,
overwrite, move, rename, or delete files, and never retains file content.
"""
from __future__ import annotations

import hashlib
import json
import mimetypes
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

SCHEMA = "nebula.mintra_file_data_management/1"
MAX_CATALOG_ENTRIES = 100_000
MAX_SEARCH_LENGTH = 512
MAX_CONTENT_BYTES_TO_INDEX = 25 * 1024 * 1024
ALLOWED_METADATA = frozenset({
    "name", "size", "mime_type", "modified_at", "is_directory", "provider_id"
})


def _canonical_sha256(value: dict) -> str:
    encoded = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _category(metadata: dict) -> str:
    if metadata.get("is_directory") is True:
        return "DIRECTORY"
    mime = metadata.get("mime_type")
    if isinstance(mime, str) and "/" in mime:
        major = mime.split("/", 1)[0].lower()
        return {
            "image": "IMAGE", "audio": "AUDIO", "video": "VIDEO",
            "text": "TEXT", "application": "DOCUMENT_OR_DATA",
        }.get(major, "OTHER")
    name = metadata.get("name", "")
    guessed, _encoding = mimetypes.guess_type(name)
    if guessed:
        return _category({"mime_type": guessed})
    return "UNCLASSIFIED"


class MintraFileDataManagementCircuit:
    """Search, classify, fingerprint and verify files without mutating sources.

    The injected device-file circuit remains responsible for OS permission
    checks and provider resource release. Catalog entries are process-local,
    append-only metadata; a host-owned persistent store is not included.
    """

    def __init__(self, device_file_access) -> None:
        from src.mintra_device_file_access import MintraDeviceFileAccessCircuit
        if not isinstance(device_file_access, MintraDeviceFileAccessCircuit):
            raise TypeError("device_file_access must be the existing MINTRA device-file circuit")
        self.device_file_access = device_file_access
        self._catalog: list[dict] = []
        self._entry_ids: set[str] = set()

    @staticmethod
    def _require_authorization(user_authorized: bool) -> None:
        if user_authorized is not True:
            raise PermissionError("explicit user authorization is required")

    @staticmethod
    def _metadata(file_metadata: dict) -> dict:
        if not isinstance(file_metadata, dict):
            raise TypeError("file_metadata must be an object from a permitted file listing")
        metadata = {
            key: value for key, value in file_metadata.items()
            if key in ALLOWED_METADATA
        }
        if not isinstance(metadata.get("provider_id"), str) or not metadata["provider_id"]:
            raise ValueError("provider_id is required")
        if not isinstance(metadata.get("name"), str) or len(metadata["name"]) > 1024:
            raise ValueError("a bounded display name is required")
        if "size" in metadata and (
            isinstance(metadata["size"], bool)
            or not isinstance(metadata["size"], int) or metadata["size"] < 0
        ):
            raise ValueError("size must be a non-negative integer")
        return metadata

    def list_files(self, *, provider_id: str, scope_id: str,
                   user_authorized: bool = False) -> dict:
        """List allowlisted metadata from one OS-granted provider scope."""
        self._require_authorization(user_authorized)
        result = self.device_file_access.list_files(
            provider_id=provider_id, scope_id=scope_id,
            user_authorized=True,
        )
        return {
            "schema": SCHEMA, "status": "FILES_LISTED",
            "provider_id": result["provider_id"],
            "scope_id": result["scope_id"],
            "files": result["files"],
            "content_read": False,
            "catalog_written": False,
        }

    def index_file(self, *, file_metadata: dict, access_token: str,
                   user_authorized: bool = False) -> dict:
        """Read one authorized file transiently and append metadata + SHA-256."""
        self._require_authorization(user_authorized)
        metadata = self._metadata(file_metadata)
        if not isinstance(access_token, str) or not access_token:
            raise ValueError("an opaque access_token from the current listing is required")
        result = self.device_file_access.read_file(
            access_token=access_token, user_authorized=True
        )
        content = result.get("content")
        if not isinstance(content, bytes):
            raise TypeError("file provider did not return bytes")
        if len(content) > MAX_CONTENT_BYTES_TO_INDEX:
            raise ValueError("file exceeds the configured indexing read limit")
        declared_size = metadata.get("size")
        if declared_size is not None and declared_size != len(content):
            raise ValueError("file size changed or does not match the provider metadata snapshot")
        digest = hashlib.sha256(content).hexdigest()
        entry = {
            "schema": SCHEMA,
            "provider_id": metadata["provider_id"],
            "name": metadata["name"],
            "size": metadata.get("size", len(content)),
            "mime_type": metadata.get("mime_type"),
            "modified_at": metadata.get("modified_at"),
            "is_directory": metadata.get("is_directory", False),
            "category": _category(metadata),
            "sha256": digest,
            "indexed_at": datetime.now(timezone.utc).isoformat(),
            "content_stored": False,
            "source_modified": False,
        }
        # Stable identity from file metadata and bytes; no opaque token or raw path
        # is retained. Re-indexing an identical item is idempotent.
        entry_id = _canonical_sha256({
            "provider_id": entry["provider_id"], "name": entry["name"],
            "size": entry["size"], "mime_type": entry["mime_type"],
            "modified_at": entry["modified_at"], "sha256": digest,
        })
        if entry_id in self._entry_ids:
            return {
                "schema": SCHEMA, "status": "ALREADY_INDEXED",
                "entry_id": entry_id, "sha256": digest,
                "content_stored": False, "source_modified": False,
            }
        if len(self._catalog) >= MAX_CATALOG_ENTRIES:
            raise RuntimeError("append-only catalog capacity reached")
        self._entry_ids.add(entry_id)
        self._catalog.append({"entry_id": entry_id, **entry})
        return {
            "schema": SCHEMA, "status": "INDEXED",
            "entry_id": entry_id, "sha256": digest,
            "category": entry["category"],
            "content_stored": False, "source_modified": False,
        }

    def search(self, query: str) -> dict:
        """Search indexed display metadata and categories only."""
        if not isinstance(query, str) or not query.strip() or len(query) > MAX_SEARCH_LENGTH:
            raise ValueError("query must be bounded non-empty text")
        term = query.strip().casefold()
        matches = [
            deepcopy(row) for row in self._catalog
            if term in row["name"].casefold()
            or term in row["category"].casefold()
            or term in str(row.get("mime_type") or "").casefold()
            or term in row["provider_id"].casefold()
        ]
        return {
            "schema": SCHEMA, "status": "SEARCH_COMPLETE",
            "query": query.strip(), "match_count": len(matches),
            "entries": matches, "file_content_searched": False,
        }

    def find_duplicates(self) -> dict:
        """Group indexed files with identical SHA-256; never remove duplicates."""
        groups: dict[str, list[dict]] = {}
        for row in self._catalog:
            groups.setdefault(row["sha256"], []).append({
                "entry_id": row["entry_id"], "provider_id": row["provider_id"],
                "name": row["name"], "size": row["size"],
            })
        duplicates = [
            {"sha256": digest, "items": items}
            for digest, items in groups.items() if len(items) > 1
        ]
        return {
            "schema": SCHEMA, "status": "DUPLICATE_SCAN_COMPLETE",
            "duplicate_group_count": len(duplicates),
            "duplicate_groups": duplicates,
            "automatic_deletion": False,
        }

    def verify_file(self, *, file_metadata: dict, access_token: str,
                    expected_sha256: str, user_authorized: bool = False) -> dict:
        """Re-read one file under fresh OS permission and compare its fingerprint."""
        self._require_authorization(user_authorized)
        self._metadata(file_metadata)
        if (not isinstance(expected_sha256, str) or len(expected_sha256) != 64
                or any(ch not in "0123456789abcdef" for ch in expected_sha256)):
            raise ValueError("expected_sha256 must be a lowercase SHA-256 hex digest")
        result = self.device_file_access.read_file(
            access_token=access_token, user_authorized=True
        )
        content = result.get("content")
        if not isinstance(content, bytes):
            raise TypeError("file provider did not return bytes")
        actual = hashlib.sha256(content).hexdigest()
        return {
            "schema": SCHEMA,
            "status": "INTEGRITY_MATCH" if actual == expected_sha256 else "INTEGRITY_MISMATCH",
            "expected_sha256": expected_sha256, "actual_sha256": actual,
            "source_modified": False, "content_stored": False,
        }

    def inspect(self) -> dict:
        return {
            "schema": SCHEMA,
            "catalog_entry_count": len(self._catalog),
            "catalog_persistence": "PROCESS_LOCAL_ONLY",
            "append_only_catalog": True,
            "metadata_search": True,
            "file_classification": True,
            "sha256_fingerprinting": True,
            "duplicate_detection": True,
            "integrity_verification": True,
            "content_retained_by_circuit": False,
            "source_overwrite": False,
            "rename_move_delete": False,
            "automatic_duplicate_deletion": False,
            "automatic_sync_or_upload": False,
            "live_persistent_catalog_adapter_connected": False,
            "underlying_os_permission_revalidation": True,
        }
