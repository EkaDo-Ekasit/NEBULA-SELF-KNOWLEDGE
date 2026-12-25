import hashlib
import unittest

from src.mintra_agent import MINTRAAgent
from src.mintra_fasta import FastaFormatError, parse_fasta_chunks


class MintraFastaStreamingTests(unittest.TestCase):
    def test_streams_normalized_chunks_with_record_local_coordinates(self):
        lines = [">chr1 human reference\n", "acgtNry\n", ">MT mitochondria\n", "ttaa\n"]
        chunks = list(parse_fasta_chunks(lines, chunk_size=4, source_uri="https://example.org/ref.fa"))
        self.assertEqual(
            [(c["record_id"], c["start"], c["end_exclusive"], c["sequence"])
             for c in chunks],
            [("chr1", 0, 4, "ACGT"), ("chr1", 4, 7, "NRY"), ("MT", 0, 4, "TTAA")],
        )
        self.assertEqual(chunks[0]["sequence_sha256"], hashlib.sha256(b"ACGT").hexdigest())
        self.assertEqual(chunks[0]["hash_scope"], "NORMALIZED_UPPERCASE_SEQUENCE_BYTES_ONLY")
        self.assertEqual(chunks[0]["source_reference_status"], "SOURCE_UNVERIFIED")
        self.assertFalse(chunks[0]["source_file_hash_verified"])
        self.assertTrue(chunks[0]["sequence_included_in_output"])
        self.assertFalse(chunks[0]["sequence_persisted_by_parser"])

    def test_agent_exposes_streaming_fasta_ingestion(self):
        chunks = list(MINTRAAgent.parse_fasta_chunks([">x\n", "acgt\n"], chunk_size=2))
        self.assertEqual([item["sequence_sha256"] for item in chunks],
                         [hashlib.sha256(b"AC").hexdigest(),
                          hashlib.sha256(b"GT").hexdigest()])

    def test_rejects_sequence_before_header_and_empty_records(self):
        with self.assertRaises(FastaFormatError):
            list(parse_fasta_chunks(["ACGT\n"]))
        with self.assertRaises(FastaFormatError):
            list(parse_fasta_chunks([">empty\n", ">next\n", "A\n"]))

    def test_rejects_invalid_symbols_and_non_text_lines(self):
        with self.assertRaises(FastaFormatError):
            list(parse_fasta_chunks([">x\n", "ACGTZ\n"]))
        with self.assertRaises(FastaFormatError):
            list(parse_fasta_chunks([">x\n", b"ACGT"]))

    def test_validates_chunk_size_and_source_uri(self):
        for size in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                list(parse_fasta_chunks([">x\n", "A\n"], chunk_size=size))
        with self.assertRaises(ValueError):
            list(parse_fasta_chunks([">x\n", "A\n"], source_uri="file:///tmp/ref.fa"))


if __name__ == "__main__":
    unittest.main()
