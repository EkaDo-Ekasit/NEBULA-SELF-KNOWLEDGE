"""Explicitly injected full voice circuit for the existing MINTRA agent.

This orchestration layer accepts audio bytes from a host-controlled capture
surface, transcribes them, passes text through MINTRAAgent, and optionally
synthesizes a spoken response. It does not access microphones, play audio,
persist audio/transcripts, or perform network I/O itself.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from src.mintra_agent import MINTRAAgent, MintraRequest


SUPPORTED_AUDIO_TYPES = frozenset({
    "audio/wav",
    "audio/x-wav",
    "audio/mpeg",
    "audio/mp4",
    "audio/ogg",
    "audio/webm",
    "audio/flac",
})
DEFAULT_MAX_AUDIO_BYTES = 10 * 1024 * 1024
MAX_TRANSCRIPT_CHARS = 20_000


class SpeechRecognitionAdapter(Protocol):
    """Host-injected speech-to-text adapter; may be local or remote."""

    def transcribe(self, *, audio_bytes: bytes, content_type: str,
                   language: str | None) -> str:
        ...


class SpeechSynthesisAdapter(Protocol):
    """Host-injected text-to-speech adapter; returns encoded audio bytes."""

    def synthesize(self, *, text: str, language: str | None,
                   voice_id: str | None) -> bytes:
        ...


@dataclass(frozen=True)
class MintraVoiceResult:
    status: str
    transcript: str
    agent_response: object
    speech_audio: bytes | None
    audio_retained: bool
    transcript_persisted: bool
    external_action_executed: bool
    limitations: tuple[str, ...]


class MintraVoiceCircuit:
    """Connect audio input -> transcription -> MINTRA -> optional speech output.

    All adapters are injected by the host. Each invocation requires explicit
    processing consent, an enabled input path, and host authorization for the
    recognizer. Speech output additionally requires a separate user request,
    an enabled output path, and an injected synthesizer.
    """

    def __init__(
        self,
        agent: MINTRAAgent,
        recognizer: SpeechRecognitionAdapter,
        synthesizer: SpeechSynthesisAdapter | None = None,
        *,
        max_audio_bytes: int = DEFAULT_MAX_AUDIO_BYTES,
    ) -> None:
        if not isinstance(agent, MINTRAAgent):
            raise TypeError("agent must be an existing MINTRAAgent instance")
        if not callable(getattr(recognizer, "transcribe", None)):
            raise TypeError("recognizer must implement transcribe")
        if synthesizer is not None and not callable(
            getattr(synthesizer, "synthesize", None)
        ):
            raise TypeError("synthesizer must implement synthesize")
        if (not isinstance(max_audio_bytes, int) or isinstance(max_audio_bytes, bool)
                or max_audio_bytes <= 0):
            raise ValueError("max_audio_bytes must be a positive integer")
        self.agent = agent
        self.recognizer = recognizer
        self.synthesizer = synthesizer
        self.max_audio_bytes = max_audio_bytes

    def process_audio(
        self,
        audio_bytes: bytes,
        *,
        content_type: str,
        language: str | None = None,
        consent_to_process: bool = False,
        voice_input_enabled: bool = False,
        recognizer_authorized: bool = False,
        voice_output_enabled: bool = False,
        user_requested_audio: bool = False,
        voice_id: str | None = None,
        requested_action: str | None = None,
    ) -> MintraVoiceResult:
        """Process one supplied audio clip without retaining its raw bytes."""
        if consent_to_process is not True:
            raise PermissionError("explicit consent_to_process is required")
        if voice_input_enabled is not True:
            raise PermissionError("voice input is disabled")
        if recognizer_authorized is not True:
            raise PermissionError("host authorization for speech recognition is required")
        if user_requested_audio is True and voice_output_enabled is not True:
            raise PermissionError("voice output is disabled")
        if user_requested_audio is True and self.synthesizer is None:
            raise RuntimeError("no speech synthesis adapter is configured")
        if not isinstance(audio_bytes, bytes) or not audio_bytes:
            raise ValueError("audio_bytes must be non-empty bytes")
        if len(audio_bytes) > self.max_audio_bytes:
            raise ValueError("audio clip exceeds max_audio_bytes")
        if not isinstance(content_type, str):
            raise ValueError("content_type must be a supported audio MIME type")
        normalized_type = content_type.strip().lower()
        if normalized_type not in SUPPORTED_AUDIO_TYPES:
            raise ValueError("unsupported audio content_type")
        if language is not None and (
            not isinstance(language, str) or not language.strip() or len(language) > 35
        ):
            raise ValueError("language must be a non-empty bounded language tag")
        if requested_action is not None and (
            not isinstance(requested_action, str) or not requested_action.strip()
        ):
            raise ValueError("requested_action must be non-empty when supplied")

        transcript = self.recognizer.transcribe(
            audio_bytes=audio_bytes,
            content_type=normalized_type,
            language=language,
        )
        if not isinstance(transcript, str) or not transcript.strip():
            raise ValueError("speech recognizer returned an empty or unsupported transcript")
        transcript = transcript.strip()
        if len(transcript) > MAX_TRANSCRIPT_CHARS:
            raise ValueError("transcript exceeds MAX_TRANSCRIPT_CHARS")

        response = self.agent.process(
            MintraRequest(message=transcript, requested_action=requested_action)
        )

        speech_audio = None
        status = "TEXT_RESPONSE_READY"
        if user_requested_audio is True:
            if voice_output_enabled is not True:
                raise PermissionError("voice output is disabled")
            if self.synthesizer is None:
                raise RuntimeError("no speech synthesis adapter is configured")
            if not isinstance(response.answer, str) or not response.answer.strip():
                status = "VOICE_OUTPUT_NOT_AVAILABLE"
            else:
                generated = self.synthesizer.synthesize(
                    text=response.answer,
                    language=language,
                    voice_id=voice_id,
                )
                if not isinstance(generated, bytes) or not generated:
                    raise ValueError("speech synthesizer returned empty or unsupported audio")
                speech_audio = generated
                status = "VOICE_RESPONSE_READY"

        return MintraVoiceResult(
            status=status,
            transcript=transcript,
            agent_response=response,
            speech_audio=speech_audio,
            audio_retained=False,
            transcript_persisted=False,
            external_action_executed=False,
            limitations=(
                "Microphone capture and speaker playback belong to the host application.",
                "Recognizer and synthesizer behavior, network use, and data retention depend on injected adapters.",
                "Consent and authorization flags are caller assertions; production hosts must enforce trusted permissions.",
                "MINTRA processes the transcript through its existing agent and does not execute requested actions.",
                "Raw audio and transcripts are not persisted by this circuit.",
            ),
        )
