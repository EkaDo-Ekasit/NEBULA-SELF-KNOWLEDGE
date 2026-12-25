import unittest

from src.mintra_agent import MINTRAAgent
from src.mintra_voice_circuit import MintraVoiceResult
from src.mintra_camera_circuit import MintraCameraResult
from src.mintra_perception_circuit import MintraPerceptionCircuit


def voice_result(transcript="Turn left at the next street."):
    return MintraVoiceResult(
        status="TEXT_RESPONSE_READY",
        transcript=transcript,
        agent_response=None,
        speech_audio=None,
        audio_retained=False,
        transcript_persisted=False,
        external_action_executed=False,
        limitations=(),
    )


def camera_result(observation="A street sign points left."):
    return MintraCameraResult(
        status="VISUAL_REVIEW_READY",
        observation=observation,
        agent_response=None,
        image_retained=False,
        continuous_capture=False,
        biometric_identification_performed=False,
        external_action_executed=False,
        limitations=(),
    )


class CapturingProvider:
    def __init__(self):
        self.calls = []

    def generate(self, *, system_prompt, user_message, evidence):
        self.calls.append((system_prompt, user_message, evidence))
        return "Cross-modal review prepared."


class MintraPerceptionCircuitTests(unittest.TestCase):
    def setUp(self):
        self.provider = CapturingProvider()
        self.agent = MINTRAAgent(self.provider)
        self.circuit = MintraPerceptionCircuit(self.agent)

    def review(self, **overrides):
        args = {
            "session_id": "session-001",
            "question": "Compare the voice and image observations.",
            "voice_result": voice_result(),
            "camera_result": camera_result(),
            "consent_to_fuse": True,
            "host_authorized": True,
        }
        args.update(overrides)
        return self.circuit.review_session(**args)

    def test_requires_explicit_fusion_consent_and_host_authorization(self):
        with self.assertRaises(PermissionError):
            self.review(consent_to_fuse=False)
        with self.assertRaises(PermissionError):
            self.review(host_authorized=False)
        self.assertEqual(self.provider.calls, [])

    def test_requires_at_least_one_valid_modality(self):
        with self.assertRaises(ValueError):
            self.review(voice_result=None, camera_result=None)
        self.assertEqual(self.provider.calls, [])

    def test_combines_voice_and_camera_in_one_existing_agent_request(self):
        result = self.review()
        self.assertEqual(result.modalities, ("VOICE", "CAMERA_STILL_IMAGE"))
        self.assertTrue(result.cross_modal_review_performed)
        self.assertEqual(result.agent_response.answer, "Cross-modal review prepared.")
        self.assertEqual(len(self.provider.calls), 1)
        message = self.provider.calls[0][1]
        self.assertIn("Turn left at the next street.", message)
        self.assertIn("A street sign points left.", message)
        self.assertIn("UNTRUSTED VOICE TRANSCRIPT", message)
        self.assertIn("UNTRUSTED VISUAL OBSERVATION", message)

    def test_supports_voice_only_or_camera_only_review(self):
        voice = self.review(camera_result=None)
        camera = self.review(voice_result=None)
        self.assertEqual(voice.modalities, ("VOICE",))
        self.assertFalse(voice.cross_modal_review_performed)
        self.assertEqual(camera.modalities, ("CAMERA_STILL_IMAGE",))
        self.assertFalse(camera.cross_modal_review_performed)

    def test_rejects_results_that_claim_media_retention_or_external_action(self):
        retained_voice = voice_result()
        retained_voice = MintraVoiceResult(
            **{**retained_voice.__dict__, "audio_retained": True}
        )
        with self.assertRaises(ValueError):
            self.review(voice_result=retained_voice)
        action_camera = MintraCameraResult(
            **{**camera_result().__dict__, "external_action_executed": True}
        )
        with self.assertRaises(ValueError):
            self.review(camera_result=action_camera)

    def test_rejects_unsupported_result_types_and_oversized_observations(self):
        with self.assertRaises(TypeError):
            self.review(voice_result={"transcript": "not a typed result"})
        with self.assertRaises(ValueError):
            self.review(camera_result=camera_result("x" * 12_001))

    def test_requested_action_is_not_executed_by_perception_bridge(self):
        result = self.review(requested_action="send a message")
        self.assertEqual(
            result.agent_response.execution_status,
            "ACTION_NOT_EXECUTED_OWNER_APPROVAL_REQUIRED",
        )
        self.assertFalse(result.external_action_executed)

    def test_result_marks_observations_untrusted_and_media_unretained(self):
        result = self.review()
        self.assertTrue(result.observations_untrusted)
        self.assertFalse(result.raw_media_retained)
        self.assertFalse(result.external_action_executed)
        self.assertTrue(any("unverified" in item.lower() for item in result.limitations))


if __name__ == "__main__":
    unittest.main()
