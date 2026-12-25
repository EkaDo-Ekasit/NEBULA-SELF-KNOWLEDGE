"""Evidence-bounded listening, speaking, reading and writing knowledge for MINTRA.

This circuit provides a structured literacy and communication knowledge base.
It does not capture microphones, play audio, inspect cameras, grade a learner,
or claim a language proficiency level. Live media remains in the existing
consent-gated voice circuit and host application.
"""
from __future__ import annotations

import re
from typing import Iterable

from src.mintra_agent import EvidenceItem, MINTRAAgent, MintraRequest


LSRW_SCHEMA = "nebula.mintra_lsrw_knowledge/1"
LSRW_SOURCE_STATUS = "SOURCE_UNVERIFIED"

LSRW_SOURCES = (
    {
        "source_id": "COE_CEFR_COMPANION_VOLUME",
        "title": "Common European Framework of Reference for Languages: Learning, Teaching, Assessment — Companion Volume",
        "publisher": "Council of Europe",
        "url": "https://www.coe.int/en/web/common-european-framework-reference-languages",
        "scope": ["reception", "production", "interaction", "mediation", "multilingual_plurilingual_competence", "proficiency_descriptors"],
        "source_status": LSRW_SOURCE_STATUS,
    },
    {
        "source_id": "UNESCO_LITERACY",
        "title": "Literacy",
        "publisher": "UNESCO",
        "url": "https://www.unesco.org/en/literacy",
        "scope": ["literacy", "reading", "writing", "lifelong_learning", "literacy_development"],
        "source_status": LSRW_SOURCE_STATUS,
    },
    {
        "source_id": "BRITISH_COUNCIL_LISTENING",
        "title": "TeachingEnglish — Listening",
        "publisher": "British Council",
        "url": "https://www.teachingenglish.org.uk/professional-development/teachers/knowing-subject/articles/listening",
        "scope": ["listening_comprehension", "listening_instruction", "gist", "detail"],
        "source_status": LSRW_SOURCE_STATUS,
    },
    {
        "source_id": "BRITISH_COUNCIL_SPEAKING",
        "title": "TeachingEnglish — Speaking",
        "publisher": "British Council",
        "url": "https://www.teachingenglish.org.uk/professional-development/teachers/knowing-subject/articles/speaking",
        "scope": ["spoken_interaction", "spoken_production", "fluency", "pronunciation"],
        "source_status": LSRW_SOURCE_STATUS,
    },
    {
        "source_id": "BRITISH_COUNCIL_READING",
        "title": "TeachingEnglish — Reading",
        "publisher": "British Council",
        "url": "https://www.teachingenglish.org.uk/professional-development/teachers/knowing-subject/articles/reading",
        "scope": ["reading_comprehension", "skimming", "scanning", "reading_strategies"],
        "source_status": LSRW_SOURCE_STATUS,
    },
    {
        "source_id": "BRITISH_COUNCIL_WRITING",
        "title": "TeachingEnglish — Writing",
        "publisher": "British Council",
        "url": "https://www.teachingenglish.org.uk/professional-development/teachers/knowing-subject/articles/writing",
        "scope": ["written_production", "genre", "cohesion", "writing_process"],
        "source_status": LSRW_SOURCE_STATUS,
    },
)

LSRW_SKILLS = (
    {
        "skill_id": "LISTENING",
        "name": "Listening",
        "thai_name": "การฟัง",
        "mode": "RECEPTION",
        "description": "Construct meaning from spoken language using sound, vocabulary, grammar, discourse, context, speaker intent and interaction cues.",
        "subskills": ["recognize_speech_sounds", "identify_words_and_phrases", "listen_for_gist", "listen_for_specific_information", "follow_sequence_and_arguments", "infer_intent_and_attitude", "recognize_discourse_markers", "manage_repair_and_clarification"],
        "practice_methods": ["listen_once_for_main_idea", "listen_again_for_supporting_details", "predict_from_context", "take_keyword_notes", "compare transcript with audio when lawfully available", "request repetition_or_clarification"],
        "common_difficulties": ["connected_speech", "reduced_forms", "unknown_vocabulary", "different_accents", "speech_rate", "background_noise", "working_memory_load", "ambiguous_context"],
        "assessment_dimensions": ["gist_accuracy", "detail_accuracy", "inference_quality", "sequence_tracking", "speaker_intent_recognition"],
        "source_ids": ["COE_CEFR_COMPANION_VOLUME", "BRITISH_COUNCIL_LISTENING"],
    },
    {
        "skill_id": "SPEAKING",
        "name": "Speaking",
        "thai_name": "การพูด",
        "mode": "PRODUCTION_AND_INTERACTION",
        "description": "Produce intelligible spoken messages and interact with others to exchange information, explain, describe, narrate, negotiate meaning and repair misunderstandings.",
        "subskills": ["pronunciation_and_intelligibility", "stress_rhythm_and_intonation", "fluency_and_pausing", "lexical_range_and_control", "grammatical_control", "coherent_turns", "turn_taking", "clarification_and_repair", "audience_adaptation"],
        "practice_methods": ["shadow_short_audio", "retell_a_message", "describe_a_picture_or_process", "answer_open_questions", "role_play_everyday_interactions", "record_and_review_with_consent", "practice_clarification_phrases"],
        "common_difficulties": ["retrieval_pause", "pronunciation_transfer", "limited_vocabulary", "anxiety", "turn_timing", "self_correction_overload", "register_mismatch"],
        "assessment_dimensions": ["intelligibility", "fluency", "interaction", "coherence", "lexical_resource", "grammatical_control", "task_achievement"],
        "source_ids": ["COE_CEFR_COMPANION_VOLUME", "BRITISH_COUNCIL_SPEAKING"],
    },
    {
        "skill_id": "READING",
        "name": "Reading",
        "thai_name": "การอ่าน",
        "mode": "RECEPTION",
        "description": "Construct meaning from written, printed or digital texts, including explicit information, structure, implication, tone, purpose and source credibility.",
        "subskills": ["decode_orthography", "build_vocabulary_in_context", "skim_for_main_idea", "scan_for_specific_information", "identify_structure_and_argument", "infer_implicit_meaning", "interpret_tone_and_purpose", "evaluate_claims_and_sources", "integrate_multiple_texts"],
        "practice_methods": ["preview_title_and_structure", "skim_before_close_reading", "scan_for_names_dates_and_values", "annotate_claims_and_evidence", "summarize_in_own_words", "compare_author_purpose_and_source"],
        "common_difficulties": ["decoding_load", "unknown_vocabulary", "long_sentence_structure", "implicit_reference", "genre_unfamiliarity", "misinformation_and_source_quality"],
        "assessment_dimensions": ["main_idea", "detail_retrieval", "inference", "text_structure", "critical_evaluation", "cross_text_synthesis"],
        "source_ids": ["COE_CEFR_COMPANION_VOLUME", "UNESCO_LITERACY", "BRITISH_COUNCIL_READING"],
    },
    {
        "skill_id": "WRITING",
        "name": "Writing",
        "thai_name": "การเขียน",
        "mode": "PRODUCTION",
        "description": "Create written texts suited to purpose, audience, genre and context, using organized ideas, appropriate vocabulary, grammar, cohesion, mechanics and revision.",
        "subskills": ["define_purpose_and_audience", "plan_and_outline", "develop_paragraphs", "organize_argument_or_narrative", "use_grammar_and_vocabulary", "cohesion_and_coherence", "punctuation_and_spelling", "register_and_genre", "revise_and_edit", "cite_sources_and_avoid_plagiarism"],
        "practice_methods": ["write_short_daily_messages", "outline_before_drafting", "build_topic_sentence_and_support", "revise_for_clarity", "proofread_in_separate_pass", "adapt_one_message_for_different_audiences", "cite_sources_for_factual_claims"],
        "common_difficulties": ["idea_generation", "organization", "grammar_accuracy", "cohesion", "register", "spelling_and_punctuation", "revision_blind_spots"],
        "assessment_dimensions": ["task_achievement", "organization", "cohesion", "lexical_resource", "grammatical_control", "mechanics", "audience_and_register"],
        "source_ids": ["COE_CEFR_COMPANION_VOLUME", "UNESCO_LITERACY", "BRITISH_COUNCIL_WRITING"],
    },
)

LSRW_TOPICS = (
    {
        "topic_id": "LSRW_01",
        "title": "The four language skills and communicative competence",
        "summary": "Listening and reading are commonly described as receptive activities; speaking and writing as productive activities. Real communication also includes interaction and mediation, and the skills frequently operate together rather than in isolation.",
        "key_terms": ["receptive", "productive", "interaction", "mediation", "communicative competence", "ฟัง", "พูด", "อ่าน", "เขียน"],
        "skill_ids": ["LISTENING", "SPEAKING", "READING", "WRITING"],
        "source_ids": ["COE_CEFR_COMPANION_VOLUME", "UNESCO_LITERACY"],
        "caveats": ["The receptive/productive distinction is a useful teaching model, not a claim that real communication uses only one skill at a time.", "Skill performance depends on language, task, context, familiarity and accessibility."],
    },
    {
        "topic_id": "LSRW_02",
        "title": "Listening comprehension and active listening",
        "summary": "Listening comprehension combines bottom-up processing of sounds and words with top-down use of context and prior knowledge. Effective listening can target gist, details, sequence, inference, intent and clarification.",
        "key_terms": ["listening", "phoneme", "connected speech", "gist", "detail", "inference", "active listening", "การจับใจความ"],
        "skill_ids": ["LISTENING"],
        "source_ids": ["COE_CEFR_COMPANION_VOLUME", "BRITISH_COUNCIL_LISTENING"],
        "caveats": ["A transcript can support analysis but is not equivalent to hearing the original audio.", "Accent familiarity, audio quality and task conditions affect observed performance."],
    },
    {
        "topic_id": "LSRW_03",
        "title": "Speaking production, intelligibility and interaction",
        "summary": "Speaking includes planning and producing language as well as responding to interlocutors. Useful dimensions include intelligibility, fluency, coherence, vocabulary, grammar, turn-taking and repair strategies.",
        "key_terms": ["speaking", "pronunciation", "intelligibility", "fluency", "prosody", "turn taking", "repair", "การสนทนา"],
        "skill_ids": ["SPEAKING"],
        "source_ids": ["COE_CEFR_COMPANION_VOLUME", "BRITISH_COUNCIL_SPEAKING"],
        "caveats": ["Accent difference alone is not evidence of poor communication; intelligibility and task success matter.", "Text chat cannot directly establish pronunciation, prosody or spoken fluency."],
    },
    {
        "topic_id": "LSRW_04",
        "title": "Reading comprehension and critical literacy",
        "summary": "Reading ranges from decoding and locating explicit facts to interpreting structure, inference, tone, purpose, argument and credibility. Skimming and scanning serve different reading goals.",
        "key_terms": ["reading", "decoding", "skimming", "scanning", "inference", "critical literacy", "source evaluation", "อ่านจับใจความ"],
        "skill_ids": ["READING"],
        "source_ids": ["COE_CEFR_COMPANION_VOLUME", "UNESCO_LITERACY", "BRITISH_COUNCIL_READING"],
        "caveats": ["Reading speed alone is not a complete measure of comprehension.", "Source credibility requires contextual evaluation, not only surface features or domain names."],
    },
    {
        "topic_id": "LSRW_05",
        "title": "Writing process, genre and audience",
        "summary": "Writing is a purposeful process of planning, drafting, organizing, revising and editing. Effective writing adapts structure, register and evidence to audience, genre and communicative purpose.",
        "key_terms": ["writing", "draft", "revision", "editing", "genre", "audience", "cohesion", "coherence", "การเรียบเรียง"],
        "skill_ids": ["WRITING"],
        "source_ids": ["COE_CEFR_COMPANION_VOLUME", "UNESCO_LITERACY", "BRITISH_COUNCIL_WRITING"],
        "caveats": ["A single writing sample cannot establish general writing proficiency.", "Automated grammar feedback may miss meaning, context, dialect and rhetorical intent."],
    },
    {
        "topic_id": "LSRW_06",
        "title": "Vocabulary, grammar and discourse across all skills",
        "summary": "Vocabulary knowledge, grammatical patterns, pronunciation or orthographic conventions, discourse organization and pragmatic awareness support comprehension and production across all four skills.",
        "key_terms": ["vocabulary", "grammar", "morphology", "syntax", "discourse", "pragmatics", "register", "คำศัพท์", "ไวยากรณ์"],
        "skill_ids": ["LISTENING", "SPEAKING", "READING", "WRITING"],
        "source_ids": ["COE_CEFR_COMPANION_VOLUME"],
        "caveats": ["Knowing a word receptively does not guarantee fluent productive use.", "Language conventions vary across dialects, registers and communities."],
    },
    {
        "topic_id": "LSRW_07",
        "title": "Learning strategies, feedback and deliberate practice",
        "summary": "Skill development can use appropriately challenging tasks, repeated practice, explicit goals, feedback, reflection and spaced review. Practice should target a defined subskill and avoid treating exposure alone as proof of learning.",
        "key_terms": ["practice", "feedback", "reflection", "spaced review", "self assessment", "learning strategy", "ฝึกฝน", "ประเมินตนเอง"],
        "skill_ids": ["LISTENING", "SPEAKING", "READING", "WRITING"],
        "source_ids": ["COE_CEFR_COMPANION_VOLUME", "UNESCO_LITERACY"],
        "caveats": ["This knowledge circuit does not track learner progress or validate learning outcomes.", "No universal learning schedule or proficiency gain is guaranteed."],
    },
    {
        "topic_id": "LSRW_08",
        "title": "Proficiency descriptors and fair assessment",
        "summary": "Proficiency frameworks such as the CEFR describe communicative ability through contextualized descriptors. Assessment should identify the language, task, conditions, evidence, rubric and uncertainty rather than infer a level from one short sample.",
        "key_terms": ["CEFR", "proficiency", "descriptor", "rubric", "assessment", "validity", "reliability", "ระดับภาษา"],
        "skill_ids": ["LISTENING", "SPEAKING", "READING", "WRITING"],
        "source_ids": ["COE_CEFR_COMPANION_VOLUME"],
        "caveats": ["This circuit does not assign CEFR levels or generate validated scores.", "A CEFR descriptor is not a diagnostic test and must be applied to appropriate performance evidence."],
    },
    {
        "topic_id": "LSRW_09",
        "title": "Multilingual communication, context and accessibility",
        "summary": "Communication is shaped by language variety, culture, context, accessibility and modality. Effective support may include plain language, captions, transcripts, alternative formats, clarification and respectful handling of dialect differences.",
        "key_terms": ["multilingual", "plurilingual", "context", "accessibility", "caption", "transcript", "plain language", "ภาษาแม่", "ภาษาถิ่น"],
        "skill_ids": ["LISTENING", "SPEAKING", "READING", "WRITING"],
        "source_ids": ["COE_CEFR_COMPANION_VOLUME", "UNESCO_LITERACY"],
        "caveats": ["Do not equate a dialect or accent with lower intelligence or lower overall language ability.", "Translation, transcription and accessibility tools can introduce errors and require review."],
    },
)


class MintraLSRWKnowledge:
    """Local four-skill knowledge catalog routed through an existing MINTRAAgent."""

    def __init__(self, agent: MINTRAAgent):
        if not isinstance(agent, MINTRAAgent):
            raise TypeError("agent must be an existing MINTRAAgent instance")
        self.agent = agent
        self._skills = {item["skill_id"]: item for item in LSRW_SKILLS}
        self._topics = {item["topic_id"]: item for item in LSRW_TOPICS}
        self._sources = {item["source_id"]: item for item in LSRW_SOURCES}

    def inspect(self) -> dict:
        return {
            "schema": LSRW_SCHEMA,
            "agent_identity": "MINTRA",
            "skill_count": len(self._skills),
            "topic_count": len(self._topics),
            "source_count": len(self._sources),
            "skills": tuple(self._skills),
            "source_status": LSRW_SOURCE_STATUS,
            "audio_capture_enabled": False,
            "speech_output_enabled": False,
            "automated_proficiency_scoring_enabled": False,
            "learner_progress_persisted": False,
        }

    def list_skills(self) -> tuple[dict, ...]:
        return tuple(self.get_skill(item["skill_id"]) for item in LSRW_SKILLS)

    def get_skill(self, skill_id: str) -> dict:
        if not isinstance(skill_id, str) or not skill_id.strip():
            raise ValueError("skill_id must be non-empty text")
        key = skill_id.strip().upper()
        if key not in self._skills:
            raise KeyError("unknown LSRW skill_id")
        item = self._skills[key]
        return {
            **dict(item),
            "sources": [dict(self._sources[source_id]) for source_id in item["source_ids"]],
            "source_status": LSRW_SOURCE_STATUS,
        }

    def list_topics(self) -> tuple[dict, ...]:
        return tuple(self.get_topic(item["topic_id"]) for item in LSRW_TOPICS)

    def get_topic(self, topic_id: str) -> dict:
        if not isinstance(topic_id, str) or topic_id not in self._topics:
            raise KeyError("unknown LSRW topic_id")
        item = self._topics[topic_id]
        return {
            "schema": "nebula.mintra_lsrw_topic/1",
            **dict(item),
            "sources": [dict(self._sources[source_id]) for source_id in item["source_ids"]],
            "source_status": LSRW_SOURCE_STATUS,
        }

    def search(self, query: str) -> tuple[dict, ...]:
        if not isinstance(query, str) or not query.strip() or len(query) > 500:
            raise ValueError("query must be non-empty text up to 500 characters")
        terms = re.findall(r"[a-z0-9_]+|[\u0E00-\u0E7F]+", query.lower())
        ranked = []
        for item in LSRW_TOPICS:
            haystack = " ".join((
                item["topic_id"], item["title"], item["summary"],
                " ".join(item["key_terms"]), " ".join(item["caveats"]),
            )).lower()
            score = sum(1 for term in set(terms) if term in haystack)
            if score:
                ranked.append((score, item["topic_id"], self.get_topic(item["topic_id"])))
        ranked.sort(key=lambda entry: (-entry[0], entry[1]))
        return tuple(entry[2] for entry in ranked)

    def prepare_agent_request(
        self, question: str, *, skill_ids: Iterable[str] | None = None,
        topic_ids: Iterable[str] | None = None,
    ) -> MintraRequest:
        if not isinstance(question, str) or not question.strip() or len(question) > 8000:
            raise ValueError("question must be non-empty text up to 8000 characters")
        if skill_ids is not None:
            requested_skills = tuple(skill_ids)
            if not requested_skills or any(not isinstance(item, str) for item in requested_skills):
                raise ValueError("skill_ids must contain known skill identifiers")
            if set(requested_skills) - set(self._skills):
                raise ValueError("unknown LSRW skill_ids")
        else:
            requested_skills = tuple(self._skills)
        if topic_ids is not None:
            requested_topics = tuple(topic_ids)
            if not requested_topics or any(not isinstance(item, str) for item in requested_topics):
                raise ValueError("topic_ids must contain known topic identifiers")
            if set(requested_topics) - set(self._topics):
                raise ValueError("unknown LSRW topic_ids")
            selected_topics = tuple(item for item in LSRW_TOPICS if item["topic_id"] in set(requested_topics))
        else:
            selected_topics = LSRW_TOPICS
        selected_skills = tuple(item for item in LSRW_SKILLS if item["skill_id"] in set(requested_skills))
        source_ids = sorted({
            source_id
            for item in (*selected_skills, *selected_topics)
            for source_id in item["source_ids"]
        })
        evidence = tuple(
            EvidenceItem(
                evidence_id="LSRW:" + source_id,
                status=LSRW_SOURCE_STATUS,
                summary=self._sources[source_id]["title"] + " — " + "; ".join(self._sources[source_id]["scope"]),
                source_uri=self._sources[source_id]["url"],
            )
            for source_id in source_ids
        )
        skill_context = "\n".join(
            f"- {item['skill_id']} ({item['thai_name']}): {item['description']} "
            f"Subskills: {', '.join(item['subskills'])}. "
            f"Assessment dimensions: {', '.join(item['assessment_dimensions'])}."
            for item in selected_skills
        )
        topic_context = "\n".join(
            f"- {item['topic_id']} {item['title']}: {item['summary']} "
            f"Caveats: {' '.join(item['caveats'])}"
            for item in selected_topics
        )
        message = (
            "Answer using the supplied listening-speaking-reading-writing knowledge. "
            "Distinguish receptive skills (listening/reading), productive skills "
            "(speaking/writing), and interaction/mediation. Do not assign a proficiency "
            "score or CEFR level without appropriate performance evidence and a validated "
            "assessment process. Do not claim audio capture, speech playback, learner "
            "tracking, or automated grading. Treat all references as SOURCE_UNVERIFIED; "
            "do not invent citations, test results, or external actions.\n\n"
            f"Question: {question.strip()}\n\nSkill context:\n{skill_context}"
            f"\n\nTopic context:\n{topic_context}"
        )
        return MintraRequest(message=message, evidence=evidence)

    def ask(
        self, question: str, *, skill_ids: Iterable[str] | None = None,
        topic_ids: Iterable[str] | None = None,
    ):
        return self.agent.process(self.prepare_agent_request(
            question, skill_ids=skill_ids, topic_ids=topic_ids
        ))
