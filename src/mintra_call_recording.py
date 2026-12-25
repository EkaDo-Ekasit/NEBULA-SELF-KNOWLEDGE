"""Consent-gated call control and recording orchestration for MINTRA.

Telephony, audio capture, and recording storage are host-injected adapters.
This module never accesses a phone, microphone, network, or filesystem itself.
Recording requires affirmative consent from every declared participant.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from typing import Protocol


DEFAULT_MAX_RECORDING_BYTES = 50 * 1024 * 1024


class TelephonyAdapter(Protocol):
    def start_call(self, *, destination: str) -> str:
        ...

    def end_call(self, *, call_id: str) -> object:
        ...


class RecordingStorageAdapter(Protocol):
    def store_recording(self, *, call_id: str, audio_bytes: bytes,
                        metadata: dict) -> dict:
        ...


@dataclass(frozen=True)
class MintraCallResult:
    call_id: str
    status: str
    started_at: str
    recording_enabled: bool
    recording_saved: bool
    external_action_executed: bool
    limitations: tuple[str, ...]


class MintraCallRecordingCircuit:
    """Explicit call lifecycle and separately consent-gated recording."""

    def __init__(
        self,
        agent,
        telephony: TelephonyAdapter,
        recording_storage: RecordingStorageAdapter | None = None,
        *,
        max_recording_bytes: int = DEFAULT_MAX_RECORDING_BYTES,
    ) -> None:
        from src.mintra_agent import MINTRAAgent

        if not isinstance(agent, MINTRAAgent):
            raise TypeError("agent must be an existing MINTRAAgent instance")
        if not callable(getattr(telephony, "start_call", None)) or not callable(
            getattr(telephony, "end_call", None)
        ):
            raise TypeError("telephony adapter must implement start_call and end_call")
        if recording_storage is not None and not callable(
            getattr(recording_storage, "store_recording", None)
        ):
            raise TypeError("recording storage must implement store_recording")
        if (isinstance(max_recording_bytes, bool)
                or not isinstance(max_recording_bytes, int)
                or not 1 <= max_recording_bytes <= 500 * 1024 * 1024):
            raise ValueError("max_recording_bytes is outside the permitted range")
        self.agent = agent
        self.telephony = telephony
        self.recording_storage = recording_storage
        self.max_recording_bytes = max_recording_bytes
        self._calls: dict[str, dict] = {}

    @staticmethod
    def _timestamp() -> str:
        return datetime.now(timezone.utc).isoformat()

    def start_call(
        self, *, destination: str, user_authorized: bool = False,
        purpose: str | None = None,
    ) -> MintraCallResult:
        if user_authorized is not True:
            raise PermissionError("explicit user_authorized=True is required to place a call")
        if not isinstance(destination, str) or not destination.strip() or len(destination) > 128:
            raise ValueError("destination must be non-empty bounded text")
        if purpose is not None and (
            not isinstance(purpose, str) or not purpose.strip() or len(purpose) > 500
        ):
            raise ValueError("purpose must be non-empty bounded text when supplied")
        call_id = self.telephony.start_call(destination=destination.strip())
        if not isinstance(call_id, str) or not call_id.strip() or len(call_id) > 256:
            raise ValueError("telephony adapter returned an invalid call_id")
        if call_id in self._calls:
            raise ValueError("telephony adapter returned a duplicate active or historical call_id")
        started_at = self._timestamp()
        self._calls[call_id] = {
            "status": "ACTIVE",
            "started_at": started_at,
            "ended_at": None,
            "purpose": purpose,
            "recording_saved": False,
            "recording_sha256": None,
        }
        return MintraCallResult(
            call_id=call_id, status="ACTIVE", started_at=started_at,
            recording_enabled=False, recording_saved=False,
            external_action_executed=True,
            limitations=(
                "Call placement was delegated to the explicitly injected telephony adapter.",
                "This circuit does not capture microphone or telephone audio.",
                "Recording is a separate operation requiring all-participant consent.",
            ),
        )

    def end_call(self, *, call_id: str, user_authorized: bool = False) -> dict:
        if user_authorized is not True:
            raise PermissionError("explicit user_authorized=True is required to end a call")
        call = self._get_call(call_id)
        if call["status"] != "ACTIVE":
            raise ValueError("only an active call can be ended")
        adapter_result = self.telephony.end_call(call_id=call_id)
        call["status"] = "ENDED"
        call["ended_at"] = self._timestamp()
        return {
            "call_id": call_id, "status": "ENDED",
            "ended_at": call["ended_at"], "adapter_result": adapter_result,
            "external_action_executed": True,
        }

    def save_recording(
        self, *, call_id: str, audio_bytes: bytes,
        participant_ids: tuple[str, ...] | list[str],
        participant_consents: dict[str, bool],
        user_authorized: bool = False,
    ) -> dict:
        """Persist host-supplied audio only after explicit consent from all participants."""
        call = self._get_call(call_id)
        if user_authorized is not True:
            raise PermissionError("explicit user_authorized=True is required to save a recording")
        if call["status"] not in ("ACTIVE", "ENDED"):
            raise ValueError("recording requires a known call")
        if not isinstance(audio_bytes, bytes) or not audio_bytes:
            raise ValueError("audio_bytes must be non-empty bytes")
        if len(audio_bytes) > self.max_recording_bytes:
            raise ValueError("recording exceeds max_recording_bytes")
        if not isinstance(participant_ids, (tuple, list)) or not participant_ids:
            raise ValueError("participant_ids must identify every participant")
        if any(not isinstance(item, str) or not item.strip() or len(item) > 256
               for item in participant_ids):
            raise ValueError("participant IDs must be non-empty bounded strings")
        if len(set(participant_ids)) != len(participant_ids):
            raise ValueError("participant IDs must be unique")
        if not isinstance(participant_consents, dict):
            raise ValueError("participant_consents must be a mapping")
        if set(participant_consents) != set(participant_ids):
            raise PermissionError("consent must be supplied for every declared participant")
        if any(value is not True for value in participant_consents.values()):
            raise PermissionError("affirmative recording consent from every participant is required")
        if self.recording_storage is None:
            raise RuntimeError("no recording storage adapter is configured")
        if call["recording_saved"]:
            raise ValueError("a recording has already been saved for this call")
        digest = hashlib.sha256(audio_bytes).hexdigest()
        metadata = {
            "schema": "nebula.mintra_call_recording/1",
            "call_id": call_id,
            "participant_ids": list(participant_ids),
            "consent_recorded": True,
            "consent_method": "caller_supplied_explicit_per_participant",
            "recording_sha256": digest,
            "recording_bytes": len(audio_bytes),
        }
        receipt = self.recording_storage.store_recording(
            call_id=call_id, audio_bytes=audio_bytes, metadata=metadata
        )
        if not isinstance(receipt, dict):
            raise TypeError("recording storage adapter must return a receipt dict")
        call["recording_saved"] = True
        call["recording_sha256"] = digest
        return {
            "schema": "nebula.mintra_call_recording/1",
            "call_id": call_id,
            "status": "RECORDING_SAVED",
            "recording_sha256": digest,
            "recording_bytes": len(audio_bytes),
            "participant_count": len(participant_ids),
            "storage_receipt": receipt,
            "audio_retained_by_circuit": False,
            "external_storage_invoked": True,
        }

    def inspect_call(self, *, call_id: str) -> dict:
        call = self._get_call(call_id)
        return {
            "call_id": call_id,
            "status": call["status"],
            "started_at": call["started_at"],
            "ended_at": call["ended_at"],
            "recording_saved": call["recording_saved"],
            "recording_sha256": call["recording_sha256"],
            "recording_audio_retained_by_circuit": False,
        }

    def inspect(self) -> dict:
        return {
            "schema": "nebula.mintra_call_recording_circuit/1",
            "agent_identity": "MINTRA",
            "shared_agent_instance": True,
            "telephony_adapter_configured": True,
            "recording_storage_configured": self.recording_storage is not None,
            "call_count": len(self._calls),
            "active_call_count": sum(c["status"] == "ACTIVE" for c in self._calls.values()),
            "recording_consent_required_for_all_participants": True,
            "recording_enabled_by_default": False,
            "microphone_access_by_circuit": False,
            "network_access_by_circuit": False,
            "filesystem_access_by_circuit": False,
        }

    def _get_call(self, call_id: str) -> dict:
        if not isinstance(call_id, str) or call_id not in self._calls:
            raise KeyError("unknown call_id")
        return self._calls[call_id]
