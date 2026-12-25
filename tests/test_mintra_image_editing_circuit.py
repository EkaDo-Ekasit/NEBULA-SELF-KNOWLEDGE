import unittest

from src.mintra_image_editing_circuit import MintraImageEditingCircuit


class FakeImageEditor:
    def __init__(self, output=None, output_type="image/png"):
        self.output = output or b"\x89PNG\r\n\x1a\n" + b"edited"
        self.output_type = output_type
        self.calls = []

    def edit_image(self, *, image_bytes, content_type, instruction, output_type):
        self.calls.append((image_bytes, content_type, instruction, output_type))
        return self.output, self.output_type


class MintraImageEditingCircuitTests(unittest.TestCase):
    def setUp(self):
        self.adapter = FakeImageEditor()
        self.circuit = MintraImageEditingCircuit(self.adapter)
        self.source = b"\xff\xd8\xff" + b"source-jpeg"

    def edit(self, **overrides):
        options = {
            "content_type": "image/jpeg",
            "instruction": "Remove the background and keep the subject unchanged.",
            "consent_to_edit": True,
            "physical_user_gesture": True,
            "image_editing_enabled": True,
            "adapter_authorized": True,
        }
        options.update(overrides)
        return self.circuit.edit(self.source, **options)

    def test_requires_gesture_consent_feature_and_adapter_authorization(self):
        for key in ("physical_user_gesture", "consent_to_edit",
                    "image_editing_enabled", "adapter_authorized"):
            args = {key: False}
            with self.subTest(key=key), self.assertRaises(PermissionError):
                self.edit(**args)
        self.assertEqual(self.adapter.calls, [])

    def test_edits_one_image_and_preserves_original(self):
        result = self.edit()
        self.assertEqual(result.status, "EDITED_IMAGE_READY")
        self.assertEqual(result.edited_image, self.adapter.output)
        self.assertEqual(self.source, b"\xff\xd8\xff" + b"source-jpeg")
        self.assertFalse(result.source_overwritten)
        self.assertFalse(result.source_retained_by_circuit)
        self.assertFalse(result.output_persisted_by_circuit)
        self.assertEqual(len(self.adapter.calls), 1)

    def test_rejects_unsupported_or_mismatched_source(self):
        with self.assertRaises(ValueError):
            self.edit(content_type="image/gif")
        with self.assertRaises(ValueError):
            self.circuit.edit(
                b"not-a-png", content_type="image/png",
                instruction="Edit", consent_to_edit=True,
                physical_user_gesture=True, image_editing_enabled=True,
                adapter_authorized=True,
            )
        self.assertEqual(self.adapter.calls, [])

    def test_rejects_empty_oversized_or_invalid_instruction(self):
        with self.assertRaises(ValueError):
            self.circuit.edit(
                b"", content_type="image/jpeg", instruction="Edit",
                consent_to_edit=True, physical_user_gesture=True,
                image_editing_enabled=True, adapter_authorized=True,
            )
        small = MintraImageEditingCircuit(self.adapter, max_image_bytes=4)
        with self.assertRaises(ValueError):
            small.edit(
                self.source, content_type="image/jpeg", instruction="Edit",
                consent_to_edit=True, physical_user_gesture=True,
                image_editing_enabled=True, adapter_authorized=True,
            )
        with self.assertRaises(ValueError):
            self.edit(instruction=" ")

    def test_rejects_invalid_adapter_output(self):
        self.adapter.output = b"not-an-image"
        with self.assertRaises(ValueError):
            self.edit()
        self.adapter.output = b"\x89PNG\r\n\x1a\n" + b"oversized"
        small = MintraImageEditingCircuit(self.adapter, max_image_bytes=4)
        with self.assertRaises(ValueError):
            small.edit(
                self.source, content_type="image/jpeg", instruction="Edit",
                consent_to_edit=True, physical_user_gesture=True,
                image_editing_enabled=True, adapter_authorized=True,
            )

    def test_returns_real_sha256_fingerprints(self):
        result = self.edit()
        self.assertEqual(len(result.source_sha256), 64)
        self.assertEqual(len(result.output_sha256), 64)
        self.assertNotEqual(result.source_sha256, result.output_sha256)

    def test_inspect_does_not_call_adapter(self):
        report = self.circuit.inspect()
        self.assertTrue(report["requires_direct_user_gesture"])
        self.assertFalse(report["source_overwritten"])
        self.assertEqual(self.adapter.calls, [])


if __name__ == "__main__":
    unittest.main()
