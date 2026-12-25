import unittest

from src.mintra_video_editing_circuit import MintraVideoEditingCircuit


MP4 = b"\\x00\\x00\\x00\\x18ftypisom" + b"source"


class FakeVideoRenderer:
    def __init__(self, output=None, output_type="video/mp4"):
        self.output = output or b"\\x00\\x00\\x00\\x18ftypisom" + b"rendered"
        self.output_type = output_type
        self.calls = []

    def render_video(self, *, clips, timeline, output_content_type):
        self.calls.append((clips, timeline, output_content_type))
        return self.output, self.output_type


class MintraVideoEditingCircuitTests(unittest.TestCase):
    def setUp(self):
        self.adapter = FakeVideoRenderer()
        self.circuit = MintraVideoEditingCircuit(self.adapter)
        self.clips = [{"clip_id": "clip-1", "data": MP4, "content_type": "video/mp4"}]
        self.timeline = [{
            "clip_id": "clip-1", "timeline_start_ms": 0,
            "source_start_ms": 1000, "source_end_ms": 4000,
        }]

    def edit(self, **overrides):
        options = {
            "consent_to_edit": True, "physical_user_gesture": True,
            "video_editing_enabled": True, "adapter_authorized": True,
        }
        options.update(overrides)
        return self.circuit.edit(self.clips, self.timeline, **options)

    def test_requires_gesture_consent_feature_and_adapter_authorization(self):
        for key in ("physical_user_gesture", "consent_to_edit",
                    "video_editing_enabled", "adapter_authorized"):
            with self.subTest(key=key), self.assertRaises(PermissionError):
                self.edit(**{key: False})
        self.assertEqual(self.adapter.calls, [])

    def test_renders_new_video_and_preserves_source(self):
        original = self.clips[0]["data"]
        result = self.edit()
        self.assertEqual(result.status, "EDITED_VIDEO_READY")
        self.assertEqual(result.output_video, self.adapter.output)
        self.assertEqual(self.clips[0]["data"], original)
        self.assertFalse(result.source_overwritten)
        self.assertFalse(result.media_persisted_by_circuit)
        self.assertEqual(len(self.adapter.calls), 1)
        self.assertEqual(self.adapter.calls[0][1][0]["source_start_ms"], 1000)

    def test_rejects_bad_source_or_timeline_before_adapter(self):
        with self.assertRaises(ValueError):
            self.circuit.edit(
                [{"clip_id": "x", "data": b"not-video", "content_type": "video/mp4"}],
                self.timeline, consent_to_edit=True, physical_user_gesture=True,
                video_editing_enabled=True, adapter_authorized=True,
            )
        with self.assertRaises(ValueError):
            self.circuit.edit(
                self.clips, [{"clip_id": "missing", "timeline_start_ms": 0,
                              "source_start_ms": 0, "source_end_ms": 10}],
                consent_to_edit=True, physical_user_gesture=True,
                video_editing_enabled=True, adapter_authorized=True,
            )
        self.assertEqual(self.adapter.calls, [])

    def test_rejects_duplicate_ids_and_invalid_ranges(self):
        duplicate = self.clips + [dict(self.clips[0])]
        with self.assertRaises(ValueError):
            self.circuit.edit(
                duplicate, self.timeline, consent_to_edit=True,
                physical_user_gesture=True, video_editing_enabled=True,
                adapter_authorized=True,
            )
        invalid = [dict(self.timeline[0], source_end_ms=0)]
        with self.assertRaises(ValueError):
            self.circuit.edit(
                self.clips, invalid, consent_to_edit=True,
                physical_user_gesture=True, video_editing_enabled=True,
                adapter_authorized=True,
            )
        self.assertEqual(self.adapter.calls, [])

    def test_rejects_invalid_adapter_output(self):
        self.adapter.output = b"not-video"
        with self.assertRaises(ValueError):
            self.edit()

    def test_returns_real_sha256_fingerprints(self):
        result = self.edit()
        self.assertEqual(len(result.source_sha256[0][1]), 64)
        self.assertEqual(len(result.output_sha256), 64)

    def test_inspect_does_not_call_adapter_or_claim_native_codec(self):
        report = self.circuit.inspect()
        self.assertTrue(report["requires_explicit_edit_consent"])
        self.assertFalse(report["source_overwritten"])
        self.assertFalse(report["native_codec_connected"])
        self.assertEqual(self.adapter.calls, [])


if __name__ == "__main__":
    unittest.main()
