"""Shared routing hub for MINTRA's existing perception and search circuits.

The hub does not replace MINTRAAgent or any circuit. It verifies that supplied
circuits share the exact same agent instance and exposes explicit pass-through
entry points. Each underlying circuit retains its own consent and authorization
checks. No adapter is created, no media is captured, and no action is executed.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from src.mintra_agent import MINTRAAgent
from src.mintra_camera_circuit import MintraCameraCircuit
from src.mintra_external_first_search import MintraExternalFirstSearchCircuit
from src.mintra_perception_circuit import MintraPerceptionCircuit
from src.mintra_voice_circuit import MintraVoiceCircuit
from src.mintra_time_circuit import MintraTimeCircuit
from src.mintra_cellular_respiration import MintraCellularRespirationKnowledge
from src.mintra_currency_knowledge import MintraCurrencyKnowledge
from src.mintra_programming_language_knowledge import MintraProgrammingLanguageKnowledge
from src.mintra_lsrw_knowledge import MintraLSRWKnowledge
from src.mintra_boredom_circuit import MintraBoredomCircuit
from src.mintra_background_work import MintraBackgroundWorkCircuit
from src.mintra_call_recording import MintraCallRecordingCircuit
from src.mintra_device_file_access import MintraDeviceFileAccessCircuit
from src.mintra_migration_circuit import MintraMigrationCircuit
from src.mintra_microphone_circuit import MintraMicrophoneCircuit
from src.mintra_image_editing_circuit import MintraImageEditingCircuit
from src.mintra_file_data_management import MintraFileDataManagementCircuit
from src.mintra_video_editing_circuit import MintraVideoEditingCircuit
from src.mintra_bluetooth_auto_connect import MintraBluetoothAutoConnectCircuit


@dataclass(frozen=True)
class MintraCircuitHubResult:
    schema: str
    agent_identity: str
    connected_circuits: tuple[str, ...]
    unavailable_circuits: tuple[str, ...]
    shared_agent_instance_verified: bool
    external_actions_executed: bool
    media_captured: bool
    persisted_by_hub: bool
    time_source_connected: bool
    cellular_respiration_knowledge_connected: bool
    currency_knowledge_connected: bool
    programming_language_knowledge_connected: bool
    lsrw_knowledge_connected: bool
    boredom_circuit_connected: bool
    background_work_circuit_connected: bool
    call_recording_circuit_connected: bool
    device_file_access_circuit_connected: bool
    microphone_circuit_connected: bool
    image_editing_circuit_connected: bool
    file_data_management_circuit_connected: bool
    video_editing_circuit_connected: bool
    bluetooth_auto_connect_circuit_connected: bool

    def to_dict(self) -> dict:
        return asdict(self)


class MintraCircuitHub:
    """Coordinate already-configured circuits around one existing MINTRAAgent.

    Optional circuits remain unavailable until explicitly injected by the host.
    The hub never constructs providers/adapters or relaxes per-call permissions.
    """

    def __init__(
        self,
        agent: MINTRAAgent,
        *,
        search: MintraExternalFirstSearchCircuit | None = None,
        voice: MintraVoiceCircuit | None = None,
        camera: MintraCameraCircuit | None = None,
        perception: MintraPerceptionCircuit | None = None,
        time: MintraTimeCircuit | None = None,
        cellular_respiration: MintraCellularRespirationKnowledge | None = None,
        currency: MintraCurrencyKnowledge | None = None,
        programming_languages: MintraProgrammingLanguageKnowledge | None = None,
        lsrw: MintraLSRWKnowledge | None = None,
        boredom: MintraBoredomCircuit | None = None,
        background_work: MintraBackgroundWorkCircuit | None = None,
        call_recording: MintraCallRecordingCircuit | None = None,
        device_files: MintraDeviceFileAccessCircuit | None = None,
        migration: MintraMigrationCircuit | None = None,
        microphone: MintraMicrophoneCircuit | None = None,
        image_editing: MintraImageEditingCircuit | None = None,
        file_data_management: MintraFileDataManagementCircuit | None = None,
        video_editing: MintraVideoEditingCircuit | None = None,
        bluetooth_auto_connect: MintraBluetoothAutoConnectCircuit | None = None,
    ) -> None:
        if not isinstance(agent, MINTRAAgent):
            raise TypeError("agent must be an existing MINTRAAgent instance")

        supplied = {
            "SEARCH": (search, MintraExternalFirstSearchCircuit),
            "VOICE": (voice, MintraVoiceCircuit),
            "CAMERA": (camera, MintraCameraCircuit),
            "CROSS_MODAL": (perception, MintraPerceptionCircuit),
            "TIME": (time, MintraTimeCircuit),
            "CELLULAR_RESPIRATION": (cellular_respiration, MintraCellularRespirationKnowledge),
            "CURRENCY": (currency, MintraCurrencyKnowledge),
            "PROGRAMMING_LANGUAGES": (programming_languages, MintraProgrammingLanguageKnowledge),
            "LSRW": (lsrw, MintraLSRWKnowledge),
            "BOREDOM": (boredom, MintraBoredomCircuit),
            "BACKGROUND_WORK": (background_work, MintraBackgroundWorkCircuit),
            "CALL_RECORDING": (call_recording, MintraCallRecordingCircuit),
            "DEVICE_FILE_ACCESS": (device_files, MintraDeviceFileAccessCircuit),
            "MIGRATION": (migration, MintraMigrationCircuit),
            "MICROPHONE": (microphone, MintraMicrophoneCircuit),
            "IMAGE_EDITING": (image_editing, MintraImageEditingCircuit),
            "FILE_DATA_MANAGEMENT": (file_data_management, MintraFileDataManagementCircuit),
            "VIDEO_EDITING": (video_editing, MintraVideoEditingCircuit),
            "BLUETOOTH_AUTO_CONNECT": (bluetooth_auto_connect, MintraBluetoothAutoConnectCircuit),
        }
        for name, (circuit, expected_type) in supplied.items():
            if circuit is not None:
                if not isinstance(circuit, expected_type):
                    raise TypeError(f"{name.lower()} circuit has an unsupported type")
                circuit_agent = getattr(circuit, "agent", agent)
                if circuit_agent is not agent:
                    raise ValueError(
                        f"{name.lower()} circuit must use the exact shared MINTRAAgent instance"
                    )

        self.agent = agent
        self.search_circuit = search
        self.voice_circuit = voice
        self.camera_circuit = camera
        self.perception_circuit = perception
        self.time_circuit = time
        self.cellular_respiration_knowledge = cellular_respiration
        self.currency_knowledge = currency
        self.programming_language_knowledge = programming_languages
        self.lsrw_knowledge = lsrw
        self.boredom_circuit = boredom
        self.background_work_circuit = background_work
        self.call_recording_circuit = call_recording
        self.device_file_access_circuit = device_files
        self.migration_circuit = migration
        self.microphone_circuit = microphone
        self.image_editing_circuit = image_editing
        if file_data_management is not None:
            if device_files is None or file_data_management.device_file_access is not device_files:
                raise ValueError("file data management must wrap the exact shared device-file access circuit")
        self.file_data_management_circuit = file_data_management
        self.video_editing_circuit = video_editing
        self.bluetooth_auto_connect_circuit = bluetooth_auto_connect

    def inspect(self) -> MintraCircuitHubResult:
        """Return an in-memory wiring report; does not probe providers or hardware."""
        connected = []
        unavailable = []
        for name, circuit in (
            ("SEARCH", self.search_circuit),
            ("VOICE", self.voice_circuit),
            ("CAMERA", self.camera_circuit),
            ("CROSS_MODAL", self.perception_circuit),
            ("TIME", self.time_circuit),
            ("CELLULAR_RESPIRATION", self.cellular_respiration_knowledge),
            ("CURRENCY", self.currency_knowledge),
            ("PROGRAMMING_LANGUAGES", self.programming_language_knowledge),
            ("LSRW", self.lsrw_knowledge),
            ("BOREDOM", self.boredom_circuit),
            ("BACKGROUND_WORK", self.background_work_circuit),
            ("CALL_RECORDING", self.call_recording_circuit),
            ("DEVICE_FILE_ACCESS", self.device_file_access_circuit),
            ("MIGRATION", self.migration_circuit),
            ("MICROPHONE", self.microphone_circuit),
            ("IMAGE_EDITING", self.image_editing_circuit),
            ("FILE_DATA_MANAGEMENT", self.file_data_management_circuit),
            ("VIDEO_EDITING", self.video_editing_circuit),
            ("BLUETOOTH_AUTO_CONNECT", self.bluetooth_auto_connect_circuit),
        ):
            (connected if circuit is not None else unavailable).append(name)
        return MintraCircuitHubResult(
            schema="nebula.mintra_circuit_hub/1",
            agent_identity="MINTRA",
            connected_circuits=tuple(connected),
            unavailable_circuits=tuple(unavailable),
            shared_agent_instance_verified=True,
            external_actions_executed=False,
            media_captured=False,
            persisted_by_hub=False,
            time_source_connected=self.time_circuit is not None,
            cellular_respiration_knowledge_connected=self.cellular_respiration_knowledge is not None,
            currency_knowledge_connected=self.currency_knowledge is not None,
            programming_language_knowledge_connected=self.programming_language_knowledge is not None,
            lsrw_knowledge_connected=self.lsrw_knowledge is not None,
            boredom_circuit_connected=self.boredom_circuit is not None,
            background_work_circuit_connected=self.background_work_circuit is not None,
            call_recording_circuit_connected=self.call_recording_circuit is not None,
            device_file_access_circuit_connected=self.device_file_access_circuit is not None,
            microphone_circuit_connected=self.microphone_circuit is not None,
            image_editing_circuit_connected=self.image_editing_circuit is not None,
            file_data_management_circuit_connected=self.file_data_management_circuit is not None,
            video_editing_circuit_connected=self.video_editing_circuit is not None,
            bluetooth_auto_connect_circuit_connected=self.bluetooth_auto_connect_circuit is not None,
        )

    def start_call(self, **authorization_and_call_options: Any):
        """Place a call through the injected telephony adapter with explicit authorization."""
        if self.call_recording_circuit is None:
            raise RuntimeError("MINTRA call-recording circuit is not configured")
        return self.call_recording_circuit.start_call(**authorization_and_call_options)

    def end_call(self, **authorization_and_call_options: Any):
        """End a call through the injected telephony adapter with explicit authorization."""
        if self.call_recording_circuit is None:
            raise RuntimeError("MINTRA call-recording circuit is not configured")
        return self.call_recording_circuit.end_call(**authorization_and_call_options)

    def save_call_recording(self, **consent_and_storage_options: Any):
        """Save supplied call audio only after all-participant recording consent."""
        if self.call_recording_circuit is None:
            raise RuntimeError("MINTRA call-recording circuit is not configured")
        return self.call_recording_circuit.save_recording(**consent_and_storage_options)

    def inspect_call(self, **options: Any):
        """Inspect call metadata without accessing audio."""
        if self.call_recording_circuit is None:
            raise RuntimeError("MINTRA call-recording circuit is not configured")
        return self.call_recording_circuit.inspect_call(**options)

    def search(self, query: str, **authorization_and_query_options: Any):
        """Pass a search request to the external-first circuit without weakening its gates."""
        if self.search_circuit is None:
            raise RuntimeError("MINTRA external-first search circuit is not configured")
        return self.search_circuit.search(query, **authorization_and_query_options)

    def process_audio(self, audio_bytes: bytes, **consent_and_voice_options: Any):
        """Pass supplied audio to the existing consent-gated voice circuit."""
        if self.voice_circuit is None:
            raise RuntimeError("MINTRA voice circuit is not configured")
        return self.voice_circuit.process_audio(audio_bytes, **consent_and_voice_options)

    def capture_microphone_and_process(self, **consent_and_capture_options: Any):
        """Capture one user-started microphone clip and route it through MINTRA voice."""
        if self.microphone_circuit is None:
            raise RuntimeError("MINTRA microphone circuit is not configured")
        return self.microphone_circuit.capture_and_process(**consent_and_capture_options)

    def inspect_microphone(self):
        """Inspect microphone wiring without probing hardware or requesting permission."""
        if self.microphone_circuit is None:
            raise RuntimeError("MINTRA microphone circuit is not configured")
        return self.microphone_circuit.inspect()

    def edit_image(self, image_bytes: bytes, **consent_and_edit_options: Any):
        """Create a separate edited image through the injected editor; preserve source."""
        if self.image_editing_circuit is None:
            raise RuntimeError("MINTRA image-editing circuit is not configured")
        return self.image_editing_circuit.edit(image_bytes, **consent_and_edit_options)

    def inspect_image_editing(self):
        """Inspect image-editing policy without reading or modifying any image."""
        if self.image_editing_circuit is None:
            raise RuntimeError("MINTRA image-editing circuit is not configured")
        return self.image_editing_circuit.inspect()

    def list_managed_files(self, **authorization_and_scope_options: Any):
        """List files through the existing OS-permission-checked provider circuit."""
        if self.file_data_management_circuit is None:
            raise RuntimeError("MINTRA file data management circuit is not configured")
        return self.file_data_management_circuit.list_files(**authorization_and_scope_options)

    def index_managed_file(self, **authorization_and_file_options: Any):
        """Append metadata and SHA-256 to the in-memory catalog; never retain content."""
        if self.file_data_management_circuit is None:
            raise RuntimeError("MINTRA file data management circuit is not configured")
        return self.file_data_management_circuit.index_file(**authorization_and_file_options)

    def search_managed_files(self, query: str):
        if self.file_data_management_circuit is None:
            raise RuntimeError("MINTRA file data management circuit is not configured")
        return self.file_data_management_circuit.search(query)

    def find_duplicate_managed_files(self):
        if self.file_data_management_circuit is None:
            raise RuntimeError("MINTRA file data management circuit is not configured")
        return self.file_data_management_circuit.find_duplicates()

    def verify_managed_file(self, **authorization_and_integrity_options: Any):
        if self.file_data_management_circuit is None:
            raise RuntimeError("MINTRA file data management circuit is not configured")
        return self.file_data_management_circuit.verify_file(**authorization_and_integrity_options)

    def inspect_file_data_management(self):
        if self.file_data_management_circuit is None:
            raise RuntimeError("MINTRA file data management circuit is not configured")
        return self.file_data_management_circuit.inspect()

    def edit_video(self, clips: list[dict], timeline: list[dict], **consent_and_edit_options: Any):
        """Render a new video through the injected adapter; preserve all source clips."""
        if self.video_editing_circuit is None:
            raise RuntimeError("MINTRA video-editing circuit is not configured")
        return self.video_editing_circuit.edit(clips, timeline, **consent_and_edit_options)

    def inspect_video_editing(self):
        """Inspect video-editing policy without reading clips or calling the adapter."""
        if self.video_editing_circuit is None:
            raise RuntimeError("MINTRA video-editing circuit is not configured")
        return self.video_editing_circuit.inspect()

    def discover_and_connect_bluetooth(self, **authorization_and_scan_options: Any):
        """Discover devices and auto-connect only owner-approved OS-bonded devices."""
        if self.bluetooth_auto_connect_circuit is None:
            raise RuntimeError("MINTRA Bluetooth auto-connect circuit is not configured")
        return self.bluetooth_auto_connect_circuit.discover_and_connect(**authorization_and_scan_options)

    def approve_bluetooth_device(self, device_id: str, **authorization_options: Any):
        """Approve one already bonded Bluetooth device after explicit owner action."""
        if self.bluetooth_auto_connect_circuit is None:
            raise RuntimeError("MINTRA Bluetooth auto-connect circuit is not configured")
        return self.bluetooth_auto_connect_circuit.approve_device(device_id, **authorization_options)

    def disconnect_bluetooth_device(self, device_id: str, **authorization_options: Any):
        if self.bluetooth_auto_connect_circuit is None:
            raise RuntimeError("MINTRA Bluetooth auto-connect circuit is not configured")
        return self.bluetooth_auto_connect_circuit.disconnect(device_id, **authorization_options)

    def inspect_bluetooth_auto_connect(self):
        if self.bluetooth_auto_connect_circuit is None:
            raise RuntimeError("MINTRA Bluetooth auto-connect circuit is not configured")
        return self.bluetooth_auto_connect_circuit.inspect()

    def analyze_frame(self, image_bytes: bytes, **consent_and_camera_options: Any):
        """Pass one supplied still image to the existing consent-gated camera circuit."""
        if self.camera_circuit is None:
            raise RuntimeError("MINTRA camera circuit is not configured")
        return self.camera_circuit.analyze_frame(
            image_bytes, **consent_and_camera_options
        )

    def review_session(self, **consent_and_review_options: Any):
        """Pass modality results to the existing explicitly authorized fusion circuit."""
        if self.perception_circuit is None:
            raise RuntimeError("MINTRA cross-modal perception circuit is not configured")
        return self.perception_circuit.review_session(**consent_and_review_options)

    def read_time(self, timezone_name: str = "UTC"):
        """Read time through the explicitly injected host clock adapter."""
        if self.time_circuit is None:
            raise RuntimeError("MINTRA time circuit is not configured")
        return self.time_circuit.read_time(timezone_name)

    def measure_elapsed(self, start, end):
        """Measure elapsed time using same-domain monotonic snapshots."""
        if self.time_circuit is None:
            raise RuntimeError("MINTRA time circuit is not configured")
        return self.time_circuit.measure_elapsed(start, end)

    def assess_deadline(self, deadline: str, **options: Any):
        """Assess a deadline without scheduling or dispatching a notification."""
        if self.time_circuit is None:
            raise RuntimeError("MINTRA time circuit is not configured")
        return self.time_circuit.assess_deadline(deadline, **options)

    def cellular_respiration_topics(self):
        """List the source-linked cellular respiration knowledge topics."""
        if self.cellular_respiration_knowledge is None:
            raise RuntimeError("MINTRA cellular respiration knowledge is not configured")
        return self.cellular_respiration_knowledge.list_topics()

    def search_cellular_respiration(self, query: str):
        """Search the local cellular respiration knowledge catalog."""
        if self.cellular_respiration_knowledge is None:
            raise RuntimeError("MINTRA cellular respiration knowledge is not configured")
        return self.cellular_respiration_knowledge.search_topics(query)

    def prepare_cellular_respiration_request(self, question: str, *, topic_ids=None):
        """Prepare an evidence-linked question for the shared MINTRAAgent."""
        if self.cellular_respiration_knowledge is None:
            raise RuntimeError("MINTRA cellular respiration knowledge is not configured")
        return self.cellular_respiration_knowledge.prepare_agent_request(
            question, topic_ids=topic_ids
        )

    def ask_cellular_respiration(self, question: str, *, topic_ids=None):
        """Route a biochemistry question to the same injected MINTRAAgent."""
        if self.cellular_respiration_knowledge is None:
            raise RuntimeError("MINTRA cellular respiration knowledge is not configured")
        return self.cellular_respiration_knowledge.ask(question, topic_ids=topic_ids)


    def cellular_respiration_biophysics_topics(self):
        """List biophysical extensions of the existing respiration knowledge."""
        if self.cellular_respiration_knowledge is None:
            raise RuntimeError("MINTRA cellular respiration knowledge is not configured")
        return self.cellular_respiration_knowledge.list_biophysics_topics()

    def search_cellular_respiration_biophysics(self, query: str):
        """Search local biophysical respiration knowledge."""
        if self.cellular_respiration_knowledge is None:
            raise RuntimeError("MINTRA cellular respiration knowledge is not configured")
        return self.cellular_respiration_knowledge.search_biophysics(query)

    def prepare_cellular_respiration_biophysics_request(self, question: str, *, topic_ids=None):
        """Prepare a provenance-labelled biophysics request for the shared MINTRAAgent."""
        if self.cellular_respiration_knowledge is None:
            raise RuntimeError("MINTRA cellular respiration knowledge is not configured")
        return self.cellular_respiration_knowledge.prepare_biophysics_request(
            question, topic_ids=topic_ids
        )

    def ask_cellular_respiration_biophysics(self, question: str, *, topic_ids=None):
        """Route a biophysics question to the existing shared MINTRAAgent."""
        if self.cellular_respiration_knowledge is None:
            raise RuntimeError("MINTRA cellular respiration knowledge is not configured")
        return self.cellular_respiration_knowledge.ask_biophysics(question, topic_ids=topic_ids)

    def cellular_respiration_biophysical_relations(self):
        """Return qualified equations and reference coupling stoichiometry."""
        if self.cellular_respiration_knowledge is None:
            raise RuntimeError("MINTRA cellular respiration knowledge is not configured")
        return self.cellular_respiration_knowledge.biophysical_relations()

    def cellular_respiration_energy_balance(self):
        """Return qualified ATP bookkeeping for complete aerobic glucose oxidation."""
        if self.cellular_respiration_knowledge is None:
            raise RuntimeError("MINTRA cellular respiration knowledge is not configured")
        return self.cellular_respiration_knowledge.energy_balance_per_glucose()

    def currency_topics(self):
        """List the local currency knowledge topics."""
        if self.currency_knowledge is None:
            raise RuntimeError("MINTRA currency knowledge is not configured")
        return self.currency_knowledge.list_topics()

    def search_currency(self, query: str):
        """Search local currency knowledge without requesting live rates."""
        if self.currency_knowledge is None:
            raise RuntimeError("MINTRA currency knowledge is not configured")
        return self.currency_knowledge.search_topics(query)

    def list_currencies(self):
        """Return the explicitly partial illustrative currency-code subset."""
        if self.currency_knowledge is None:
            raise RuntimeError("MINTRA currency knowledge is not configured")
        return self.currency_knowledge.list_currencies()

    def get_currency(self, code: str):
        """Look up one code in the partial local currency subset."""
        if self.currency_knowledge is None:
            raise RuntimeError("MINTRA currency knowledge is not configured")
        return self.currency_knowledge.get_currency(code)

    def convert_currency_amount(self, amount, *, rate, source_code: str, target_code: str):
        """Perform exact decimal arithmetic with a caller-supplied, unverified rate."""
        if self.currency_knowledge is None:
            raise RuntimeError("MINTRA currency knowledge is not configured")
        return self.currency_knowledge.convert_amount(
            amount, rate=rate, source_code=source_code, target_code=target_code
        )

    def prepare_currency_request(self, question: str, *, topic_ids=None):
        """Prepare a source-linked question for the existing MINTRAAgent."""
        if self.currency_knowledge is None:
            raise RuntimeError("MINTRA currency knowledge is not configured")
        return self.currency_knowledge.prepare_agent_request(question, topic_ids=topic_ids)

    def ask_currency(self, question: str, *, topic_ids=None):
        """Route a currency question through the shared MINTRAAgent."""
        if self.currency_knowledge is None:
            raise RuntimeError("MINTRA currency knowledge is not configured")
        return self.currency_knowledge.ask(question, topic_ids=topic_ids)


    def programming_languages(self):
        """List language profiles with source references and explicit caveats."""
        if self.programming_language_knowledge is None:
            raise RuntimeError("MINTRA programming-language knowledge is not configured")
        return self.programming_language_knowledge.list_languages()

    def programming_language(self, language_id: str):
        """Retrieve one programming-language profile."""
        if self.programming_language_knowledge is None:
            raise RuntimeError("MINTRA programming-language knowledge is not configured")
        return self.programming_language_knowledge.get_language(language_id)

    def programming_language_topics(self):
        """List language-neutral programming concepts."""
        if self.programming_language_knowledge is None:
            raise RuntimeError("MINTRA programming-language knowledge is not configured")
        return self.programming_language_knowledge.list_topics()

    def search_programming_language(self, query: str):
        """Search the local programming-language knowledge catalog."""
        if self.programming_language_knowledge is None:
            raise RuntimeError("MINTRA programming-language knowledge is not configured")
        return self.programming_language_knowledge.search_topics(query)

    def prepare_programming_language_request(self, question: str, *, topic_ids=None):
        """Prepare provenance-labelled programming knowledge for the shared agent."""
        if self.programming_language_knowledge is None:
            raise RuntimeError("MINTRA programming-language knowledge is not configured")
        return self.programming_language_knowledge.prepare_agent_request(
            question, topic_ids=topic_ids
        )

    def ask_programming_language(self, question: str, *, topic_ids=None):
        """Route a programming-language question to the existing shared agent."""
        if self.programming_language_knowledge is None:
            raise RuntimeError("MINTRA programming-language knowledge is not configured")
        return self.programming_language_knowledge.ask(question, topic_ids=topic_ids)


    def lsrw_skills(self):
        """List listening, speaking, reading and writing skill profiles."""
        if self.lsrw_knowledge is None:
            raise RuntimeError("MINTRA LSRW knowledge is not configured")
        return self.lsrw_knowledge.list_skills()

    def lsrw_skill(self, skill_id: str):
        """Retrieve one receptive or productive language-skill profile."""
        if self.lsrw_knowledge is None:
            raise RuntimeError("MINTRA LSRW knowledge is not configured")
        return self.lsrw_knowledge.get_skill(skill_id)

    def lsrw_topics(self):
        """List cross-skill literacy and communication topics."""
        if self.lsrw_knowledge is None:
            raise RuntimeError("MINTRA LSRW knowledge is not configured")
        return self.lsrw_knowledge.list_topics()

    def search_lsrw(self, query: str):
        """Search the local LSRW knowledge catalog."""
        if self.lsrw_knowledge is None:
            raise RuntimeError("MINTRA LSRW knowledge is not configured")
        return self.lsrw_knowledge.search(query)

    def prepare_lsrw_request(self, question: str, *, skill_ids=None, topic_ids=None):
        """Prepare source-labelled LSRW context for the existing MINTRAAgent."""
        if self.lsrw_knowledge is None:
            raise RuntimeError("MINTRA LSRW knowledge is not configured")
        return self.lsrw_knowledge.prepare_agent_request(
            question, skill_ids=skill_ids, topic_ids=topic_ids
        )

    def ask_lsrw(self, question: str, *, skill_ids=None, topic_ids=None):
        """Route an LSRW question through the existing shared MINTRAAgent."""
        if self.lsrw_knowledge is None:
            raise RuntimeError("MINTRA LSRW knowledge is not configured")
        return self.lsrw_knowledge.ask(
            question, skill_ids=skill_ids, topic_ids=topic_ids
        )

    def schedule_background_work(self, **task):
        """Queue bounded work for an explicitly invoked host scheduler."""
        if self.background_work_circuit is None:
            raise RuntimeError("MINTRA background-work circuit is not configured")
        return self.background_work_circuit.schedule(**task)

    def run_background_work_once(self, **options):
        """Run one bounded cooperative batch; no internal scheduler is created."""
        if self.background_work_circuit is None:
            raise RuntimeError("MINTRA background-work circuit is not configured")
        return self.background_work_circuit.run_once(**options)

    def inspect_background_work(self):
        """Inspect the configured background-work queue without running it."""
        if self.background_work_circuit is None:
            raise RuntimeError("MINTRA background-work circuit is not configured")
        return self.background_work_circuit.inspect()

    def list_device_files(self, **authorization_and_scope_options: Any):
        """List metadata in an OS-granted phone file scope after user authorization."""
        if self.device_file_access_circuit is None:
            raise RuntimeError("MINTRA device-file-access circuit is not configured")
        return self.device_file_access_circuit.list_files(**authorization_and_scope_options)

    def read_device_file(self, **authorization_and_file_options: Any):
        """Read one previously listed file handle after explicit user authorization."""
        if self.device_file_access_circuit is None:
            raise RuntimeError("MINTRA device-file-access circuit is not configured")
        return self.device_file_access_circuit.read_file(**authorization_and_file_options)

    def revoke_device_file_scope(self, **authorization_and_scope_options: Any):
        """Invalidate outstanding file handles after an authorized scope revocation."""
        if self.device_file_access_circuit is None:
            raise RuntimeError("MINTRA device-file-access circuit is not configured")
        return self.device_file_access_circuit.revoke_scope(**authorization_and_scope_options)

    def inspect_device_file_access(self):
        """Inspect configured mobile file adapters without probing the device."""
        if self.device_file_access_circuit is None:
            raise RuntimeError("MINTRA device-file-access circuit is not configured")
        return self.device_file_access_circuit.inspect()

    def inspect_migration(self):
        """Inspect migration policy and registered plans without executing them."""
        if self.migration_circuit is None:
            raise RuntimeError("MINTRA migration circuit is not configured")
        return self.migration_circuit.inspect()

    def register_migration(self, **definition):
        """Register a deterministic transformation in the existing migration circuit."""
        if self.migration_circuit is None:
            raise RuntimeError("MINTRA migration circuit is not configured")
        return self.migration_circuit.register(**definition)

    def plan_migration(self, **source_and_plan):
        """Create a non-writing dry-run plan from caller-supplied source records."""
        if self.migration_circuit is None:
            raise RuntimeError("MINTRA migration circuit is not configured")
        return self.migration_circuit.plan(**source_and_plan)

    def execute_migration(self, **approved_plan_and_sink):
        """Append migrated records only after explicit owner approval."""
        if self.migration_circuit is None:
            raise RuntimeError("MINTRA migration circuit is not configured")
        return self.migration_circuit.execute(**approved_plan_and_sink)

    def assess_boredom(self, *, repetition: float, novelty: float,
                       progress: float, engagement: float):
        """Assess a caller-supplied low-stimulation signal without switching tasks."""
        if self.boredom_circuit is None:
            raise RuntimeError("MINTRA boredom circuit is not configured")
        return self.boredom_circuit.assess(
            repetition=repetition, novelty=novelty,
            progress=progress, engagement=engagement,
        )

