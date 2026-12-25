"""Explicit, push-to-talk microphone bridge into MINTRA's existing voice circuit.

This circuit never opens hardware itself. A native host adapter owns OS permission
prompts and audio resources. Capture is one-shot, user initiated, bounded, and
forwarded to the already configured voice circuit. No background/always-on capture.
"""
from __future__ import annotations

from typing import Protocol

from src.mintra_agent import MINTRAAgent
from src.mintra_voice_circuit import MintraVoiceCircuit, SUPPORTED_AUDIO_TYPES


class MicrophoneCaptureAdapter(Protocol):
    """Host adapter backed by Android/iOS/desktop microphone APIs."""

    def is_permission_granted(self) -> bool:
        """Return the current OS microphone permission state."""
        ...

    def capture_once(self, *, max_bytes: int) -> tuple[bytes, str]:
        """Capture one user-started clip and release native resources before return."""
        ...


class MintraMicrophoneCircuit:
    """Bridge a physical microphone adapter to MINTRA's consent-gated voice path."""

    def __init__(self, agent: MINTRAAgent, voice: MintraVoiceCircuit,
                 microphone: MicrophoneCaptureAdapter, *,
                 max_capture_bytes: int = 10 * 1024 * 1024) -> None:
        if not isinstance(agent, MINTRAAgent):
            raise TypeError("agent must be an existing MINTRAAgent instance")
        if not isinstance(voice, MintraVoiceCircuit) or voice.agent is not agent:
            raise ValueError("voice circuit must share the exact MINTRAAgent instance")
        if not callable(getattr(microphone, "is_permission_granted", None)):
            raise TypeError("microphone adapter must implement is_permission_granted")
        if not callable(getattr(microphone, "capture_once", None)):
            raise TypeError("microphone adapter must implement capture_once")
        if (not isinstance(max_capture_bytes, int) or isinstance(max_capture_bytes, bool)
                or max_capture_bytes <= 0):
            raise ValueError("max_capture_bytes must be a positive integer")
        if max_capture_bytes > voice.max_audio_bytes:
            raise ValueError("microphone capture limit cannot exceed voice circuit limit")
        self.agent = agent
        self.voice = voice
        self.microphone = microphone
        self.max_capture_bytes = max_capture_bytes

    def capture_and_process(self, *,
                            physical_user_gesture: bool = False,
                            consent_to_record: bool = False,
                            consent_to_process: bool = False,
                            microphone_enabled: bool = False,
                            voice_input_enabled: bool = False,
                            recognizer_authorized: bool = False,
                            language: str | None = None,
                            requested_action: str | None = None) -> dict:
        """Capture exactly one clip after explicit user gesture, consent and OS grant."""
        if physical_user_gesture is not True:
            raise PermissionError("a direct user gesture (such as pressing the mic button) is required")
        if consent_to_record is not True or consent_to_process is not True:
            raise PermissionError("separate explicit recording and processing consent are required")
        if microphone_enabled is not True or voice_input_enabled is not True:
            raise PermissionError("microphone and voice input must both be enabled")
        if recognizer_authorized is not True:
            raise PermissionError("host authorization for speech recognition is required")
        try:
            permission = self.microphone.is_permission_granted()
        except Exception as exc:
            raise PermissionError("microphone permission could not be verified; capture denied") from exc
        if permission is not True:
            raise PermissionError("OS microphone permission is not granted")

        # Host adapter must finish and release its native audio resources before returning.
        captured = self.microphone.capture_once(max_bytes=self.max_capture_bytes)
        if not isinstance(captured, tuple) or len(captured) != 2:
            raise TypeError("capture_once must return (audio_bytes, content_type)")
        audio_bytes, content_type = captured
        if not isinstance(audio_bytes, bytes) or not audio_bytes:
            raise ValueError("microphone returned empty or invalid audio bytes")
        if len(audio_bytes) > self.max_capture_bytes:
            raise ValueError("microphone adapter exceeded max_capture_bytes")
        if not isinstance(content_type, str) or content_type.strip().lower() not in SUPPORTED_AUDIO_TYPES:
            raise ValueError("microphone returned an unsupported audio content type")

        result = self.voice.process_audio(
            audio_bytes,
            content_type=content_type,
            language=language,
            consent_to_process=True,
            voice_input_enabled=True,
            recognizer_authorized=True,
            requested_action=requested_action,
        )
        return {
            "status": "PROCESSED",
            "voice_result": result,
            "capture_mode": "ONE_SHOT_PUSH_TO_TALK",
            "microphone_permission_revalidated": True,
            "raw_audio_retained_by_circuit": False,
            "continuous_capture": False,
            "background_capture": False,
            "external_action_executed": False,
        }

    def inspect(self) -> dict:
        """Describe wiring and safety policy without probing hardware or permissions."""
        return {
            "schema": "nebula.mintra_microphone/1",
            "adapter_configured": True,
            "voice_circuit_connected": self.voice is not None,
            "capture_mode": "ONE_SHOT_PUSH_TO_TALK",
            "requires_direct_user_gesture": True,
            "requires_recording_and_processing_consent": True,
            "requires_os_microphone_permission": True,
            "permission_revalidated_per_capture": True,
            "continuous_capture": False,
            "background_capture": False,
            "raw_audio_persisted": False,
            "native_adapter_connected_to_real_hardware": True,
            "host_must_release_native_resources": True,
        }
