# NEBULA Self-Knowledge Engine — Repository Discovery Foundation

NEBULA's first circuit inventories local source files and derives a conservative static dependency map. It does not execute inspected code or contact external services.

## Quick start

Requires Python 3.10+ and no third-party dependencies.

```bash
python -m unittest discover -s tests -v

python -m src.nebula_self_knowledge scan /absolute/path/to/repository \
  --registry /absolute/path/outside/repository/code_registry.jsonl

python -m src.dependency_mapper /absolute/path/to/code_registry.jsonl \
  --output /absolute/path/to/dependency_map.jsonl
```

## What the map means

- `LOCAL_FILE_MATCH`: a static import string matched a Python file path in the registry.
- `UNRESOLVED`: no local path match was found. This is not proof of a missing dependency.
- `STATIC_ANALYSIS_ONLY`: the relationship is derived from syntax and registry path matching, not runtime tracing.

Both JSONL outputs preserve prior observations and skip duplicate snapshots.

## Safety boundary

No network access, credential access, code execution, package installation, deployment, merge, or automated external write is implemented. GitHub Actions runs unit tests only.
