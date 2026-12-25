"""Permission-scoped, read-only access to phone file providers for MINTRA.

Brand-agnostic adapters are supplied by the host. Android adapters may use
Storage Access Framework / MediaStore; iOS adapters may use Files / document
provider APIs. This module never bypasses OS permissions or scans arbitrary
paths. Background scans run only when the host scheduler invokes the existing
cooperative background-work circuit.
"""
from __future__ import annotations

import hashlib
import secrets
from typing import Protocol


SCHEMA = "nebula.mintra_device_file_access/1"
MAX_FILES_PER_LIST = 1_000
MAX_ACTIVE_FILE_HANDLES = 10_000
MAX_FILE_ID_LENGTH = 1_024
MAX_SCOPE_ID_LENGTH = 512
MAX_DISPLAY_NAME_LENGTH = 1_024
MAX_MIME_TYPE_LENGTH = 255

# Provider-specific paths, account identifiers, raw URIs, and arbitrary fields
# must never cross the circuit boundary. Only these display-safe fields leave it.
_PUBLIC_METADATA_FIELDS = ("name", "size", "mime_type", "modified_at", "is_directory")


class DeviceFileProvider(Protocol):
    """OS-mediated provider for one explicitly granted file scope.

    Native adapters must perform the platform's permission check at operation
    time. read_file must close streams/coordinators and release temporary OS
    access leases before returning or raising. For iOS security-scoped URLs,
    pair every successful startAccessing call with stopAccessing in a finally
    block. Android adapters must close every ContentResolver stream/descriptor.
    """

    def is_scope_granted(self, *, scope_id: str) -> bool:
        """Re-check whether the OS still grants access to this scope."""
        ...

    def list_files(self, *, scope_id: str) -> list[dict]:
        """Return metadata for files visible in this granted scope."""
        ...

    def read_file(self, *, file_id: str) -> bytes:
        """Read one listed file and release all temporary platform resources."""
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

    @staticmethod
    def _validate_scope_id(scope_id: str) -> str:
        if (not isinstance(scope_id, str) or not scope_id.strip()
                or len(scope_id) > MAX_SCOPE_ID_LENGTH):
            raise ValueError("scope_id must identify a bounded OS-granted scope")
        return scope_id.strip()

    @staticmethod
    def _public_metadata(row: dict) -> tuple[str, dict]:
        """Validate provider metadata and return only approved display fields."""
        if not isinstance(row, dict):
            raise TypeError("file metadata must be dictionaries")
        file_id = row.get("file_id")
        if (not isinstance(file_id, str) or not file_id.strip()
                or len(file_id) > MAX_FILE_ID_LENGTH):
            raise ValueError("provider metadata must contain a bounded non-empty file_id")

        public = {}
        name = row.get("name")
        if name is not None:
            if not isinstance(name, str) or len(name) > MAX_DISPLAY_NAME_LENGTH:
                raise ValueError("file name must be bounded text")
            public["name"] = name

        size = row.get("size")
        if size is not None:
            if isinstance(size, bool) or not isinstance(size, int) or size < 0:
                raise ValueError("file size must be a non-negative integer")
            public["size"] = size

        mime_type = row.get("mime_type")
        if mime_type is not None:
            if not isinstance(mime_type, str) or len(mime_type) > MAX_MIME_TYPE_LENGTH:
                raise ValueError("mime_type must be bounded text")
            public["mime_type"] = mime_type

        modified_at = row.get("modified_at")
        if modified_at is not None:
            if (isinstance(modified_at, bool)
                    or not isinstance(modified_at, (str, int, float))):
                raise ValueError("modified_at must be text or a numeric timestamp")
            public["modified_at"] = modified_at

        is_directory = row.get("is_directory")
        if is_directory is not None:
            if not isinstance(is_directory, bool):
                raise ValueError("is_directory must be boolean")
            public["is_directory"] = is_directory

        return file_id.strip(), public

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
        try:
            granted = provider.is_scope_granted(scope_id=scope_id)
        except Exception as exc:
            # An unavailable/failed permission oracle is not proof of access.
            self._revoke_scope_handles(provider_id, scope_id)
            raise PermissionError(
                "OS/provider permission state could not be verified; access denied"
            ) from exc
        if granted is not True:
            self._revoke_scope_handles(provider_id, scope_id)
            raise PermissionError("OS/provider scope permission is no longer granted")

    def list_files(self, *, provider_id: str, scope_id: str,
                   user_authorized: bool = False) -> dict:
        self._require_authorization(user_authorized)
        normalized_scope = self._validate_scope_id(scope_id)
        providers = dict(self._providers)
        if provider_id not in providers:
            raise LookupError("unknown or unconfigured file provider")
        self._require_live_scope(provider_id, normalized_scope)
        rows = providers[provider_id].list_files(scope_id=normalized_scope)
        if not isinstance(rows, list):
            raise TypeError("provider list_files must return a list")
        if len(rows) > MAX_FILES_PER_LIST:
            raise ValueError("provider listing exceeds the per-request file limit")

        # Validate the complete provider response before creating any handles.
        validated = [self._public_metadata(row) for row in rows]
        if len(self._file_handles) + len(validated) > MAX_ACTIVE_FILE_HANDLES:
            raise RuntimeError("active file-handle capacity reached; revoke unused scopes")

        output = []
        for file_id, public_metadata in validated:
            # Opaque, per-listing capability; do not expose provider file IDs.
            token = secrets.token_urlsafe(32)
            self._file_handles[token] = (provider_id, normalized_scope, file_id)
            metadata = dict(public_metadata)
            metadata["provider_id"] = provider_id
            metadata["access_token"] = token
            output.append(metadata)
        return {
            "schema": SCHEMA, "status": "METADATA_LISTED",
            "provider_id": provider_id, "scope_id": normalized_scope,
            "files": output, "content_read": False,
            "os_permission_enforced_by_provider": True,
            "metadata_allowlist_enforced": True,
        }

    def read_file(self, *, access_token: str, user_authorized: bool = False) -> dict:
        self._require_authorization(user_authorized)
        if not isinstance(access_token, str) or access_token not in self._file_handles:
            raise LookupError("unknown file handle; list files in a granted scope first")
        provider_id, scope_id, file_id = self._file_handles[access_token]
        self._require_live_scope(provider_id, scope_id)
        try:
            data = dict(self._providers)[provider_id].read_file(file_id=file_id)
            if not isinstance(data, bytes):
                raise TypeError("provider read_file must return bytes")
        except Exception:
            # A failed read consumes this capability. Re-list after investigating
            # the provider error; never leave a possibly stale handle reusable.
            self._file_handles.pop(access_token, None)
            raise
        return {
            "schema": SCHEMA, "status": "FILE_READ",
            "provider_id": provider_id, "access_token": access_token,
            "content": data, "size_bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "content_retained_by_circuit": False,
            "provider_resources_released": True,
        }

    def revoke_scope(self, *, provider_id: str, scope_id: str,
                     user_authorized: bool = False) -> dict:
        """Invalidate all outstanding handles for one user-revoked provider scope."""
        self._require_authorization(user_authorized)
        target_scope = self._validate_scope_id(scope_id)
        if provider_id not in dict(self._providers):
            raise LookupError("unknown or unconfigured file provider")
        revoked_count = self._revoke_scope_handles(provider_id, target_scope)
        return {
            "schema": SCHEMA, "status": "SCOPE_HANDLES_REVOKED",
            "provider_id": provider_id, "scope_id": target_scope,
            "revoked_handle_count": revoked_count,
        }

    def background_scan_handler(self):
        """Return an allowlistable handler for MintraBackgroundWorkCircuit.

        The queued payload must carry user_authorized=true, and the host must
        separately authorize scheduling. Only bounded, allowlisted metadata is
        listed in background; file content is never read by this handler.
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
            "max_files_per_list": MAX_FILES_PER_LIST,
            "max_active_file_handles": MAX_ACTIVE_FILE_HANDLES,
            "metadata_allowlist": _PUBLIC_METADATA_FIELDS,
            "metadata_allowlist_enforced": True,
            "opaque_file_handles": True,
            "scope_revocation_supported": True,
            "permission_revalidated_before_list_and_read": True,
            "permission_check_failure_fails_closed": True,
            "failed_read_invalidates_handle": True,
            "native_resource_release_required": True,
            "read_only": True, "metadata_only_by_default": True,
            "user_authorization_required": True,
            "os_permission_required": True,
            "arbitrary_filesystem_scan": False,
            "permission_bypass": False,
            "background_scheduler_required": True,
            "live_device_adapters_connected": False,
        }
