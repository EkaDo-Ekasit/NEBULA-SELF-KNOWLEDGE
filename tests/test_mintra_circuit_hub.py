import unittest

from src.mintra_agent import MINTRAAgent
from src.mintra_camera_circuit import MintraCameraCircuit
from src.mintra_external_first_search import MintraExternalFirstSearchCircuit
from src.mintra_perception_circuit import MintraPerceptionCircuit
from src.mintra_voice_circuit import MintraVoiceCircuit
from src.mintra_circuit_hub import MintraCircuitHub


class FakeProvider:
    def generate(self, *, system_prompt, user_message, evidence):
        return "review"


class FakeSearch:
    def search(self, *, query, limit):
        return []


class FakeRecognizer:
    def transcribe(self, *, audio_bytes, content_type, language):
        return "spoken request"


class FakeVision:
    def analyze_image(self, *, image_bytes, content_type, question):
        return "visible object"


class MintraCircuitHubTests(unittest.TestCase):
    def setUp(self):
        self.agent = MINTRAAgent(FakeProvider())

    def test_inspect_reports_only_injected_circuits(self):
        search = MintraExternalFirstSearchCircuit(
            self.agent, FakeSearch(), FakeSearch()
        )
        hub = MintraCircuitHub(self.agent, search=search)
        report = hub.inspect()
        self.assertEqual(report.schema, "nebula.mintra_circuit_hub/1")
        self.assertEqual(report.connected_circuits, ("SEARCH",))
        self.assertEqual(
            report.unavailable_circuits, ("VOICE", "CAMERA", "CROSS_MODAL")
        )
        self.assertTrue(report.shared_agent_instance_verified)
        self.assertFalse(report.external_actions_executed)
        self.assertFalse(report.media_captured)
        self.assertFalse(report.persisted_by_hub)

    def test_rejects_circuit_using_a_different_agent_instance(self):
        other_agent = MINTRAAgent(FakeProvider())
        voice = MintraVoiceCircuit(other_agent, FakeRecognizer())
        with self.assertRaises(ValueError):
            MintraCircuitHub(self.agent, voice=voice)

    def test_rejects_wrong_circuit_type(self):
        with self.assertRaises(TypeError):
            MintraCircuitHub(self.agent, search=object())

    def test_search_requires_configured_circuit(self):
        hub = MintraCircuitHub(self.agent)
        with self.assertRaises(RuntimeError):
            hub.search("query")

    def test_search_preserves_external_first_and_authorization_gates(self):
        events = []

        class OrderedSearch:
            def __init__(self, label):
                self.label = label

            def search(self, *, query, limit):
                events.append(self.label)
                return []

        search = MintraExternalFirstSearchCircuit(
            self.agent, OrderedSearch("EXTERNAL"), OrderedSearch("INTERNAL")
        )
        hub = MintraCircuitHub(self.agent, search=search)
        with self.assertRaises(PermissionError):
            hub.search(
                "query",
                searched_at="2026-12-25T01:00:00+07:00",
                external_search_enabled=True,
                external_search_authorized=True,
                internal_search_enabled=True,
                internal_search_authorized=False,
            )
        self.assertEqual(events, [])

    def test_voice_and_camera_require_their_existing_consent_gates(self):
        voice = MintraVoiceCircuit(self.agent, FakeRecognizer())
        camera = MintraCameraCircuit(self.agent, FakeVision())
        hub = MintraCircuitHub(self.agent, voice=voice, camera=camera)
        with self.assertRaises(PermissionError):
            hub.process_audio(
                b"audio", content_type="audio/wav",
                consent_to_process=False,
                voice_input_enabled=True,
                recognizer_authorized=True,
            )
        with self.assertRaises(PermissionError):
            hub.analyze_frame(
                b"image", content_type="image/png", question="What is visible?",
                consent_to_process=False,
                camera_enabled=True,
                camera_authorized=True,
            )

    def test_cross_modal_circuit_must_share_same_agent(self):
        perception = MintraPerceptionCircuit(self.agent)
        hub = MintraCircuitHub(self.agent, perception=perception)
        self.assertEqual(hub.inspect().connected_circuits, ("CROSS_MODAL",))

    def test_cross_modal_review_keeps_explicit_consent_gate(self):
        perception = MintraPerceptionCircuit(self.agent)
        hub = MintraCircuitHub(self.agent, perception=perception)
        with self.assertRaises(PermissionError):
            hub.review_session(
                session_id="session-1",
                question="Compare observations",
                consent_to_fuse=False,
                host_authorized=True,
            )


if __name__ == "__main__":
    unittest.main()
