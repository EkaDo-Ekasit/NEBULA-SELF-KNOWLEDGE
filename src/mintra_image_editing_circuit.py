"""Consent-gated, non-destructive image editing bridge for MINTRA.

The host supplies one still image and an explicit edit instruction. An injected
adapter performs the actual transformation. This circuit never opens a camera,
overwrites the source, stores media, or executes unrelated external actions.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import Protocol


SUPPORTED_IMAGE_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
DEFAULT_MAX_IMAGE_BYTES = 12 * 1024 * 1024
MAX_EDIT_INSTRUCTION_CHARS = 4_000


class ImageEditingAdapter(Protocol):
    """Host-injected image editor; implementation may be local or remote."""

    def edit_image(
        self, *, image_bytes: bytes, content_type: str,
        instruction: str, output_type: str,
    ) -> tuple[bytes, str]:
        """Return a new encoded image and its actual MIME type."""
        ...


@dataclass(frozen=True)
class MintraImageEditingResult:
    status: str
    edited_image: bytes
    output_content_type: str
    source_sha256: str
    output_sha256: str
    source_retained_by_circuit: bool
    source_overwritten: bool
    output_persisted_by_circuit: bool
    external_action_executed: bool
    limitations: tuple[str, ...]


class MintraImageEditingCircuit:
    """Transform one supplied image while preserving the original input.

    Each call requires a direct user gesture, explicit edit consent, an enabled
    feature, and host authorization for the selected adapter. The adapter is
    responsible for disclosing any remote processing and its own retention.
    """

    def __init__(
        self, adapter: ImageEditingAdapter, *,
        max_image_bytes: int = DEFAULT_MAX_IMAGE_BYTES,
    ) -> None:
        if not callable(getattr(adapter, "edit_image", None)):
            raise TypeError("adapter must implement edit_image")
        if (not isinstance(max_image_bytes, int) or isinstance(max_image_bytes, bool)
                or max_image_bytes <= 0):
            raise ValueError("max_image_bytes must be a positive integer")
        self.adapter = adapter
        self.max_image_bytes = max_image_bytes

    @staticmethod
    def _validate_image_signature(image_bytes: bytes, content_type: str) -> None:
        """Reject obvious MIME/signature mismatches before sending bytes to an adapter."""
        valid = (
            content_type == "image/jpeg" and image_bytes.startswith(b"\xff\xd8\xff")
            or content_type == "image/png"
            and image_bytes.startswith(b"\x89PNG\r\n\x1a\n")
            or content_type == "image/webp"
            and len(image_bytes) >= 12
            and image_bytes[:4] == b"RIFF"
            and image_bytes[8:12] == b"WEBP"
        )
        if not valid:
            raise ValueError("image bytes do not match the declared supported content type")

    def edit(
        self,
        image_bytes: bytes,
        *,
        content_type: str,
        instruction: str,
        consent_to_edit: bool = False,
        physical_user_gesture: bool = False,
        image_editing_enabled: bool = False,
        adapter_authorized: bool = False,
        output_type: str | None = None,
    ) -> MintraImageEditingResult:
        """Create a separate edited image; never replace or persist the source."""
        if physical_user_gesture is not True:
            raise PermissionError("a direct user gesture is required for each edit")
        if consent_to_edit is not True:
            raise PermissionError("explicit consent_to_edit is required")
        if image_editing_enabled is not True:
            raise PermissionError("image editing is disabled")
        if adapter_authorized is not True:
            raise PermissionError("host authorization for the image editing adapter is required")
        if not isinstance(image_bytes, bytes) or not image_bytes:
            raise ValueError("image_bytes must be non-empty bytes")
        if len(image_bytes) > self.max_image_bytes:
            raise ValueError("source image exceeds max_image_bytes")
        if not isinstance(content_type, str):
            raise ValueError("content_type must be a supported image MIME type")
        normalized_type = content_type.strip().lower()
        if normalized_type not in SUPPORTED_IMAGE_TYPES:
            raise ValueError("unsupported image content_type")
        self._validate_image_signature(image_bytes, normalized_type)
        if (not isinstance(instruction, str) or not instruction.strip()
                or len(instruction) > MAX_EDIT_INSTRUCTION_CHARS):
            raise ValueError("instruction must be non-empty bounded text")
        requested_type = output_type or normalized_type
        if not isinstance(requested_type, str) or requested_type.strip().lower() not in SUPPORTED_IMAGE_TYPES:
            raise ValueError("output_type must be a supported image MIME type")
        requested_type = requested_type.strip().lower()

        # Adapter output is untrusted until its type, size and signature are checked.
        edited, actual_type = self.adapter.edit_image(
            image_bytes=image_bytes,
            content_type=normalized_type,
            instruction=instruction.strip(),
            output_type=requested_type,
        )
        if not isinstance(edited, bytes) or not edited:
            raise ValueError("image adapter returned empty or invalid image bytes")
        if len(edited) > self.max_image_bytes:
            raise ValueError("edited image exceeds max_image_bytes")
        if not isinstance(actual_type, str) or actual_type.strip().lower() not in SUPPORTED_IMAGE_TYPES:
            raise ValueError("image adapter returned an unsupported output MIME type")
        actual_type = actual_type.strip().lower()
        self._validate_image_signature(edited, actual_type)

        return MintraImageEditingResult(
            status="EDITED_IMAGE_READY",
            edited_image=edited,
            output_content_type=actual_type,
            source_sha256=sha256(image_bytes).hexdigest(),
            output_sha256=sha256(edited).hexdigest(),
            source_retained_by_circuit=False,
            source_overwritten=False,
            output_persisted_by_circuit=False,
            external_action_executed=False,
            limitations=(
                "The original image is never overwritten; the host receives a separate edited byte sequence.",
                "The circuit does not save either image to a file, gallery, cloud drive, or repository.",
                "Actual editing is performed by the injected adapter; no local or native editor is bundled.",
                "A remote adapter may transmit image content and may have separate retention policies; the host must disclose and authorize this.",
                "The adapter output is validated for supported MIME type, basic file signature, and size, but visual quality is not independently verified.",
                "Hashes are integrity fingerprints only; they do not prove image authenticity, ownership, or source provenance.",
            ),
        )

    def inspect(self) -> dict:
        """Report configuration without reading images or contacting the adapter."""
        return {
            "schema": "nebula.mintra_image_editing/1",
            "adapter_configured": True,
            "requires_direct_user_gesture": True,
            "requires_explicit_edit_consent": True,
            "requires_host_adapter_authorization": True,
            "supported_image_types": tuple(sorted(SUPPORTED_IMAGE_TYPES)),
            "source_overwritten": False,
            "media_persisted_by_circuit": False,
            "automatic_gallery_or_cloud_write": False,
            "external_action_executed": False,
        }
