import unittest
from datetime import datetime, timezone

from src.mintra_agent import MINTRAAgent
from src.mintra_camera_circuit import MintraCameraCircuit
from src.mintra_external_first_search import MintraExternalFirstSearchCircuit
from src.mintra_perception_circuit import MintraPerceptionCircuit
from src.mintra_image_editing_circuit import MintraImageEditingCircuit
from src.mintra_device_file_access import MintraDeviceFileAccessCircuit
from src.mintra_file_data_management import MintraFileDataManagementCircuit
from src.mintra_video_editing_circuit import MintraVideoEditingCircuit
from src.mintra_bluetooth_auto_connect import MintraBluetoothAutoConnectCircuit
from src.mintra_voice_circuit import MintraVoiceCircuit
from src.mintra_time_circuit import MintraTimeCircuit
from src.mintra_cellular_respiration import MintraCellularRespirationKnowledge
from src.mintra_currency_knowledge import MintraCurrencyKnowledge
from src.mintra_programming_language_knowledge import MintraProgrammingLanguageKnowledge
from src.mintra_lsrw_knowledge import MintraLSRWKnowledge
from src.mintra_boredom_circuit import MintraBoredomCircuit, assess_boredom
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


class FakeImageEditor:
    def edit_image(self, *, image_bytes, content_type, instruction, output_type):
        return b"\x89PNG\r\n\x1a\n" + b"edited", "image/png"


class FakeVideoRenderer:
    def render_video(self, *, clips, timeline, output_content_type):
        return b"\x00\x00\x00\x18ftypisom" + b"rendered", "video/mp4"


class FakeClock:
    def wall_time(self):
        return datetime(2026, 12, 25, 1, 0, tzinfo=timezone.utc)

    def monotonic_ns(self):
        return 123456789


class MintraCircuitHubTests(unittest.TestCase):
    def setUp(self):
        self.agent = MINTRAAgent(FakeProvider())
        self.time = MintraTimeCircuit(self.agent, FakeClock(), clock_domain_id="hub-test-clock")

    def test_inspect_reports_only_injected_circuits(self):
        search = MintraExternalFirstSearchCircuit(
            self.agent, FakeSearch(), FakeSearch()
        )
        hub = MintraCircuitHub(self.agent, search=search)
        report = hub.inspect()
        self.assertEqual(report.schema, "nebula.mintra_circuit_hub/1")
        self.assertEqual(report.connected_circuits, ("SEARCH",))
        self.assertEqual(
            report.unavailable_circuits, ("VOICE", "CAMERA", "CROSS_MODAL", "TIME", "CELLULAR_RESPIRATION", "CURRENCY", "PROGRAMMING_LANGUAGES", "LSRW", "BOREDOM", "BACKGROUND_WORK", "CALL_RECORDING", "DEVICE_FILE_ACCESS", "MIGRATION", "MICROPHONE", "IMAGE_EDITING", "FILE_DATA_MANAGEMENT", "VIDEO_EDITING", "BLUETOOTH_AUTO_CONNECT")
        )
        self.assertFalse(report.time_source_connected)
        self.assertFalse(report.cellular_respiration_knowledge_connected)
        self.assertFalse(report.currency_knowledge_connected)
        self.assertFalse(report.programming_language_knowledge_connected)
        self.assertFalse(report.lsrw_knowledge_connected)
        self.assertTrue(report.shared_agent_instance_verified)
        self.assertFalse(report.external_actions_executed)
        self.assertFalse(report.media_captured)
        self.assertFalse(report.persisted_by_hub)
        self.assertFalse(report.image_editing_circuit_connected)
        self.assertFalse(report.file_data_management_circuit_connected)
        self.assertFalse(report.video_editing_circuit_connected)
        self.assertFalse(report.bluetooth_auto_connect_circuit_connected)

    def test_hub_routes_video_editing(self):
        circuit = MintraVideoEditingCircuit(FakeVideoRenderer())
        hub = MintraCircuitHub(self.agent, video_editing=circuit)
        self.assertTrue(hub.inspect().video_editing_circuit_connected)
        self.assertTrue(hub.inspect_video_editing()["timeline_edl_supported"])
        source = b"\x00\x00\x00\x18ftypisom" + b"source"
        result = hub.edit_video(
            [{"clip_id": "a", "data": source, "content_type": "video/mp4"}],
            [{"clip_id": "a", "timeline_start_ms": 0, "source_start_ms": 0, "source_end_ms": 1000}],
            consent_to_edit=True, physical_user_gesture=True,
            video_editing_enabled=True, adapter_authorized=True,
        )
        self.assertEqual(result.status, "EDITED_VIDEO_READY")

    def test_hub_routes_bluetooth_auto_connect(self):
        class FakeBluetooth:
            def bluetooth_enabled(self): return True
            def has_scan_permission(self): return True
            def has_connect_permission(self): return True
            def discover(self, *, timeout_seconds):
                return [{"device_id": "bonded", "name": "Speaker"}]
            def is_bonded(self, *, device_id): return True
            def connect(self, *, device_id): return True
            def disconnect(self, *, device_id): return True

        circuit = MintraBluetoothAutoConnectCircuit(
            FakeBluetooth(), approved_device_ids=("bonded",)
        )
        hub = MintraCircuitHub(self.agent, bluetooth_auto_connect=circuit)
        self.assertTrue(hub.inspect().bluetooth_auto_connect_circuit_connected)
        self.assertTrue(hub.inspect_bluetooth_auto_connect()["requires_existing_os_bond"])
        result = hub.discover_and_connect_bluetooth(
            physical_user_gesture=True, user_authorized=True,
            auto_connect_enabled=True,
        )
        self.assertEqual(result.status, "CONNECTED")

    def test_cellular_respiration_knowledge_must_share_same_agent(self):
        other = MINTRAAgent(FakeProvider())
        other_knowledge = MintraCellularRespirationKnowledge(other)
        with self.assertRaises(ValueError):
            MintraCircuitHub(self.agent, cellular_respiration=other_knowledge)

    def test_hub_routes_cellular_respiration_knowledge(self):
        knowledge = MintraCellularRespirationKnowledge(self.agent)
        hub = MintraCircuitHub(self.agent, cellular_respiration=knowledge)
        report = hub.inspect()
        self.assertIn("CELLULAR_RESPIRATION", report.connected_circuits)
        self.assertTrue(report.cellular_respiration_knowledge_connected)
        topics = hub.cellular_respiration_topics()
        self.assertEqual(len(topics), 8)
        found = hub.search_cellular_respiration("ATP synthase proton gradient")
        self.assertTrue(found)
        request = hub.prepare_cellular_respiration_request(
            "Explain oxidative phosphorylation", topic_ids=["CELL_RESP_06"]
        )
        self.assertTrue(request.evidence)
        balance = hub.cellular_respiration_energy_balance()
        self.assertEqual(balance["approximate_total_atp"], "30-32")

    def test_cellular_respiration_methods_require_configuration(self):
        hub = MintraCircuitHub(self.agent)
        with self.assertRaises(RuntimeError):
            hub.cellular_respiration_topics()

    def test_time_circuit_must_share_same_agent(self):
        other = MINTRAAgent(FakeProvider())
        other_time = MintraTimeCircuit(other, FakeClock(), clock_domain_id="other")
        with self.assertRaises(ValueError):
            MintraCircuitHub(self.agent, time=other_time)

    def test_hub_reads_time_through_injected_clock(self):
        hub = MintraCircuitHub(self.agent, time=self.time)
        report = hub.inspect()
        self.assertIn("TIME", report.connected_circuits)
        self.assertTrue(report.time_source_connected)
        self.assertEqual(hub.read_time("Asia/Bangkok").local_time,
                         "2026-12-25T08:00:00+07:00")

    def test_hub_time_circuit_does_not_schedule_deadlines(self):
        hub = MintraCircuitHub(self.agent, time=self.time)
        result = hub.assess_deadline("2026-12-25T02:00:00+00:00")
        self.assertEqual(result["status"], "NOT_DUE")
        self.assertFalse(result["notification_scheduled"])

    def test_time_methods_require_configured_circuit(self):
        hub = MintraCircuitHub(self.agent)
        with self.assertRaises(RuntimeError):
            hub.read_time()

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



    def test_currency_knowledge_must_share_same_agent(self):
        other = MINTRAAgent(FakeProvider())
        with self.assertRaises(ValueError):
            MintraCircuitHub(self.agent, currency=MintraCurrencyKnowledge(other))

    def test_hub_routes_currency_knowledge_and_decimal_conversion(self):
        knowledge = MintraCurrencyKnowledge(self.agent)
        hub = MintraCircuitHub(self.agent, currency=knowledge)
        report = hub.inspect()
        self.assertIn("CURRENCY", report.connected_circuits)
        self.assertTrue(report.currency_knowledge_connected)
        self.assertEqual(len(hub.currency_topics()), 7)
        self.assertEqual(hub.get_currency("thb")["numeric_code"], "764")
        converted = hub.convert_currency_amount("100", rate="35.5", source_code="USD", target_code="THB")
        self.assertEqual(converted["target_amount"], "3550.0")
        self.assertFalse(converted["live_rate_fetched"])
        self.assertTrue(hub.search_currency("exchange rate quote"))

    def test_currency_methods_require_configuration(self):
        hub = MintraCircuitHub(self.agent)
        with self.assertRaises(RuntimeError):
            hub.currency_topics()


    def test_programming_language_knowledge_must_share_same_agent(self):
        other = MINTRAAgent(FakeProvider())
        knowledge = MintraProgrammingLanguageKnowledge(other)
        with self.assertRaises(ValueError):
            MintraCircuitHub(self.agent, programming_languages=knowledge)

    def test_hub_routes_programming_language_knowledge(self):
        knowledge = MintraProgrammingLanguageKnowledge(self.agent)
        hub = MintraCircuitHub(self.agent, programming_languages=knowledge)
        report = hub.inspect()
        self.assertIn("PROGRAMMING_LANGUAGES", report.connected_circuits)
        self.assertTrue(report.programming_language_knowledge_connected)
        self.assertEqual(len(hub.programming_languages()), 7)
        self.assertEqual(len(hub.programming_language_topics()), 12)
        self.assertEqual(hub.programming_language("python")["name"], "Python")
        self.assertTrue(hub.search_programming_language("memory ownership borrowing"))
        request = hub.prepare_programming_language_request(
            "Explain Rust ownership", topic_ids=["CODE_06"]
        )
        self.assertTrue(request.evidence)

    def test_programming_language_methods_require_configuration(self):
        hub = MintraCircuitHub(self.agent)
        with self.assertRaises(RuntimeError):
            hub.programming_language_topics()


    def test_lsrw_knowledge_must_share_same_agent(self):
        other = MINTRAAgent(FakeProvider())
        with self.assertRaises(ValueError):
            MintraCircuitHub(self.agent, lsrw=MintraLSRWKnowledge(other))

    def test_hub_routes_listening_speaking_reading_writing_knowledge(self):
        knowledge = MintraLSRWKnowledge(self.agent)
        hub = MintraCircuitHub(self.agent, lsrw=knowledge)
        report = hub.inspect()
        self.assertIn("LSRW", report.connected_circuits)
        self.assertTrue(report.lsrw_knowledge_connected)
        self.assertEqual(len(hub.lsrw_skills()), 4)
        self.assertEqual(len(hub.lsrw_topics()), 9)
        self.assertEqual(hub.lsrw_skill("speaking")["name"], "Speaking")
        self.assertTrue(hub.search_lsrw("reading inference"))
        request = hub.prepare_lsrw_request(
            "Explain reading inference", skill_ids=["READING"], topic_ids=["LSRW_04"]
        )
        self.assertTrue(request.evidence)

    def test_lsrw_methods_require_configuration(self):
        hub = MintraCircuitHub(self.agent)
        with self.assertRaises(RuntimeError):
            hub.lsrw_skills()


    def test_hub_routes_image_editing_without_overwriting_source(self):
        circuit = MintraImageEditingCircuit(FakeImageEditor())
        hub = MintraCircuitHub(self.agent, image_editing=circuit)
        report = hub.inspect()
        self.assertIn("IMAGE_EDITING", report.connected_circuits)
        self.assertTrue(report.image_editing_circuit_connected)
        result = hub.edit_image(
            b"\xff\xd8\xff" + b"source",
            content_type="image/jpeg",
            instruction="Remove background",
            consent_to_edit=True,
            physical_user_gesture=True,
            image_editing_enabled=True,
            adapter_authorized=True,
        )
        self.assertEqual(result.status, "EDITED_IMAGE_READY")
        self.assertFalse(result.source_overwritten)
        self.assertEqual(hub.inspect_image_editing()["schema"],
                         "nebula.mintra_image_editing/1")

    def test_hub_image_editing_requires_configuration(self):
        hub = MintraCircuitHub(self.agent)
        with self.assertRaises(RuntimeError):
            hub.inspect_image_editing()
        with self.assertRaises(RuntimeError):
            hub.edit_image(b"image")



    def test_hub_routes_file_data_management_through_shared_device_access(self):
        class Files:
            def is_scope_granted(self, *, scope_id):
                return True
            def list_files(self, *, scope_id):
                return [{"file_id": "file-1", "name": "notes.txt",
                         "size": 4, "mime_type": "text/plain"}]
            def read_file(self, *, file_id):
                return b"data"

        access = MintraDeviceFileAccessCircuit([("test-provider", Files())])
        manager = MintraFileDataManagementCircuit(access)
        hub = MintraCircuitHub(
            self.agent, device_files=access, file_data_management=manager
        )
        report = hub.inspect()
        self.assertIn("FILE_DATA_MANAGEMENT", report.connected_circuits)
        self.assertTrue(report.file_data_management_circuit_connected)
        listing = hub.list_managed_files(
            provider_id="test-provider", scope_id="picked",
            user_authorized=True,
        )
        row = listing["files"][0]
        indexed = hub.index_managed_file(
            file_metadata=row, access_token=row["access_token"],
            user_authorized=True,
        )
        self.assertEqual(indexed["status"], "INDEXED")
        self.assertEqual(hub.search_managed_files("notes")["match_count"], 1)
        self.assertFalse(hub.inspect_file_data_management()["content_retained_by_circuit"])

    def test_file_data_management_requires_exact_shared_device_file_circuit(self):
        class Files:
            def is_scope_granted(self, *, scope_id):
                return True
            def list_files(self, *, scope_id):
                return []
            def read_file(self, *, file_id):
                return b""

        first = MintraDeviceFileAccessCircuit([("one", Files())])
        second = MintraDeviceFileAccessCircuit([("two", Files())])
        manager = MintraFileDataManagementCircuit(first)
        with self.assertRaises(ValueError):
            MintraCircuitHub(self.agent, device_files=second, file_data_management=manager)

    def test_file_data_management_methods_require_configuration(self):
        hub = MintraCircuitHub(self.agent)
        with self.assertRaises(RuntimeError):
            hub.inspect_file_data_management()
        with self.assertRaises(RuntimeError):
            hub.search_managed_files("anything")


if __name__ == "__main__":
    unittest.main()


class MintraBoredomCircuitTests(unittest.TestCase):
    def setUp(self):
        self.agent = MINTRAAgent(FakeProvider())

    def test_possible_boredom_is_deterministic_and_read_only(self):
        result = assess_boredom(
            repetition=1.0, novelty=0.0, progress=0.0, engagement=0.0
        )
        self.assertEqual(result["state"], "POSSIBLE_BOREDOM")
        self.assertEqual(result["boredom_index"], 1.0)
        self.assertFalse(result["persistent_memory_written"])
        self.assertFalse(result["learning_applied"])
        self.assertFalse(result["external_actions_executed"])
        self.assertFalse(result["activity_changed"])
        self.assertTrue(result["owner_or_user_choice_required"])

    def test_engaged_state_has_low_index(self):
        result = assess_boredom(
            repetition=0.0, novelty=1.0, progress=1.0, engagement=1.0
        )
        self.assertEqual(result["state"], "ACTIVE_ENGAGEMENT")
        self.assertEqual(result["boredom_index"], 0.0)

    def test_invalid_and_non_finite_metrics_are_rejected(self):
        for value in (-0.1, 1.1, float("nan"), float("inf"), True, "0.5"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    assess_boredom(
                        repetition=value, novelty=0.5, progress=0.5, engagement=0.5
                    )

    def test_assessment_is_deterministic(self):
        args = dict(repetition=0.8, novelty=0.2, progress=0.4, engagement=0.3)
        self.assertEqual(
            assess_boredom(**args)["assessment_id"],
            assess_boredom(**args)["assessment_id"],
        )

    def test_hub_requires_explicit_boredom_circuit_configuration(self):
        hub = MintraCircuitHub(self.agent)
        with self.assertRaises(RuntimeError):
            hub.assess_boredom(
                repetition=0.8, novelty=0.2, progress=0.4, engagement=0.3
            )

    def test_hub_connects_boredom_circuit_to_same_agent(self):
        circuit = MintraBoredomCircuit(self.agent)
        hub = MintraCircuitHub(self.agent, boredom=circuit)
        report = hub.inspect()
        self.assertIn("BOREDOM", report.connected_circuits)
        self.assertTrue(report.boredom_circuit_connected)
        result = hub.assess_boredom(
            repetition=1.0, novelty=0.0, progress=0.0, engagement=0.0
        )
        self.assertEqual(result["state"], "POSSIBLE_BOREDOM")

    def test_boredom_circuit_rejects_a_different_agent_instance(self):
        other = MINTRAAgent(FakeProvider())
        with self.assertRaises(ValueError):
            MintraCircuitHub(
                self.agent, boredom=MintraBoredomCircuit(other)
            )

    def test_boredom_circuit_rejects_wrong_agent_type(self):
        with self.assertRaises(TypeError):
            MintraBoredomCircuit(object())


