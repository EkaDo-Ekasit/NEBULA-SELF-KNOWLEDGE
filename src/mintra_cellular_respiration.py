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
        ("OPENSTAX_BIOLOGY_2E_CH7_SUMMARY",),
        ("Glycolysis can proceed without oxygen if NAD+ is regenerated.", "Fermentation does not add ATP beyond the ATP produced by glycolysis.", "Fermentation is not identical to anaerobic respiration, which uses an electron transport chain with a terminal electron acceptor other than oxygen."),
    ),
)




BIOPHYSICS_SOURCES = (
    {
        "source_id": "NCBI_MITOCHONDRION_PROTON_GRADIENT",
        "title": "Molecular Biology of the Cell — The Mitochondrion",
        "publisher": "NCBI Bookshelf",
        "url": "https://www.ncbi.nlm.nih.gov/books/NBK26894/",
        "scope": ["proton_motive_force", "membrane_potential", "delta_pH", "chemiosmosis"],
        "source_status": KNOWLEDGE_STATUS,
    },
    {
        "source_id": "MITO_BIOENERGETICS_QUANTITATIVE_ATP",
        "title": "Quantitative analysis of mitochondrial ATP synthesis",
        "publisher": "PMC",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC8434986/",
        "scope": ["thermodynamics", "proton_motive_force", "ATP_synthesis", "transport_costs"],
        "source_status": KNOWLEDGE_STATUS,
    },
    {
        "source_id": "MITO_ETC_OXPHOS_REVIEW",
        "title": "Mitochondrial electron transport chain: oxidative phosphorylation, oxidant production, and methods of measurement",
        "publisher": "PMC",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC7767752/",
        "scope": ["complex_I", "complex_II", "complex_III", "complex_IV", "proton_leak", "uncoupling"],
        "source_status": KNOWLEDGE_STATUS,
    },
    {
        "source_id": "ATP_SYNTHASE_ROTARY_REVIEW",
        "title": "Mitochondrial ATP synthase: architecture, function and pathology",
        "publisher": "PMC",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC3278611/",
        "scope": ["FoF1_ATP_synthase", "rotary_catalysis", "proton_coupling"],
        "source_status": KNOWLEDGE_STATUS,
    },
)

BIOPHYSICS_TOPICS = (
    {
        "topic_id": "CELL_BIOPHYS_01",
        "title": "Redox thermodynamics and electron-transfer energy",
        "location": "Respiratory-chain redox centers in the inner mitochondrial membrane",
        "summary": "Electron transfer between redox couples can release free energy. Under biochemical standard-state conventions, the relation is ΔG = -nFΔE; actual cellular driving force also depends on concentrations and the prevailing redox state.",
        "inputs": ["electron donor", "electron acceptor", "redox potentials", "temperature", "concentrations"],
        "outputs": ["redox free-energy change", "directional thermodynamic driving force"],
        "key_molecules": ["NADH/NAD+", "FADH2/FAD", "ubiquinone/ubiquinol", "cytochrome c", "O2/H2O"],
        "source_ids": ["MITO_ETC_OXPHOS_REVIEW", "MITO_BIOENERGETICS_QUANTITATIVE_ATP"],
        "caveats": ["ΔG = -nFΔE uses the actual potential difference for the reaction as written; do not mix standard and actual potentials.", "Thermodynamic favorability does not by itself specify reaction rate or enzyme kinetics."],
    },
    {
        "topic_id": "CELL_BIOPHYS_02",
        "title": "Proton-motive force as electrochemical potential",
        "location": "Across the inner mitochondrial membrane",
        "summary": "The proton-motive force combines the electrical membrane-potential component (Δψ) and the chemical proton-gradient component (ΔpH). With a declared matrix-minus-intermembrane-space convention, a common magnitude expression is Δp = Δψ - (2.303RT/F)ΔpH; signs depend on the direction convention.",
        "inputs": ["matrix and intermembrane-space electrical potentials", "matrix and intermembrane-space pH", "temperature"],
        "outputs": ["electrochemical driving force for H+ movement", "stored membrane energy"],
        "key_molecules": ["H+", "Δψ", "ΔpH", "R", "T", "F"],
        "source_ids": ["NCBI_MITOCHONDRION_PROTON_GRADIENT", "MITO_BIOENERGETICS_QUANTITATIVE_ATP"],
        "caveats": ["Δψ alone is not the complete proton-motive force.", "State the membrane-side and sign conventions before numerical calculation.", "A measured membrane-potential dye signal does not independently measure ΔpH."],
    },
    {
        "topic_id": "CELL_BIOPHYS_03",
        "title": "Respiratory-complex proton-translocation coupling",
        "location": "Inner mitochondrial membrane",
        "summary": "In the conventional mammalian mitochondrial accounting per pair of electrons, Complex I translocates about 4 H+, Complex III about 4 H+, Complex IV about 2 H+, while Complex II does not pump protons. These are mechanistic reference values, not a universal rule for every organism or condition.",
        "inputs": ["NADH-linked electron pair", "succinate/Complex-II-linked electron pair", "ubiquinone", "cytochrome c", "oxygen"],
        "outputs": ["proton translocation", "electrochemical gradient"],
        "key_molecules": ["Complex I", "Complex II", "Complex III", "Complex IV", "ubiquinone", "cytochrome c"],
        "source_ids": ["MITO_ETC_OXPHOS_REVIEW", "NCBI_MITOCHONDRION_PROTON_GRADIENT"],
        "caveats": ["Complex II transfers electrons but does not pump protons.", "Complex IV consumes matrix protons in water formation as well as contributing to proton translocation; distinguish pumped from chemical protons.", "Stoichiometry and coupling can differ across species and experimental conditions."],
    },
    {
        "topic_id": "CELL_BIOPHYS_04",
        "title": "Inner-membrane barrier, capacitance and proton leak",
        "location": "Inner mitochondrial membrane and cristae",
        "summary": "The inner membrane maintains charge and proton gradients by restricting passive ion movement and using selective protein pathways. Proton conductance or leak dissipates proton-motive force and can increase substrate oxidation and oxygen consumption without proportional ATP synthesis.",
        "inputs": ["membrane integrity", "proton conductance", "respiratory-chain pumping", "uncoupling proteins and carriers"],
        "outputs": ["membrane potential", "heat dissipation", "altered ATP/O2 coupling"],
        "key_molecules": ["inner mitochondrial membrane", "H+", "uncoupling proteins", "adenine nucleotide translocase"],
        "source_ids": ["MITO_ETC_OXPHOS_REVIEW", "MITO_BIOENERGETICS_QUANTITATIVE_ATP"],
        "caveats": ["Proton leak is not automatically pathological; regulated uncoupling has physiological roles.", "Oxygen-consumption rate alone is not a direct measurement of ATP-production rate."],
    },
    {
        "topic_id": "CELL_BIOPHYS_05",
        "title": "ATP synthase rotary mechanics and coupling stoichiometry",
        "location": "Inner mitochondrial membrane; F1 catalytic head faces the matrix",
        "summary": "Proton flow through Fo drives rotation and conformational changes transmitted to F1 catalytic sites, enabling ADP and inorganic phosphate to form ATP. H+/ATP coupling depends on c-ring architecture and must be distinguished from additional transport costs.",
        "inputs": ["proton-motive force", "ADP", "inorganic phosphate"],
        "outputs": ["ATP", "proton return to matrix"],
        "key_molecules": ["Fo", "F1", "c-ring", "rotor", "stator", "ADP", "Pi"],
        "source_ids": ["ATP_SYNTHASE_ROTARY_REVIEW", "MITO_BIOENERGETICS_QUANTITATIVE_ATP"],
        "caveats": ["Do not assume one universal H+/ATP ratio across all organisms.", "ATP/ADP exchange and phosphate import impose additional energetic costs.", "ATP synthase can run in reverse and hydrolyze ATP under some conditions."],
    },
    {
        "topic_id": "CELL_BIOPHYS_06",
        "title": "Thermodynamic coupling, kinetics and respiratory control",
        "location": "Integrated cytosolic and mitochondrial metabolism",
        "summary": "Oxidative phosphorylation is a coupled non-equilibrium system. Substrate supply, ADP availability, oxygen, redox state, membrane potential, proton leak and enzyme kinetics jointly influence respiratory flux; thermodynamic possibility is not equivalent to measured pathway flux.",
        "inputs": ["fuel and reducing equivalents", "ADP/ATP", "oxygen", "phosphate", "membrane potential"],
        "outputs": ["respiratory flux", "ATP synthesis rate", "heat and metabolic intermediates"],
        "key_molecules": ["NADH/NAD+", "ATP/ADP/AMP", "O2", "Pi", "H+"],
        "source_ids": ["MITO_BIOENERGETICS_QUANTITATIVE_ATP", "MITO_ETC_OXPHOS_REVIEW"],
        "caveats": ["A static pathway diagram cannot predict real-time flux without measured inputs and a validated kinetic model.", "Cell type, substrate, temperature and physiological state alter respiratory control."],
    },
    {
        "topic_id": "CELL_BIOPHYS_07",
        "title": "Reactive oxygen species and electron leak",
        "location": "Mitochondrial respiratory chain and matrix",
        "summary": "A fraction of respiratory-chain electrons can reduce oxygen incompletely, producing reactive oxygen species such as superoxide. Production and removal depend on redox state, membrane potential, substrate supply and antioxidant systems.",
        "inputs": ["electron-carrier reduction state", "oxygen", "respiratory-chain operating state", "antioxidant capacity"],
        "outputs": ["superoxide and downstream reactive oxygen species", "redox signaling or oxidative damage depending on context"],
        "key_molecules": ["O2", "superoxide", "hydrogen peroxide", "superoxide dismutase", "glutathione systems"],
        "source_ids": ["MITO_ETC_OXPHOS_REVIEW"],
        "caveats": ["ROS are not exclusively harmful; concentration, location, duration and clearance determine biological effect.", "Do not infer ROS levels from ATP yield or oxygen consumption alone."],
    },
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
            "biophysics_topic_count": len(BIOPHYSICS_TOPICS),
            "biophysics_source_count": len(BIOPHYSICS_SOURCES),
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
            title_terms = set(re.findall(r"[a-z0-9]+", topic.title.lower()))
            title_score = sum(1 for term in terms if term in title_terms)
            score = sum(1 for term in terms if term in haystack)
            if score:
                # Prefer direct title matches over incidental related-topic matches.
                ranked.append((score + (title_score * 3), title_score, score,
                               topic.topic_id, self.get_topic(topic.topic_id)))
        ranked.sort(key=lambda item: (-item[0], -item[1], -item[2], item[3]))
        return tuple(item[4] for item in ranked)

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


    def list_biophysics_topics(self) -> tuple[dict, ...]:
        """List biophysical mechanisms that extend the existing respiration knowledge."""
        return tuple(dict(topic) for topic in BIOPHYSICS_TOPICS)

    def get_biophysics_topic(self, topic_id: str) -> dict:
        if not isinstance(topic_id, str):
            raise KeyError("unknown cellular respiration biophysics topic_id")
        for topic in BIOPHYSICS_TOPICS:
            if topic["topic_id"] == topic_id:
                source_map = {item["source_id"]: item for item in BIOPHYSICS_SOURCES}
                return {
                    "schema": "nebula.mintra_cellular_respiration_biophysics_topic/1",
                    **dict(topic),
                    "sources": [dict(source_map[item]) for item in topic["source_ids"]],
                    "knowledge_status": KNOWLEDGE_STATUS,
                }
        raise KeyError("unknown cellular respiration biophysics topic_id")

    def search_biophysics(self, query: str) -> tuple[dict, ...]:
        if not isinstance(query, str) or not query.strip() or len(query) > 500:
            raise ValueError("query must be non-empty text up to 500 characters")
        terms = set(re.findall(r"[a-z0-9]+", query.lower()))
        ranked = []
        for topic in BIOPHYSICS_TOPICS:
            haystack = " ".join((
                topic["topic_id"], topic["title"], topic["location"], topic["summary"],
                " ".join(topic["inputs"]), " ".join(topic["outputs"]),
                " ".join(topic["key_molecules"]), " ".join(topic["caveats"]),
            )).lower()
            score = sum(1 for term in terms if term in haystack)
            if score:
                ranked.append((score, topic["topic_id"], self.get_biophysics_topic(topic["topic_id"])))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        return tuple(item[2] for item in ranked)

    def biophysics_manifest(self) -> dict:
        return {
            "schema": "nebula.mintra_cellular_respiration_biophysics/1",
            "topic_count": len(BIOPHYSICS_TOPICS),
            "source_count": len(BIOPHYSICS_SOURCES),
            "topic_ids": tuple(item["topic_id"] for item in BIOPHYSICS_TOPICS),
            "knowledge_status": KNOWLEDGE_STATUS,
            "source_content_bytes_authenticated": False,
            "claim_level_lineage_completed": False,
            "numerical_measurements_available": False,
            "live_sensor_data_connected": False,
            "runtime_external_fetch_enabled": False,
        }

    def biophysical_relations(self) -> dict:
        """Return equations with explicit conventions; no fabricated sensor values."""
        return {
            "schema": "nebula.mintra_cellular_respiration_biophysical_relations/1",
            "relations": [
                {
                    "name": "redox_free_energy",
                    "expression": "ΔG = -n F ΔE",
                    "units": {"delta_g": "J mol-1", "F": "C mol-1", "delta_e": "V"},
                    "scope": "For the reaction as written using the actual redox-potential difference.",
                },
                {
                    "name": "proton_motive_force",
                    "expression": "Δp = Δψ - (2.303 R T / F) ΔpH",
                    "units": {"delta_p": "V", "delta_psi": "V", "delta_pH": "dimensionless"},
                    "convention": "Matrix-minus-intermembrane-space differences; verify sign convention before numerical use.",
                    "scope": "Electrochemical driving force; includes electrical and chemical components.",
                },
                {
                    "name": "electrochemical_energy_per_mole_protons",
                    "expression": "ΔG_H+ = -F Δp",
                    "units": {"delta_g": "J mol-1", "F": "C mol-1", "delta_p": "V"},
                    "scope": "Sign follows the stated direction of proton movement and Δp convention.",
                },
                {
                    "name": "respiratory_chain_reference_pumping",
                    "expression": "NADH-linked: I≈4 + III≈4 + IV≈2 H+ per 2 e-; succinate-linked: II=0 + III≈4 + IV≈2 H+ per 2 e-",
                    "units": {"protons": "H+ per electron pair"},
                    "scope": "Conventional mammalian mitochondrial reference accounting, not universal across organisms.",
                },
            ],
            "fixed_universal_h_plus_per_atp": None,
            "numeric_state_estimation_performed": False,
            "knowledge_status": KNOWLEDGE_STATUS,
        }

    def prepare_biophysics_request(self, question: str, *, topic_ids: Iterable[str] | None = None) -> MintraRequest:
        if not isinstance(question, str) or not question.strip() or len(question) > 8000:
            raise ValueError("question must be non-empty text up to 8000 characters")
        requested_ids = None if topic_ids is None else set(topic_ids)
        selected = BIOPHYSICS_TOPICS if requested_ids is None else tuple(
            topic for topic in BIOPHYSICS_TOPICS
            if topic["topic_id"] in requested_ids
        )
        if topic_ids is not None and not selected:
            raise ValueError("topic_ids must include at least one known biophysics topic")
        source_map = {item["source_id"]: item for item in BIOPHYSICS_SOURCES}
        source_ids = sorted({source_id for topic in selected for source_id in topic["source_ids"]})
        evidence = tuple(
            EvidenceItem(
                evidence_id="BIOPHYSICS:" + source_id,
                status=KNOWLEDGE_STATUS,
                summary=source_map[source_id]["title"] + " — " + "; ".join(source_map[source_id]["scope"]),
                source_uri=source_map[source_id]["url"],
            )
            for source_id in source_ids
        )
        context = "\n".join(
            f"- {item['topic_id']} {item['title']}: {item['summary']} "
            f"Caveats: {' '.join(item['caveats'])}"
            for item in selected
        )
        message = (
            "Answer using only the supplied cellular-respiration biophysics context. "
            "Explain equations with units and sign conventions. Separate thermodynamics "
            "from kinetics, distinguish reference stoichiometry from universal constants, "
            "and state when measured data are absent. Do not infer clinical status.\n\n"
            f"Question: {question.strip()}\n\nBiophysics context:\n{context}"
        )
        return MintraRequest(message=message, evidence=evidence)

    def ask_biophysics(self, question: str, *, topic_ids: Iterable[str] | None = None):
        """Route a biophysics question to the same existing MINTRAAgent."""
        return self.agent.process(self.prepare_biophysics_request(question, topic_ids=topic_ids))

    def ask(self, question: str, *, topic_ids: Iterable[str] | None = None):
        """Pass a prepared evidence-bounded question to the same injected MINTRAAgent."""
        return self.agent.process(
            self.prepare_agent_request(question, topic_ids=topic_ids)
        )
