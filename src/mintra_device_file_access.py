"""Permission-scoped, read-only access to phone file providers for MINTRA.

Brand-agnostic adapters are supplied by the host. Android adapters may use
Storage Access Framework / MediaStore; iOS adapters may use Files / document
provider APIs. This module never bypasses OS permissions or scans arbitrary
paths. Background scans run only when the host scheduler invokes the existing
cooperative background-work circuit.
"""
from __future__ import annotations

from copy import deepcopy
import secrets
from typing import Protocol


SCHEMA = "nebula.mintra_device_file_access/1"


class DeviceFileProvider(Protocol):
    """OS-mediated provider for one explicitly granted file scope."""

    def is_scope_granted(self, *, scope_id: str) -> bool:
        """Re-check whether the OS still grants access to this scope."""
        ...

    def list_files(self, *, scope_id: str) -> list[dict]:
        """Return metadata for files visible in this granted scope."""
        ...

    def read_file(self, *, file_id: str) -> bytes:
        """Read one file handle previously returned by this provider."""
        ...


class MintraDeviceFileAccessCircuit:
    """Read-only federator across explicitly injected mobile file providers."""

    def __init__(self, providers: list[tuple[str, DeviceFileProvider]]) -> None:
        if not isinstance(providers, list) or not providers:
            raise ValueError("at least one explicitly configured file provider is required")
        normalized = []
        seen = set()
        for item in providers:
            if not isinstance(item, tuple) or len(item) != 2:
                raise TypeError("each provider entry must be (provider_id, adapter)")
            provider_id, adapter = item
            if not isinstance(provider_id, str) or not provider_id.strip():
                raise ValueError("provider_id must be non-empty text")
            provider_id = provider_id.strip()
            if provider_id in seen:
                raise ValueError("provider_id values must be unique")
            if not all(callable(getattr(adapter, method, None)) for method in (
                "is_scope_granted", "list_files", "read_file"
            )):
                raise TypeError(
                    "provider must implement is_scope_granted, list_files, and read_file"
                )
            seen.add(provider_id)
            normalized.append((provider_id, adapter))
        self._providers = tuple(normalized)
        self._file_handles: dict[str, tuple[str, str, str]] = {}

    @staticmethod
    def _require_authorization(user_authorized: bool) -> None:
        if user_authorized is not True:
            raise PermissionError("explicit user authorization is required")

    def _revoke_scope_handles(self, provider_id: str, scope_id: str) -> int:
        revoked = [
            token for token, (known_provider, known_scope, _file_id)
            in self._file_handles.items()
            if known_provider == provider_id and known_scope == scope_id
        ]
        for token in revoked:
            del self._file_handles[token]
        return len(revoked)

    def _require_live_scope(self, provider_id: str, scope_id: str) -> None:
        provider = dict(self._providers)[provider_id]
        if provider.is_scope_granted(scope_id=scope_id) is not True:
            self._revoke_scope_handles(provider_id, scope_id)
            raise PermissionError("OS/provider scope permission is no longer granted")

    def list_files(self, *, provider_id: str, scope_id: str,
                   user_authorized: bool = False) -> dict:
        self._require_authorization(user_authorized)
        if not isinstance(scope_id, str) or not scope_id.strip() or len(scope_id) > 512:
            raise ValueError("scope_id must identify a bounded OS-granted scope")
        providers = dict(self._providers)
        if provider_id not in providers:
            raise LookupError("unknown or unconfigured file provider")
        normalized_scope = scope_id.strip()
        self._require_live_scope(provider_id, normalized_scope)
        rows = providers[provider_id].list_files(scope_id=normalized_scope)
        if not isinstance(rows, list):
            raise TypeError("provider list_files must return a list")
        output = []
        for row in rows:
            if not isinstance(row, dict):
                raise TypeError("file metadata must be dictionaries")
            metadata = deepcopy(row)
            file_id = metadata.get("file_id")
            if not isinstance(file_id, str) or not file_id.strip():
                raise ValueError("provider metadata must contain a non-empty file_id")
            if len(file_id) > 1024:
                raise ValueError("file_id exceeds the supported length")
            # Opaque, per-listing capability; do not expose provider file IDs.
            token = secrets.token_urlsafe(32)
            self._file_handles[token] = (provider_id, scope_id.strip(), file_id)
            metadata.pop("content", None)
            metadata.pop("bytes", None)
            metadata["provider_id"] = provider_id
            metadata["access_token"] = token
            output.append(metadata)
        return {
            "schema": SCHEMA, "status": "METADATA_LISTED",
            "provider_id": provider_id, "scope_id": scope_id.strip(),
            "files": output, "content_read": False,
            "os_permission_enforced_by_provider": True,
        }

    def read_file(self, *, access_token: str, user_authorized: bool = False) -> dict:
        self._require_authorization(user_authorized)
        if not isinstance(access_token, str) or access_token not in self._file_handles:
            raise LookupError("unknown file handle; list files in a granted scope first")
        provider_id, scope_id, file_id = self._file_handles[access_token]
        self._require_live_scope(provider_id, scope_id)
        data = dict(self._providers)[provider_id].read_file(file_id=file_id)
        if not isinstance(data, bytes):
            raise TypeError("provider read_file must return bytes")
        import hashlib
        return {
            "schema": SCHEMA, "status": "FILE_READ",
            "provider_id": provider_id, "access_token": access_token,
            "content": data, "size_bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "content_retained_by_circuit": False,
        }

    def revoke_scope(self, *, provider_id: str, scope_id: str,
                     user_authorized: bool = False) -> dict:
        """Invalidate all outstanding handles for one user-revoked provider scope."""
        self._require_authorization(user_authorized)
        if not isinstance(scope_id, str) or not scope_id.strip() or len(scope_id) > 512:
            raise ValueError("scope_id must identify a bounded OS-granted scope")
        if provider_id not in dict(self._providers):
            raise LookupError("unknown or unconfigured file provider")
        target_scope = scope_id.strip()
        revoked_count = self._revoke_scope_handles(provider_id, target_scope)
        return {
            "schema": SCHEMA, "status": "SCOPE_HANDLES_REVOKED",
            "provider_id": provider_id, "scope_id": target_scope,
            "revoked_handle_count": revoked_count,
        }

    def background_scan_handler(self):
        """Return an allowlistable handler for MintraBackgroundWorkCircuit.

        The queued payload must carry user_authorized=true, and the host must
        separately authorize scheduling. Only metadata is listed in background.
        """
        def handle(payload: dict) -> dict:
            if not isinstance(payload, dict):
                raise ValueError("background payload must be an object")
            if payload.get("user_authorized") is not True:
                raise PermissionError("background file scan lacks explicit user authorization")
            result = self.list_files(
                provider_id=payload.get("provider_id"),
                scope_id=payload.get("scope_id"),
                user_authorized=True,
            )
            return {
                "schema": SCHEMA, "status": result["status"],
                "provider_id": result["provider_id"],
                "scope_id": result["scope_id"],
                "files": result["files"],
                "content_read": False,
            }
        return handle

    def inspect(self) -> dict:
        return {
            "schema": SCHEMA, "provider_ids": [name for name, _ in self._providers],
            "provider_count": len(self._providers),
            "supported_integration_families": (
                "ANDROID_STORAGE_ACCESS_FRAMEWORK",
                "ANDROID_MEDIASTORE",
                "IOS_FILES_DOCUMENT_PROVIDER",
                "OEM_OR_CLOUD_PROVIDER_ADAPTER",
            ),
            "active_file_handle_count": len(self._file_handles),
            "active_scope_count": len({
                (provider_id, scope_id)
                for provider_id, scope_id, _file_id in self._file_handles.values()
            }),
            "opaque_file_handles": True,
            "scope_revocation_supported": True,
            "permission_revalidated_before_list_and_read": True,
            "read_only": True, "metadata_only_by_default": True,
            "user_authorization_required": True,
            "os_permission_required": True,
            "arbitrary_filesystem_scan": False,
            "permission_bypass": False,
            "background_scheduler_required": True,
            "live_device_adapters_connected": False,
        }
