import unittest

from src.mintra_agent import MINTRAAgent
from src.mintra_voice_circuit import MintraVoiceCircuit
from src.mintra_microphone_circuit import MintraMicrophoneCircuit
from src.mintra_circuit_hub import MintraCircuitHub


class FakeProvider:
    def generate(self, **kwargs):
        return "response"


class FakeRecognizer:
    def transcribe(self, *, audio_bytes, content_type, language):
        return "hello from microphone"


class FakeMicrophone:
    def __init__(self, permission=True, captured=(b"audio", "audio/wav")):
        self.permission = permission
        self.captured = captured
        self.permission_checks = 0
        self.capture_calls = 0

    def is_permission_granted(self):
        self.permission_checks += 1
        return self.permission

    def capture_once(self, *, max_bytes):
        self.capture_calls += 1
        self.asserted_limit = max_bytes
        return self.captured


class MintraMicrophoneCircuitTests(unittest.TestCase):
    def setUp(self):
        self.agent = MINTRAAgent(FakeProvider())
        self.voice = MintraVoiceCircuit(self.agent, FakeRecognizer())
        self.microphone = FakeMicrophone()
        self.circuit = MintraMicrophoneCircuit(
            self.agent, self.voice, self.microphone, max_capture_bytes=1024
        )

    def capture(self, **overrides):
        options = dict(
            physical_user_gesture=True, consent_to_record=True,
            consent_to_process=True, microphone_enabled=True,
            voice_input_enabled=True, recognizer_authorized=True,
            language="th-TH",
        )
        options.update(overrides)
        return self.circuit.capture_and_process(**options)

    def test_capture_requires_user_gesture_and_both_consents(self):
        for changes in (
            {"physical_user_gesture": False},
            {"consent_to_record": False},
            {"consent_to_process": False},
            {"microphone_enabled": False},
            {"voice_input_enabled": False},
            {"recognizer_authorized": False},
        ):
            with self.subTest(changes=changes), self.assertRaises(PermissionError):
                self.capture(**changes)
        self.assertEqual(self.microphone.capture_calls, 0)

    def test_permission_is_revalidated_before_capture(self):
        self.microphone.permission = False
        with self.assertRaises(PermissionError):
            self.capture()
        self.assertEqual(self.microphone.capture_calls, 0)
        self.assertEqual(self.microphone.permission_checks, 1)

    def test_permission_oracle_error_fails_closed(self):
        def broken():
            raise RuntimeError("permission state unavailable")
        self.microphone.is_permission_granted = broken
        with self.assertRaises(PermissionError):
            self.capture()
        self.assertEqual(self.microphone.capture_calls, 0)

    def test_one_shot_capture_routes_to_existing_voice_circuit(self):
        result = self.capture()
        self.assertEqual(result["status"], "PROCESSED")
        self.assertEqual(result["voice_result"].transcript, "hello from microphone")
        self.assertEqual(result["capture_mode"], "ONE_SHOT_PUSH_TO_TALK")
        self.assertFalse(result["continuous_capture"])
        self.assertFalse(result["background_capture"])
        self.assertEqual(self.microphone.capture_calls, 1)
        self.assertEqual(self.microphone.asserted_limit, 1024)

    def test_invalid_or_oversized_capture_is_rejected(self):
        self.microphone.captured = (b"", "audio/wav")
        with self.assertRaises(ValueError):
            self.capture()
        self.microphone.captured = (b"x" * 1025, "audio/wav")
        with self.assertRaises(ValueError):
            self.capture()
        self.microphone.captured = (b"audio", "application/octet-stream")
        with self.assertRaises(ValueError):
            self.capture()

    def test_inspection_does_not_probe_hardware(self):
        before = self.microphone.permission_checks
        report = self.circuit.inspect()
        self.assertEqual(report["capture_mode"], "ONE_SHOT_PUSH_TO_TALK")
        self.assertTrue(report["requires_direct_user_gesture"])
        self.assertFalse(report["continuous_capture"])
        self.assertEqual(self.microphone.permission_checks, before)

    def test_hub_requires_same_agent_and_routes_microphone(self):
        hub = MintraCircuitHub(self.agent, voice=self.voice, microphone=self.circuit)
        self.assertIn("MICROPHONE", hub.inspect().connected_circuits)
        with self.assertRaises(RuntimeError):
            MintraCircuitHub(self.agent).capture_microphone_and_process()
        self.assertEqual(hub.capture_microphone_and_process(
            physical_user_gesture=True, consent_to_record=True,
            consent_to_process=True, microphone_enabled=True,
            voice_input_enabled=True, recognizer_authorized=True,
        )["status"], "PROCESSED")

    def test_hub_rejects_wrong_agent(self):
        other = MINTRAAgent(FakeProvider())
        other_voice = MintraVoiceCircuit(other, FakeRecognizer())
        other_mic = MintraMicrophoneCircuit(other, other_voice, FakeMicrophone())
        with self.assertRaises(ValueError):
            MintraCircuitHub(self.agent, microphone=other_mic)


if __name__ == "__main__":
    unittest.main()
