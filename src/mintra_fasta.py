"""Streaming FASTA ingestion with chunk-level sequence fingerprints.

The parser keeps at most one configured chunk (plus the current input line) in
memory. It hashes normalized uppercase sequence bytes and does not retain raw
sequence after yielding a chunk. A digest identifies bytes; it does not prove
source authenticity or biological correctness.
"""
from __future__ import annotations

import hashlib
from typing import Iterable, Iterator
from urllib.parse import urlsplit


IUPAC_DNA_ALPHABET = frozenset("ACGTRYSWKMBDHVN")


class FastaFormatError(ValueError):
    """Raised when a FASTA stream violates the supported input contract."""


def _validate_source_uri(source_uri: str | None) -> str | None:
    if source_uri is None:
        return None
    if not isinstance(source_uri, str) or not source_uri.strip() or len(source_uri) > 2048:
        raise ValueError("source_uri must be a non-empty HTTP(S) URI of at most 2048 characters")
    parsed = urlsplit(source_uri)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("source_uri must be an absolute HTTP(S) URI")
    return source_uri


def parse_fasta_chunks(
    lines: Iterable[str],
    *,
    chunk_size: int = 1_000_000,
    source_uri: str | None = None,
) -> Iterator[dict]:
    """Parse FASTA text incrementally and yield bounded, hashed sequence chunks.

    Coordinates are zero-based and half-open within each FASTA record.
    Sequence is normalized to uppercase before hashing. Supported symbols are
    the IUPAC DNA ambiguity alphabet (ACGTRYSWKMBDHVN). The caller is responsible
    for acquiring the stream and independently validating its source.
    """
    if isinstance(chunk_size, bool) or not isinstance(chunk_size, int) or chunk_size <= 0:
        raise ValueError("chunk_size must be a positive integer")
    source_uri = _validate_source_uri(source_uri)

    record_id: str | None = None
    record_header: str | None = None
    record_length = 0
    chunk_index = 0
    sequence_buffer: list[str] = []
    line_number = 0

    def emit_chunk() -> dict:
        sequence = "".join(sequence_buffer)
        sequence_bytes = sequence.encode("ascii")
        return {
            "schema": "nebula.mintra_fasta_chunk/1",
            "record_id": record_id,
            "record_header": record_header,
            "chunk_index": chunk_index,
            "start": record_length - len(sequence),
            "end_exclusive": record_length,
            "length": len(sequence),
            "sequence_sha256": hashlib.sha256(sequence_bytes).hexdigest(),
            "hash_algorithm": "SHA-256",
            "hash_scope": "NORMALIZED_UPPERCASE_SEQUENCE_BYTES_ONLY",
            "source_uri": source_uri,
            "source_reference_status": "SOURCE_UNVERIFIED" if source_uri else "NOT_AVAILABLE",
            "source_file_hash_verified": False,
            "sequence_included_in_output": True,
            "sequence_persisted_by_parser": False,
            "sequence": sequence,
        }

    def flush_chunk() -> dict:
        nonlocal chunk_index
        item = emit_chunk()
        sequence_buffer.clear()
        chunk_index += 1
        return item

    for raw_line in lines:
        line_number += 1
        if not isinstance(raw_line, str):
            raise FastaFormatError(f"line {line_number}: FASTA input lines must be text")
        line = raw_line.strip()
        if not line:
            continue

        if line.startswith(">"):
            if record_id is not None:
                if record_length == 0:
                    raise FastaFormatError(
                        f"record {record_id!r} has no sequence before line {line_number}"
                    )
                if sequence_buffer:
                    yield flush_chunk()
            header = line[1:].strip()
            if not header:
                raise FastaFormatError(f"line {line_number}: FASTA header is empty")
            record_header = header
            record_id = header.split()[0]
            record_length = 0
            chunk_index = 0
            sequence_buffer.clear()
            continue

        if record_id is None:
            raise FastaFormatError(
                f"line {line_number}: sequence data appeared before the first FASTA header"
            )

        for symbol in "".join(line.split()).upper():
            if symbol not in IUPAC_DNA_ALPHABET:
                raise FastaFormatError(
                    f"line {line_number}: unsupported DNA symbol {symbol!r} in record {record_id!r}"
                )
            sequence_buffer.append(symbol)
            record_length += 1
            if len(sequence_buffer) == chunk_size:
                yield flush_chunk()

    if record_id is not None:
        if record_length == 0:
            raise FastaFormatError(f"record {record_id!r} has no sequence")
        if sequence_buffer:
            yield flush_chunk()
