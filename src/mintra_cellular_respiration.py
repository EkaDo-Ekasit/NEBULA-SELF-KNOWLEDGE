"""Evidence-linked biochemical knowledge base for aerobic cellular respiration.

This is a compact educational reference, not a clinical diagnostic engine.
Statements are authored summaries linked to public educational/biomedical
references. Until source bytes and claim-level lineage are independently
registered, every reference remains SOURCE_UNVERIFIED.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import re
from typing import Iterable

from src.mintra_agent import EvidenceItem, MINTRAAgent, MintraRequest


KNOWLEDGE_SCHEMA = "nebula.mintra_cellular_respiration_knowledge/1"
TOPIC_SCHEMA = "nebula.mintra_biochemistry_topic/1"
KNOWLEDGE_STATUS = "SOURCE_UNVERIFIED"

SOURCES = (
    {
        "source_id": "OPENSTAX_BIOLOGY_2E_CH7_SUMMARY",
        "title": "Biology 2e — Chapter 7 Chapter Summary",
        "publisher": "OpenStax, Rice University",
        "url": "https://openstax.org/books/biology-2e/pages/7-chapter-summary",
        "scope": ["glycolysis", "pyruvate_oxidation", "citric_acid_cycle", "fermentation", "ATP_yield"],
        "source_status": KNOWLEDGE_STATUS,
    },
    {
        "source_id": "OPENSTAX_BIOLOGY_2E_CH7_3",
        "title": "Biology 2e — Oxidation of Pyruvate and the Citric Acid Cycle",
        "publisher": "OpenStax, Rice University",
        "url": "https://openstax.org/books/biology-2e/pages/7-3-oxidation-of-pyruvate-and-the-citric-acid-cycle",
        "scope": ["pyruvate_oxidation", "citric_acid_cycle", "mitochondrial_matrix"],
        "source_status": KNOWLEDGE_STATUS,
    },
    {
        "source_id": "OPENSTAX_BIOLOGY_2E_CH7_4",
        "title": "Biology 2e — Oxidative Phosphorylation",
        "publisher": "OpenStax, Rice University",
        "url": "https://openstax.org/books/biology-2e/pages/7-4-oxidative-phosphorylation",
        "scope": ["electron_transport_chain", "proton_gradient", "ATP_synthase", "chemiosmosis"],
        "source_status": KNOWLEDGE_STATUS,
    },
    {
        "source_id": "NCBI_STATPEARLS_ETC",
        "title": "Biochemistry, Electron Transport Chain",
        "publisher": "NCBI Bookshelf / StatPearls",
        "url": "https://www.ncbi.nlm.nih.gov/books/NBK526105/",
        "scope": ["complex_I", "complex_II", "complex_III", "complex_IV", "oxygen", "ATP_synthase"],
        "source_status": KNOWLEDGE_STATUS,
    },
    {
        "source_id": "NCBI_MOLECULAR_BIOLOGY_OF_CELL_MITOCHONDRION",
        "title": "Molecular Biology of the Cell — The Mitochondrion",
        "publisher": "NCBI Bookshelf",
        "url": "https://www.ncbi.nlm.nih.gov/books/NBK26894/",
        "scope": ["electron_transport_chain", "redox", "oxygen", "mitochondrial_membrane"],
        "source_status": KNOWLEDGE_STATUS,
    },
    {
        "source_id": "OPENSTAX_BIOLOGY_2E_REGULATION",
        "title": "Biology 2e — Regulation of Cellular Respiration",
        "publisher": "OpenStax, Rice University",
        "url": "https://openstax.org/books/biology-2e/pages/7-7-regulation-of-cellular-respiration",
        "scope": ["regulation", "ATP_ADP_AMP", "NADH", "feedback"],
        "source_status": KNOWLEDGE_STATUS,
    },
)


@dataclass(frozen=True)
class BiochemistryTopic:
    topic_id: str
    title: str
    location: str
    summary: str
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    key_molecules: tuple[str, ...]
    source_ids: tuple[str, ...]
    caveats: tuple[str, ...]

    def to_dict(self) -> dict:
        return asdict(self)


TOPICS = (
    BiochemistryTopic(
        "CELL_RESP_01", "Glycolysis", "Cytosol",
        "One glucose molecule is converted into two pyruvate molecules through ten enzyme-catalyzed steps. The pathway includes an ATP-investment phase and an ATP-payoff phase.",
        ("Glucose", "2 ATP", "2 NAD+", "ADP", "Pi"),
        ("2 Pyruvate", "Net 2 ATP", "2 NADH", "Water"),
        ("Hexokinase or glucokinase", "Phosphofructokinase-1", "Pyruvate kinase", "NAD+", "NADH"),
        ("OPENSTAX_BIOLOGY_2E_CH7_SUMMARY", "OPENSTAX_BIOLOGY_2E_REGULATION"),
        ("Glycolysis occurs in the cytosol and does not directly consume molecular oxygen.", "The two NADH formed in the cytosol require shuttle systems for their reducing equivalents to contribute to mitochondrial oxidative phosphorylation."),
    ),
    BiochemistryTopic(
        "CELL_RESP_02", "Pyruvate oxidation / Pyruvate dehydrogenase reaction", "Mitochondrial matrix in eukaryotic cells",
        "The pyruvate dehydrogenase complex links glycolysis to the citric acid cycle by converting pyruvate into acetyl-CoA.",
        ("Pyruvate", "Coenzyme A", "NAD+"),
        ("Acetyl-CoA", "CO2", "NADH"),
        ("Pyruvate dehydrogenase complex", "TPP", "Lipoamide", "FAD", "NAD+", "CoA"),
        ("OPENSTAX_BIOLOGY_2E_CH7_SUMMARY", "OPENSTAX_BIOLOGY_2E_CH7_3"),
        ("This oxidative decarboxylation is not a step of the citric acid cycle itself.", "The location statement applies to eukaryotic mitochondria; prokaryotes do not have mitochondria."),
    ),
    BiochemistryTopic(
        "CELL_RESP_03", "Citric acid cycle / TCA / Krebs cycle", "Mitochondrial matrix; succinate dehydrogenase is embedded in the inner mitochondrial membrane",
        "The acetyl group from acetyl-CoA is oxidized through a cyclic sequence; oxaloacetate is regenerated.",
        ("Acetyl-CoA", "NAD+", "FAD", "GDP or ADP", "Pi", "Water"),
        ("2 CO2 per acetyl-CoA", "3 NADH", "1 FADH2", "1 GTP or ATP", "CoA-SH"),
        ("Citrate", "Isocitrate", "Alpha-ketoglutarate", "Succinyl-CoA", "Succinate", "Fumarate", "Malate", "Oxaloacetate"),
        ("OPENSTAX_BIOLOGY_2E_CH7_3", "OPENSTAX_BIOLOGY_2E_CH7_SUMMARY"),
        ("One turn occurs per acetyl-CoA; two turns occur for each glucose fully converted to two acetyl-CoA.", "Cycle intermediates can be withdrawn for biosynthesis, so the cycle is amphibolic rather than solely an energy-yielding loop."),
    ),
    BiochemistryTopic(
        "CELL_RESP_04", "Electron transport chain (ETC)", "Inner mitochondrial membrane",
        "Electrons from NADH and FADH2 move through membrane complexes and mobile carriers in redox reactions. Complexes I, III, and IV couple electron transfer to proton translocation; Complex II transfers electrons but does not pump protons.",
        ("NADH", "FADH2 via Complex II-linked succinate oxidation", "O2"),
        ("NAD+", "FAD", "H2O", "Electrochemical proton gradient"),
        ("Complex I / NADH:ubiquinone oxidoreductase", "Complex II / succinate dehydrogenase", "Ubiquinone / CoQ", "Complex III / cytochrome bc1", "Cytochrome c", "Complex IV / cytochrome c oxidase"),
        ("NCBI_STATPEARLS_ETC", "NCBI_MOLECULAR_BIOLOGY_OF_CELL_MITOCHONDRION", "OPENSTAX_BIOLOGY_2E_CH7_4"),
        ("Complex II does not pump protons.", "Oxygen is the terminal electron acceptor in aerobic mitochondrial respiration and is reduced to water.", "Electron flow and proton pumping depend on intact membrane organization and available substrates and ADP."),
    ),
    BiochemistryTopic(
        "CELL_RESP_05", "Chemiosmosis and proton-motive force", "Across the inner mitochondrial membrane",
        "Electron transport establishes an electrochemical H+ gradient, consisting of a chemical gradient (ΔpH) and electrical potential (Δψ). Proton return through ATP synthase couples this stored electrochemical energy to ATP formation.",
        ("Proton gradient", "ADP", "Inorganic phosphate"),
        ("ATP", "Dissipated proton-motive force"),
        ("H+", "Membrane potential", "ΔpH", "Δψ", "Proton-motive force"),
        ("OPENSTAX_BIOLOGY_2E_CH7_4", "NCBI_STATPEARLS_ETC"),
        ("The proton gradient is not simply a concentration difference; the electrical component also contributes.", "Proton leak and transport costs affect coupling efficiency."),
    ),
    BiochemistryTopic(
        "CELL_RESP_06", "ATP synthase / Complex V", "Inner mitochondrial membrane; catalytic F1 head faces the matrix",
        "Proton flow through the Fo sector drives rotary/conformational changes that enable the F1 catalytic sector to synthesize ATP from ADP and inorganic phosphate.",
        ("ADP", "Inorganic phosphate", "Proton-motive force"),
        ("ATP", "Protons returned to the matrix"),
        ("Fo sector", "F1 sector", "Rotary catalysis", "ADP", "Pi"),
        ("NCBI_STATPEARLS_ETC", "OPENSTAX_BIOLOGY_2E_CH7_4", "NCBI_MOLECULAR_BIOLOGY_OF_CELL_MITOCHONDRION"),
        ("ATP synthase is reversible under some conditions and can hydrolyze ATP to pump protons.", "The H+ cost per ATP depends on ATP synthase structure and associated transport costs; do not assume one universal fixed integer for every organism."),
    ),
    BiochemistryTopic(
        "CELL_RESP_07", "Respiratory control and metabolic regulation", "Cytosol and mitochondria; distributed enzyme control",
        "Respiratory flux responds to cellular energy demand, substrate availability, redox state, oxygen availability, and regulation of key enzymes. ATP/ADP/AMP and NADH/NAD+ ratios provide important signals.",
        ("Glucose and other fuel substrates", "ADP", "NAD+", "O2"),
        ("ATP", "CO2", "H2O", "Heat"),
        ("PFK-1", "Pyruvate dehydrogenase", "Isocitrate dehydrogenase", "Alpha-ketoglutarate dehydrogenase", "ATP/ADP/AMP", "NADH/NAD+"),
        ("OPENSTAX_BIOLOGY_2E_REGULATION", "OPENSTAX_BIOLOGY_2E_CH7_SUMMARY"),
        ("Regulation differs by tissue, organism, substrate, and physiological state.", "A single ATP concentration or a single pathway rate is not a complete measure of whole-cell energy state."),
    ),
    BiochemistryTopic(
        "CELL_RESP_08", "Fermentation and glycolysis without aerobic respiration", "Cytosol",
        "When oxidative reoxidation of NADH is unavailable or insufficient, fermentation pathways regenerate NAD+ so glycolysis can continue. Fermentation itself does not add ATP beyond glycolytic substrate-level phosphorylation.",
        ("Pyruvate or a derivative", "NADH", "NAD+ regeneration pathway"),
        ("Lactate in lactic fermentation, or ethanol and CO2 in alcoholic fermentation", "Regenerated NAD+"),
        ("Lactate dehydrogenase", "Alcohol dehydrogenase", "NADH", "NAD+"),
        ("OPENSTAX_BIOLOGY_2E_CH7_SUMMARY"),
        ("Glycolysis can proceed without oxygen if NAD+ is regenerated.", "Fermentation is not identical to anaerobic respiration, which uses an electron transport chain with a terminal electron acceptor other than oxygen."),
    ),
)


class MintraCellularRespirationKnowledge:
    """Queryable, source-linked knowledge and request builder for MINTRA."""

    def __init__(self, agent: MINTRAAgent):
        if not isinstance(agent, MINTRAAgent):
            raise TypeError("agent must be an existing MINTRAAgent instance")
        self.agent = agent
        self._topics = {topic.topic_id: topic for topic in TOPICS}
        self._sources = {source["source_id"]: source for source in SOURCES}

    def inspect(self) -> dict:
        return {
            "schema": KNOWLEDGE_SCHEMA,
            "agent_identity": "MINTRA",
            "topic_count": len(self._topics),
            "source_count": len(self._sources),
            "topics": tuple(sorted(self._topics)),
            "source_status": KNOWLEDGE_STATUS,
            "source_content_bytes_authenticated": False,
            "claim_level_lineage_completed": False,
            "persistent_storage_written": False,
            "external_sources_contacted_at_runtime": False,
        }

    def list_topics(self) -> tuple[dict, ...]:
        return tuple(topic.to_dict() for topic in TOPICS)

    def get_topic(self, topic_id: str) -> dict:
        if not isinstance(topic_id, str) or topic_id not in self._topics:
            raise KeyError("unknown cellular respiration topic_id")
        topic = self._topics[topic_id]
        return {
            "schema": TOPIC_SCHEMA,
            **topic.to_dict(),
            "sources": [dict(self._sources[source_id]) for source_id in topic.source_ids],
            "knowledge_status": KNOWLEDGE_STATUS,
        }

    def search_topics(self, query: str) -> tuple[dict, ...]:
        if not isinstance(query, str) or not query.strip() or len(query) > 500:
            raise ValueError("query must be non-empty text up to 500 characters")
        terms = set(re.findall(r"[a-z0-9]+", query.lower()))
        ranked = []
        for topic in TOPICS:
            haystack = " ".join((
                topic.topic_id, topic.title, topic.location, topic.summary,
                " ".join(topic.inputs), " ".join(topic.outputs),
                " ".join(topic.key_molecules), " ".join(topic.caveats),
            )).lower()
            score = sum(1 for term in terms if term in haystack)
            if score:
                ranked.append((score, topic.topic_id, self.get_topic(topic.topic_id)))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        return tuple(item[2] for item in ranked)

    def prepare_agent_request(self, question: str, *, topic_ids: Iterable[str] | None = None) -> MintraRequest:
        if not isinstance(question, str) or not question.strip() or len(question) > 8000:
            raise ValueError("question must be non-empty text up to 8000 characters")
        selected = TOPICS if topic_ids is None else tuple(
            self._topics[item] for item in topic_ids
            if isinstance(item, str) and item in self._topics
        )
        if topic_ids is not None and not selected:
            raise ValueError("topic_ids must include at least one known topic")
        source_ids = sorted({source_id for topic in selected for source_id in topic.source_ids})
        evidence = tuple(
            EvidenceItem(
                evidence_id="BIOCHEM:" + source_id,
                status=KNOWLEDGE_STATUS,
                summary=(
                    self._sources[source_id]["title"] + " — "
                    + "; ".join(self._sources[source_id]["scope"])
                ),
                source_uri=self._sources[source_id]["url"],
            )
            for source_id in source_ids
        )
        topic_context = "\n".join(
            f"- {topic.topic_id} {topic.title}: {topic.summary} "
            f"Location: {topic.location}. Caveats: {' '.join(topic.caveats)}"
            for topic in selected
        )
        message = (
            "Answer the following cellular-respiration biochemistry question using "
            "only the supplied knowledge context and source references. Separate "
            "established textbook-level mechanisms from uncertainty. Do not invent "
            "stoichiometry or clinical interpretations. State when evidence is insufficient.\n\n"
            f"Question: {question.strip()}\n\nKnowledge context:\n{topic_context}"
        )
        return MintraRequest(message=message, evidence=evidence)


    def energy_balance_per_glucose(self) -> dict:
        """Return conventional bookkeeping with explicitly qualified ATP yield."""
        return {
            "schema": "nebula.mintra_cellular_respiration_energy_balance/1",
            "basis": "ONE_GLUCOSE_COMPLETELY_OXIDIZED_AEROBICALLY_IN_EUKARYOTIC_CELLS",
            "glycolysis_net_atp": 2,
            "pyruvate_dehydrogenase_atp": 0,
            "citric_acid_cycle_gtp_or_atp_equivalents": 2,
            "total_substrate_level_atp_equivalents": 4,
            "total_nadh": 10,
            "total_fadh2": 2,
            "approximate_atp_per_nadh": 2.5,
            "approximate_atp_per_fadh2": 1.5,
            "approximate_oxidative_phosphorylation_atp": "26-28",
            "approximate_total_atp": "30-32",
            "knowledge_status": KNOWLEDGE_STATUS,
            "calculation_note": (
                "The range reflects different shuttles for cytosolic NADH and "
                "variable transport/leak/coupling costs; it is not a guaranteed "
                "yield for every cell or condition."
            ),
            "excluded_from_fixed_yield": [
                "variable substrate entry and redox shuttles",
                "proton leak and uncoupling",
                "ATP/ADP and phosphate transport costs",
                "biosynthetic diversion of pathway intermediates",
                "cell-type and physiological-state differences",
            ],
            "source_ids": [
                "OPENSTAX_BIOLOGY_2E_CH7_SUMMARY",
                "NCBI_MOLECULAR_BIOLOGY_OF_CELL_MITOCHONDRION",
            ],
        }

    def ask(self, question: str, *, topic_ids: Iterable[str] | None = None):
        """Pass a prepared evidence-bounded question to the same injected MINTRAAgent."""
        return self.agent.process(
            self.prepare_agent_request(question, topic_ids=topic_ids)
        )
