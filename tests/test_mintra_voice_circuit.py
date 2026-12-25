import unittest

from src.mintra_agent import MINTRAAgent
from src.mintra_voice_circuit import MintraVoiceCircuit


class FakeRecognizer:
    def __init__(self, transcript="สวัสดี MINTRA"):
        self.transcript = transcript
        self.calls = []

    def transcribe(self, *, audio_bytes, content_type, language):
        self.calls.append((audio_bytes, content_type, language))
        return self.transcript


class FakeSynthesizer:
    def __init__(self, audio=b"synthetic-speech"):
        self.audio = audio
        self.calls = []

    def synthesize(self, *, text, language, voice_id):
        self.calls.append((text, language, voice_id))
        return self.audio


class MintraVoiceCircuitTests(unittest.TestCase):
    def setUp(self):
        self.recognizer = FakeRecognizer()
        self.synthesizer = FakeSynthesizer()
        self.circuit = MintraVoiceCircuit(
            MINTRAAgent(), self.recognizer, self.synthesizer
        )
        self.audio = b"fixture-audio"

    def process(self, **overrides):
        args = {
            "content_type": "audio/wav",
            "language": "th-TH",
            "consent_to_process": True,
            "voice_input_enabled": True,
            "recognizer_authorized": True,
        }
        args.update(overrides)
        return self.circuit.process_audio(self.audio, **args)

    def test_requires_explicit_consent(self):
        with self.assertRaises(PermissionError):
            self.process(consent_to_process=False)
        self.assertEqual(self.recognizer.calls, [])

    def test_requires_enabled_input_and_host_authorization(self):
        with self.assertRaises(PermissionError):
            self.process(voice_input_enabled=False)
        with self.assertRaises(PermissionError):
            self.process(recognizer_authorized=False)
        self.assertEqual(self.recognizer.calls, [])

    def test_transcribes_then_uses_existing_mintra_agent(self):
        result = self.process()
        self.assertEqual(result.transcript, "สวัสดี MINTRA")
        self.assertEqual(result.agent_response.status, "MODEL_NOT_CONFIGURED")
        self.assertEqual(result.status, "TEXT_RESPONSE_READY")
        self.assertIsNone(result.speech_audio)
        self.assertEqual(self.recognizer.calls[0][1], "audio/wav")

    def test_speech_output_requires_separate_user_request_and_enablement(self):
        result = self.process()
        self.assertEqual(self.synthesizer.calls, [])
        self.assertIsNone(result.speech_audio)
        with self.assertRaises(PermissionError):
            self.process(user_requested_audio=True, voice_output_enabled=False)
        self.assertEqual(self.synthesizer.calls, [])

    def test_no_model_answer_does_not_invent_spoken_response(self):
        result = self.process(
            user_requested_audio=True,
            voice_output_enabled=True,
        )
        self.assertEqual(result.status, "VOICE_OUTPUT_NOT_AVAILABLE")
        self.assertIsNone(result.speech_audio)
        self.assertEqual(self.synthesizer.calls, [])

    def test_successful_text_to_speech_is_returned_not_played(self):
        from src.mintra_agent import MintraProviderOutput

        class Provider:
            def generate(self, **kwargs):
                return "คำตอบจาก MINTRA"

        circuit = MintraVoiceCircuit(
            MINTRAAgent(Provider()), self.recognizer, self.synthesizer
        )
        result = circuit.process_audio(
            self.audio,
            content_type="audio/wav",
            consent_to_process=True,
            voice_input_enabled=True,
            recognizer_authorized=True,
            voice_output_enabled=True,
            user_requested_audio=True,
            language="th-TH",
            voice_id="mintra-default",
        )
        self.assertEqual(result.status, "VOICE_RESPONSE_READY")
        self.assertEqual(result.speech_audio, b"synthetic-speech")
        self.assertEqual(self.synthesizer.calls[0][0], "คำตอบจาก MINTRA")
        self.assertFalse(result.audio_retained)
        self.assertFalse(result.transcript_persisted)
        self.assertFalse(result.external_action_executed)

    def test_rejects_unsupported_type_empty_or_oversized_audio(self):
        with self.assertRaises(ValueError):
            self.process(content_type="application/octet-stream")
        with self.assertRaises(ValueError):
            self.circuit.process_audio(
                b"", content_type="audio/wav", consent_to_process=True,
                voice_input_enabled=True, recognizer_authorized=True,
            )
        small = MintraVoiceCircuit(
            MINTRAAgent(), self.recognizer, max_audio_bytes=2
        )
        with self.assertRaises(ValueError):
            small.process_audio(
                b"too-large", content_type="audio/wav",
                consent_to_process=True, voice_input_enabled=True,
                recognizer_authorized=True,
            )

    def test_rejects_empty_transcript(self):
        self.recognizer.transcript = " "
        with self.assertRaises(ValueError):
            self.process()

    def test_rejects_empty_synthesis_result_when_model_answer_exists(self):
        class Provider:
            def generate(self, **kwargs):
                return "คำตอบจาก MINTRA"

        circuit = MintraVoiceCircuit(
            MINTRAAgent(Provider()), self.recognizer, self.synthesizer
        )
        self.recognizer.transcript = "hello"
        self.synthesizer.audio = b""
        with self.assertRaises(ValueError):
            circuit.process_audio(
                self.audio, content_type="audio/wav", consent_to_process=True,
                voice_input_enabled=True, recognizer_authorized=True,
                voice_output_enabled=True, user_requested_audio=True,
            )

if __name__ == "__main__":
    unittest.main()
