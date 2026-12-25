"""Consent-gated, non-destructive video editing bridge for MINTRA.

The host supplies bounded video clips and a timeline edit decision list (EDL).
An injected adapter performs rendering. This circuit preserves source bytes,
never writes files, and does not bundle a native codec or claim live editing.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import Mapping, Protocol

SCHEMA = "nebula.mintra_video_editing/1"
SUPPORTED_VIDEO_TYPES = frozenset({"video/mp4", "video/webm", "video/quicktime"})
DEFAULT_MAX_CLIP_BYTES = 250 * 1024 * 1024
DEFAULT_MAX_TOTAL_INPUT_BYTES = 1024 * 1024 * 1024
DEFAULT_MAX_OUTPUT_BYTES = 1024 * 1024 * 1024
MAX_CLIPS = 100
MAX_SEGMENTS = 500
MAX_DURATION_MS = 6 * 60 * 60 * 1000


class VideoEditingAdapter(Protocol):
    """Host-injected renderer; implementation may use a local or remote codec."""

    def render_video(
        self, *, clips: Mapping[str, bytes], timeline: tuple[dict, ...],
        output_content_type: str,
    ) -> tuple[bytes, str]:
        """Render the supplied EDL and return encoded video bytes and actual MIME."""
        ...


@dataclass(frozen=True)
class MintraVideoEditingResult:
    schema: str
    status: str
    output_video: bytes
    output_content_type: str
    source_sha256: tuple[tuple[str, str], ...]
    output_sha256: str
    source_overwritten: bool
    media_persisted_by_circuit: bool
    external_action_executed: bool
    limitations: tuple[str, ...]


class MintraVideoEditingCircuit:
    """Render one explicitly authorized edit while keeping every source intact.

    Each render requires a direct user gesture, explicit consent, an enabled
    feature and host authorization for the injected adapter. Timeline entries
    are plain EDL data; no source file is modified or automatically saved.
    """

    def __init__(
        self, adapter: VideoEditingAdapter, *,
        max_clip_bytes: int = DEFAULT_MAX_CLIP_BYTES,
        max_total_input_bytes: int = DEFAULT_MAX_TOTAL_INPUT_BYTES,
        max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES,
    ) -> None:
        if not callable(getattr(adapter, "render_video", None)):
            raise TypeError("adapter must implement render_video")
        for name, value in (
            ("max_clip_bytes", max_clip_bytes),
            ("max_total_input_bytes", max_total_input_bytes),
            ("max_output_bytes", max_output_bytes),
        ):
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if max_clip_bytes > max_total_input_bytes:
            raise ValueError("max_clip_bytes cannot exceed max_total_input_bytes")
        self.adapter = adapter
        self.max_clip_bytes = max_clip_bytes
        self.max_total_input_bytes = max_total_input_bytes
        self.max_output_bytes = max_output_bytes

    @staticmethod
    def _validate_video_signature(data: bytes, content_type: str) -> None:
        if content_type in {"video/mp4", "video/quicktime"}:
            valid = len(data) >= 12 and data[4:8] == b"ftyp"
        elif content_type == "video/webm":
            valid = data.startswith(bytes.fromhex("1a45dfa3"))
        else:
            valid = False
        if not valid:
            raise ValueError("video bytes do not match the declared supported content type")

    @staticmethod
    def _validate_timeline(timeline, clip_ids: set[str]) -> tuple[dict, ...]:
        if not isinstance(timeline, (list, tuple)) or not timeline:
            raise ValueError("timeline must contain at least one segment")
        if len(timeline) > MAX_SEGMENTS:
            raise ValueError("timeline exceeds MAX_SEGMENTS")
        normalized = []
        for index, segment in enumerate(timeline):
            if not isinstance(segment, dict):
                raise TypeError("each timeline segment must be an object")
            clip_id = segment.get("clip_id")
            if not isinstance(clip_id, str) or clip_id not in clip_ids:
                raise ValueError(f"timeline segment {index} references an unknown clip_id")
            values = {}
            for key in ("timeline_start_ms", "source_start_ms", "source_end_ms"):
                value = segment.get(key)
                if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                    raise ValueError(f"{key} must be a non-negative integer")
                values[key] = value
            if values["source_end_ms"] <= values["source_start_ms"]:
                raise ValueError("source_end_ms must be greater than source_start_ms")
            if values["timeline_start_ms"] + values["source_end_ms"] - values["source_start_ms"] > MAX_DURATION_MS:
                raise ValueError("timeline duration exceeds the configured six-hour limit")
            normalized.append({
                "clip_id": clip_id,
                "timeline_start_ms": values["timeline_start_ms"],
                "source_start_ms": values["source_start_ms"],
                "source_end_ms": values["source_end_ms"],
            })
        return tuple(normalized)

    def edit(
        self,
        clips: list[dict],
        timeline: list[dict],
        *,
        consent_to_edit: bool = False,
        physical_user_gesture: bool = False,
        video_editing_enabled: bool = False,
        adapter_authorized: bool = False,
        output_content_type: str = "video/mp4",
    ) -> MintraVideoEditingResult:
        """Render a new video from supplied clip bytes and a validated timeline."""
        if physical_user_gesture is not True:
            raise PermissionError("a direct user gesture is required for each render")
        if consent_to_edit is not True:
            raise PermissionError("explicit consent_to_edit is required")
        if video_editing_enabled is not True:
            raise PermissionError("video editing is disabled")
        if adapter_authorized is not True:
            raise PermissionError("host authorization for the video editing adapter is required")
        if not isinstance(clips, list) or not clips or len(clips) > MAX_CLIPS:
            raise ValueError("clips must be a non-empty list within MAX_CLIPS")
        if output_content_type not in SUPPORTED_VIDEO_TYPES:
            raise ValueError("unsupported output_content_type")

        clip_bytes: dict[str, bytes] = {}
        source_hashes = []
        total_bytes = 0
        for clip in clips:
            if not isinstance(clip, dict):
                raise TypeError("each clip must be an object")
            clip_id = clip.get("clip_id")
            data = clip.get("data")
            content_type = clip.get("content_type")
            if not isinstance(clip_id, str) or not clip_id or len(clip_id) > 128:
                raise ValueError("each clip requires a bounded non-empty clip_id")
            if clip_id in clip_bytes:
                raise ValueError("clip_id values must be unique")
            if not isinstance(data, bytes) or not data:
                raise ValueError("each clip data value must be non-empty bytes")
            if len(data) > self.max_clip_bytes:
                raise ValueError("a source clip exceeds max_clip_bytes")
            if not isinstance(content_type, str) or content_type not in SUPPORTED_VIDEO_TYPES:
                raise ValueError("each clip requires a supported content_type")
            self._validate_video_signature(data, content_type)
            total_bytes += len(data)
            if total_bytes > self.max_total_input_bytes:
                raise ValueError("source clips exceed max_total_input_bytes")
            clip_bytes[clip_id] = data
            source_hashes.append((clip_id, sha256(data).hexdigest()))

        normalized_timeline = self._validate_timeline(timeline, set(clip_bytes))
        rendered, actual_type = self.adapter.render_video(
            clips=dict(clip_bytes),
            timeline=normalized_timeline,
            output_content_type=output_content_type,
        )
        if not isinstance(rendered, bytes) or not rendered:
            raise ValueError("video adapter returned empty or invalid output bytes")
        if len(rendered) > self.max_output_bytes:
            raise ValueError("rendered video exceeds max_output_bytes")
        if not isinstance(actual_type, str) or actual_type not in SUPPORTED_VIDEO_TYPES:
            raise ValueError("video adapter returned an unsupported output MIME type")
        self._validate_video_signature(rendered, actual_type)

        return MintraVideoEditingResult(
            schema=SCHEMA,
            status="EDITED_VIDEO_READY",
            output_video=rendered,
            output_content_type=actual_type,
            source_sha256=tuple(source_hashes),
            output_sha256=sha256(rendered).hexdigest(),
            source_overwritten=False,
            media_persisted_by_circuit=False,
            external_action_executed=False,
            limitations=(
                "This circuit validates clips and a timeline EDL; actual decoding, effects, audio mixing and encoding are delegated to the injected adapter.",
                "No native FFmpeg, Android, iOS or desktop editing adapter is bundled or connected by this code.",
                "The circuit returns a new byte sequence and does not save to gallery, disk, cloud storage or repository.",
                "A remote adapter may transmit source video; the host must disclose processing and retention before authorizing it.",
                "Basic container signatures and byte limits are checked; visual/audio quality and codec safety are not independently certified.",
                "Source hashes are integrity fingerprints, not proof of authenticity, ownership or provenance.",
            ),
        )

    def inspect(self) -> dict:
        """Report wiring and safety policy without reading media or calling the adapter."""
        return {
            "schema": SCHEMA,
            "adapter_configured": True,
            "requires_direct_user_gesture": True,
            "requires_explicit_edit_consent": True,
            "requires_host_adapter_authorization": True,
            "supported_video_types": tuple(sorted(SUPPORTED_VIDEO_TYPES)),
            "timeline_edl_supported": True,
            "source_overwritten": False,
            "media_persisted_by_circuit": False,
            "automatic_render_or_upload": False,
            "native_codec_connected": False,
            "external_action_executed": False,
        }
