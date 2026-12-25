import unittest

from src.mintra_agent import MINTRAAgent
from src.mintra_genome_scale import human_genome_scale_manifest, plan_sequence_chunks


class MintraHumanGenomeScaleTests(unittest.TestCase):
    def test_manifest_distinguishes_nucleotides_from_base_pairs(self):
        manifest = human_genome_scale_manifest()
        self.assertEqual(manifest["nuclear_haploid_nucleotides_estimate"], 3_200_000_000)
        self.assertEqual(manifest["t2t_chm13_haploid_base_pairs"], 3_055_000_000)
        self.assertEqual(manifest["mitochondrial_reference_nucleotides"], 16_569)
        self.assertFalse(manifest["sequence_data_loaded"])
        self.assertFalse(manifest["fabricated_sequence_generated"])

    def test_agent_exposes_genome_scale_manifest(self):
        manifest = MINTRAAgent.human_genome_scale_manifest()
        self.assertEqual(manifest["evidence_status"],
                         "SOURCE_VERIFIED_REFERENCE_SCALE_NOT_PERSONAL_SEQUENCE")

    def test_chunk_planner_handles_genome_scale_without_allocating_sequence(self):
        chunks = list(plan_sequence_chunks(3_200_000_000, 1_000_000))
        self.assertEqual(len(chunks), 3200)
        self.assertEqual(chunks[0]["start"], 0)
        self.assertEqual(chunks[-1]["end_exclusive"], 3_200_000_000)
        self.assertEqual(sum(item["length"] for item in chunks), 3_200_000_000)

    def test_chunk_planner_validates_bounds(self):
        with self.assertRaises(ValueError):
            list(plan_sequence_chunks(-1, 100))
        with self.assertRaises(ValueError):
            list(plan_sequence_chunks(100, 0))


if __name__ == "__main__":
    unittest.main()
