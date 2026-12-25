import unittest

from src.mintra_agent import MINTRAAgent
from src.mintra_call_recording import MintraCallRecordingCircuit
from src.mintra_circuit_hub import MintraCircuitHub


class FakeProvider:
    def generate(self, *, system_prompt, user_message, evidence):
        return "review"


class FakeTelephony:
    def __init__(self):
        self.calls = []
    def start_call(self, *, destination):
        self.calls.append(("start", destination))
        return "call-001"
    def end_call(self, *, call_id):
        self.calls.append(("end", call_id))
        return {"ended": True}


class FakeStorage:
    def __init__(self):
        self.saved = []
    def store_recording(self, *, call_id, audio_bytes, metadata):
        self.saved.append((call_id, audio_bytes, metadata))
        return {"storage_id": "recording-001"}


class MintraCallRecordingTests(unittest.TestCase):
    def setUp(self):
        self.agent = MINTRAAgent(FakeProvider())
        self.telephony = FakeTelephony()
        self.storage = FakeStorage()
        self.circuit = MintraCallRecordingCircuit(
            self.agent, self.telephony, self.storage
        )

    def test_call_requires_explicit_user_authorization(self):
        with self.assertRaises(PermissionError):
            self.circuit.start_call(destination="+66000000000")
        self.assertEqual(self.telephony.calls, [])

    def test_start_and_end_call_are_explicitly_authorized(self):
        started = self.circuit.start_call(
            destination="+66000000000", user_authorized=True
        )
        self.assertEqual(started.status, "ACTIVE")
        with self.assertRaises(PermissionError):
            self.circuit.end_call(call_id=started.call_id)
        ended = self.circuit.end_call(
            call_id=started.call_id, user_authorized=True
        )
        self.assertEqual(ended["status"], "ENDED")

    def test_recording_requires_all_participant_consents(self):
        call = self.circuit.start_call(
            destination="+66000000000", user_authorized=True
        )
        args = dict(
            call_id=call.call_id, audio_bytes=b"sample-audio",
            participant_ids=("caller", "callee"),
            user_authorized=True,
        )
        with self.assertRaises(PermissionError):
            self.circuit.save_recording(
                **args, participant_consents={"caller": True}
            )
        with self.assertRaises(PermissionError):
            self.circuit.save_recording(
                **args, participant_consents={"caller": True, "callee": False}
            )
        self.assertEqual(self.storage.saved, [])

    def test_recording_saves_with_all_consents_and_real_sha256(self):
        import hashlib
        call = self.circuit.start_call(
            destination="+66000000000", user_authorized=True
        )
        audio = b"sample-audio"
        result = self.circuit.save_recording(
            call_id=call.call_id, audio_bytes=audio,
            participant_ids=("caller", "callee"),
            participant_consents={"caller": True, "callee": True},
            user_authorized=True,
        )
        self.assertEqual(result["status"], "RECORDING_SAVED")
        self.assertEqual(result["recording_sha256"], hashlib.sha256(audio).hexdigest())
        self.assertEqual(self.storage.saved[0][1], audio)
        self.assertFalse(result["audio_retained_by_circuit"])

    def test_recording_is_disabled_without_storage_adapter(self):
        circuit = MintraCallRecordingCircuit(self.agent, self.telephony)
        call = circuit.start_call(destination="contact", user_authorized=True)
        with self.assertRaises(RuntimeError):
            circuit.save_recording(
                call_id=call.call_id, audio_bytes=b"audio",
                participant_ids=("a",), participant_consents={"a": True},
                user_authorized=True,
            )

    def test_duplicate_recording_is_rejected(self):
        call = self.circuit.start_call(destination="contact", user_authorized=True)
        args = dict(
            call_id=call.call_id, audio_bytes=b"audio",
            participant_ids=("a",), participant_consents={"a": True},
            user_authorized=True,
        )
        self.circuit.save_recording(**args)
        with self.assertRaises(ValueError):
            self.circuit.save_recording(**args)

    def test_invalid_participants_and_audio_are_rejected(self):
        call = self.circuit.start_call(destination="contact", user_authorized=True)
        base = dict(call_id=call.call_id, audio_bytes=b"audio",
                    user_authorized=True)
        with self.assertRaises(ValueError):
            self.circuit.save_recording(
                **base, participant_ids=("a", "a"),
                participant_consents={"a": True}
            )
        with self.assertRaises(ValueError):
            self.circuit.save_recording(
                **{**base, "audio_bytes": b""},
                participant_ids=("a",), participant_consents={"a": True}
            )

    def test_hub_connects_call_circuit_to_same_agent(self):
        hub = MintraCircuitHub(self.agent, call_recording=self.circuit)
        report = hub.inspect()
        self.assertIn("CALL_RECORDING", report.connected_circuits)
        self.assertTrue(report.call_recording_circuit_connected)
        result = hub.start_call(destination="contact", user_authorized=True)
        self.assertEqual(result.status, "ACTIVE")
        self.assertEqual(hub.inspect_call(call_id=result.call_id)["status"], "ACTIVE")

    def test_hub_rejects_circuit_using_different_agent(self):
        other = MINTRAAgent(FakeProvider())
        circuit = MintraCallRecordingCircuit(other, self.telephony)
        with self.assertRaises(ValueError):
            MintraCircuitHub(self.agent, call_recording=circuit)

    def test_inspection_discloses_privacy_boundaries(self):
        report = self.circuit.inspect()
        self.assertTrue(report["recording_consent_required_for_all_participants"])
        self.assertFalse(report["recording_enabled_by_default"])
        self.assertFalse(report["microphone_access_by_circuit"])
        self.assertFalse(report["filesystem_access_by_circuit"])


if __name__ == "__main__":
    unittest.main()
