# NEBULA Self-Knowledge Engine

## Mission
Build an evidence-first, read-only inventory of repository contents so NEBULA can describe what is actually present before proposing changes.

## Identity
- Project: NEBULA Self-Knowledge
- Project ID: NS-NEBULA-SELF-KNOWLEDGE-001
- Core: OCTOPUS CORE
- AI partners: GP × MINTRA (equal collaborators)
- Upstream context: NS-NEBULA-AUTO-CORE-001
- Default operating mode: PUBLIC_READ_ONLY

## Initial execution boundary
1. Scan only a directory explicitly supplied by the operator.
2. Read file bytes; calculate SHA-256 from those exact bytes.
3. Append one JSONL record per newly observed content hash and path.
4. Never rewrite or delete prior registry records.
5. Extract Python import statements as static observations only. Do not claim that imports resolve or that packages are installed.
6. Do not execute discovered repository code.
7. Do not access networks, credentials, secrets, or external providers.

## Evidence semantics
- SOURCE_VERIFIED: the local scanner directly observed the file bytes and calculated the digest.
- SOURCE_UNVERIFIED: a claim or reference has not been checked against source bytes.
- SYNTHETIC_FIXTURE: test-only data created by tests.
- SIMULATION_ASSUMPTION: an explicitly declared simulation assumption.
- NOT_AVAILABLE: evidence required for a conclusion is absent.

A file hash proves identity of the bytes scanned; it does not prove authorship, safety, correctness, or remote GitHub state.

## First circuit
Explicit directory → safe file enumeration → SHA-256 → append-only JSONL registry → static Python import observations → human review.

## Deferred capabilities
Remote repository discovery, GitHub commit binding, cross-repository dependency resolution, provider adapters, runtime/API capability discovery, and automated PR generation are not implemented in this foundation. They require separately authorized integrations and evidence.

## Governance
APPEND_ONLY; SOURCE_POLICY=PRESERVE_ORIGINAL; NO_ERASE; NO_FABRICATED_DATA; FAKE_HASH=FORBIDDEN; DUPLICATE_CHECK=SHA256; ADD_WITHOUT_ERASE; AUTO_MERGE=FALSE; AUTO_DEPLOY=FALSE; OWNER_APPROVAL=REQUIRED.
