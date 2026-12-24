# NEBULA Self-Knowledge Engine

## Mission
Build an evidence-first, read-only inventory and static dependency map from explicitly supplied local repository content.

## Identity
- Project: NEBULA Self-Knowledge
- Project ID: NS-NEBULA-SELF-KNOWLEDGE-001
- Core: OCTOPUS CORE
- AI partners: GP × MINTRA (equal collaborators)
- Upstream context: NS-NEBULA-AUTO-CORE-001
- Default operating mode: PUBLIC_READ_ONLY

## Current circuit
1. Scan an explicitly supplied local directory.
2. Read file bytes and calculate SHA-256 from those exact bytes.
3. Append unseen (path, digest) observations to JSONL.
4. Extract Python imports using AST without importing or executing target code.
5. Build a conservative static dependency map by matching import names to Python paths already present in the registry.
6. Append one dependency-map snapshot per unique registry SHA-256.

## Evidence semantics
- SOURCE_VERIFIED: the local scanner directly observed file bytes and calculated the digest.
- STATIC_ANALYSIS_ONLY: a relationship was derived from stored import syntax and path matching; it is not runtime proof.
- SOURCE_UNVERIFIED: a claim or reference has not been checked against source bytes.
- SYNTHETIC_FIXTURE: test-only data created by tests.
- SIMULATION_ASSUMPTION: an explicitly declared simulation assumption.
- NOT_AVAILABLE: evidence required for a conclusion is absent.

A file hash proves identity of the bytes scanned; it does not prove authorship, safety, correctness, or remote GitHub state. A LOCAL_FILE_MATCH means only that an import string matched a path in the registry. UNRESOLVED is deliberately ambiguous: it may be an external package, missing local file, dynamic import, or unsupported syntax.

## Run
```bash
python -m unittest discover -s tests -v
python -m src.nebula_self_knowledge scan /absolute/path/to/repository --registry /absolute/path/outside/repository/code_registry.jsonl
python -m src.dependency_mapper /absolute/path/to/code_registry.jsonl --output /absolute/path/to/dependency_map.jsonl
```

## Boundaries
- No remote repository enumeration or cloning is implemented.
- No network, credential, secret, or provider access.
- No discovered code is executed.
- No dependency is installed or resolved against package registries.
- No merge, deployment, or automatic repository mutation.
- GitHub Actions runs only the unit-test suite.
- The registry and dependency map are append-only JSONL snapshots.
