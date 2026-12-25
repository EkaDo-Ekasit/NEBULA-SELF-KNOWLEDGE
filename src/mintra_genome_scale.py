"""Evidence-labelled human genome scale metadata for MINTRA.

This module stores reference-scale counts, not an individual's DNA sequence.
It never fabricates bases or allocates billions of per-nucleotide objects.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Iterator


@dataclass(frozen=True)
class HumanGenomeScale:
    nuclear_haploid_nucleotides_estimate: int = 3_200_000_000
    t2t_chm13_haploid_base_pairs: int = 3_055_000_000
    mitochondrial_reference_nucleotides: int = 16_569
    diploid_nuclear_nucleotide_positions_estimate: int = 6_400_000_000
    nucleotide_alphabet: tuple[str, ...] = ("A", "C", "G", "T")
    ambiguous_reference_symbol: str = "N"
    evidence_status: str = "SOURCE_VERIFIED_REFERENCE_SCALE_NOT_PERSONAL_SEQUENCE"
    nuclear_reference_source: str = "https://www.ncbi.nlm.nih.gov/books/NBK21134/"
    t2t_reference_source: str = "https://pmc.ncbi.nlm.nih.gov/articles/PMC9186530/"
    mitochondrial_reference_accession: str = "NC_012920.1"
    mitochondrial_reference_source: str = "https://www.ncbi.nlm.nih.gov/nuccore/NC_012920.1"


def human_genome_scale_manifest() -> dict:
    """Return immutable reference counts with explicit unit distinctions."""
    profile = asdict(HumanGenomeScale())
    profile["unit_notes"] = {
        "nuclear_haploid_nucleotides_estimate":
            "Approximate nucleotide count for one nuclear haploid set; not an exact universal individual genome.",
        "t2t_chm13_haploid_base_pairs":
            "Base-pair length of the T2T-CHM13 assembly; one reference assembly, not a universal human genome.",
        "mitochondrial_reference_nucleotides":
            "Length of the human mitochondrial reference sequence NC_012920.1.",
        "diploid_nuclear_nucleotide_positions_estimate":
            "Approximate two-copy nuclear position count; actual complement varies by individual and sex chromosomes.",
    }
    profile["sequence_data_loaded"] = False
    profile["personal_genome_claim"] = False
    profile["fabricated_sequence_generated"] = False
    return profile


def plan_sequence_chunks(total_length: int, chunk_size: int = 1_000_000) -> Iterator[dict]:
    """Yield bounded, zero-based half-open ranges without materializing the genome."""
    if isinstance(total_length, bool) or not isinstance(total_length, int) or total_length < 0:
        raise ValueError("total_length must be a non-negative integer")
    if isinstance(chunk_size, bool) or not isinstance(chunk_size, int) or chunk_size <= 0:
        raise ValueError("chunk_size must be a positive integer")
    total_chunks = (total_length + chunk_size - 1) // chunk_size
    for index, start in enumerate(range(0, total_length, chunk_size)):
        end = min(start + chunk_size, total_length)
        yield {
            "chunk_index": index,
            "start": start,
            "end_exclusive": end,
            "length": end - start,
            "total_chunks": total_chunks,
        }
