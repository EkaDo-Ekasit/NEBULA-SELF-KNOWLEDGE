import unittest

from src.mintra_agent import MINTRAAgent
from src.mintra_camera_circuit import MintraCameraCircuit


class FakeVisionAdapter:
    def __init__(self, observation="A red cup is visible on a wooden table."):
        self.observation = observation
        self.calls = []

    def analyze_image(self, *, image_bytes, content_type, question):
        self.calls.append((image_bytes, content_type, question))
        return self.observation


class MintraCameraCircuitTests(unittest.TestCase):
    def setUp(self):
        self.adapter = FakeVisionAdapter()
        self.circuit = MintraCameraCircuit(MINTRAAgent(), self.adapter)
        self.image = b"fixture-image"

    def analyze(self, **overrides):
        args = {
            "content_type": "image/jpeg",
            "question": "Describe the visible objects.",
            "consent_to_process": True,
            "camera_enabled": True,
            "camera_authorized": True,
        }
        args.update(overrides)
        return self.circuit.analyze_frame(self.image, **args)

    def test_requires_explicit_consent(self):
        with self.assertRaises(PermissionError):
            self.analyze(consent_to_process=False)
        self.assertEqual(self.adapter.calls, [])

    def test_requires_enabled_and_authorized_camera_input(self):
        with self.assertRaises(PermissionError):
            self.analyze(camera_enabled=False)
        with self.assertRaises(PermissionError):
            self.analyze(camera_authorized=False)
        self.assertEqual(self.adapter.calls, [])

    def test_one_frame_flows_through_adapter_into_existing_mintra_agent(self):
        result = self.analyze()
        self.assertEqual(result.observation, self.adapter.observation)
        self.assertEqual(result.agent_response.status, "MODEL_NOT_CONFIGURED")
        self.assertEqual(result.status, "VISUAL_REVIEW_READY")
        self.assertEqual(len(self.adapter.calls), 1)
        self.assertEqual(self.adapter.calls[0][1], "image/jpeg")
        self.assertFalse(result.image_retained)
        self.assertFalse(result.continuous_capture)
        self.assertFalse(result.biometric_identification_performed)
        self.assertFalse(result.external_action_executed)

    def test_rejects_unsupported_type_empty_or_oversized_image(self):
        with self.assertRaises(ValueError):
            self.analyze(content_type="video/mp4")
        with self.assertRaises(ValueError):
            self.circuit.analyze_frame(
                b"", content_type="image/jpeg", question="Describe",
                consent_to_process=True, camera_enabled=True, camera_authorized=True,
            )
        small = MintraCameraCircuit(
            MINTRAAgent(), self.adapter, max_image_bytes=2
        )
        with self.assertRaises(ValueError):
            small.analyze_frame(
                b"too-large", content_type="image/jpeg", question="Describe",
                consent_to_process=True, camera_enabled=True, camera_authorized=True,
            )

    def test_rejects_invalid_question_and_empty_observation(self):
        with self.assertRaises(ValueError):
            self.analyze(question=" ")
        self.adapter.observation = " "
        with self.assertRaises(ValueError):
            self.analyze()

    def test_routes_observation_as_untrusted_text_to_existing_agent(self):
        class CapturingProvider:
            def __init__(self):
                self.message = None

            def generate(self, *, system_prompt, user_message, evidence):
                self.message = user_message
                return "Review prepared."

        provider = CapturingProvider()
        agent = MINTRAAgent(provider)
        circuit = MintraCameraCircuit(agent, self.adapter)
        result = circuit.analyze_frame(
            self.image, content_type="image/jpeg",
            question="Describe the visible objects.",
            consent_to_process=True, camera_enabled=True,
            camera_authorized=True,
        )
        self.assertIn("Untrusted visual observation", provider.message)
        self.assertIn(self.adapter.observation, provider.message)
        self.assertFalse(result.external_action_executed)
        self.assertEqual(result.agent_response.answer, "Review prepared.")

    def test_rejects_oversized_observation(self):
        self.adapter.observation = "x" * 12_001
        with self.assertRaises(ValueError):
            self.analyze()


if __name__ == "__main__":
    unittest.main()
