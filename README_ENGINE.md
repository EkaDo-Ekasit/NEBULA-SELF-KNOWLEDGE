# NEBULA Self-Knowledge Engine — Foundation

This repository contains the first local, read-only inventory circuit.

## Run

Requires Python 3.10+ and no third-party dependencies.

```bash
python -m unittest discover -s tests -v
python -m src.nebula_self_knowledge scan /absolute/path/to/repository \
  --registry /absolute/path/outside/repository/code_registry.jsonl
```

The registry is JSON Lines. Each record binds a relative path to the SHA-256 of the exact bytes read. Re-running a scan skips an already recorded (path, digest) pair; changed content creates a new record and does not erase the old one.

## Important limits

- The scanner only examines the local directory explicitly provided.
- It does not clone or enumerate GitHub repositories.
- It does not execute scanned code.
- Python imports are syntax-level observations, not proof that dependencies resolve.
- A local byte hash does not prove remote commit identity, authorship, safety, or correctness.
- No network access, secrets access, deployment, merge, or automatic changes are implemented.
