# NEBULA Self-Knowledge Engine — Repository Discovery Foundation

NEBULA inventories explicitly supplied local source files, derives conservative static dependency edges, and catalogs syntactic Python function/class declarations. It does not execute inspected code or contact external services.

## Quick start

Requires Python 3.10+ and no third-party dependencies.

```bash
python -m unittest discover -s tests -v
python -m src.nebula_self_knowledge scan /absolute/path/to/repository --registry /absolute/path/outside/repository/code_registry.jsonl
python -m src.dependency_mapper /absolute/path/to/code_registry.jsonl --output /absolute/path/to/dependency_map.jsonl
python -m src.capability_mapper /absolute/path/to/code_registry.jsonl --output /absolute/path/to/capability_catalog.jsonl
```

## What the catalog means

- FUNCTION_DECLARATION / CLASS_DECLARATION: Python syntax observed by AST.
- UNVALIDATED_STATIC_DECLARATION: declaration observed, but not verified as exported, callable, safe, or operational.
- callable_verified=false: the engine makes no runtime-callability claim.
- STATIC_ANALYSIS_ONLY: catalog evidence comes from source syntax recorded in the code registry.

The dependency map's LOCAL_FILE_MATCH means a static import string matched a Python file path in the registry. UNRESOLVED is not proof of a missing dependency.

## Safety boundary

No network access, credential access, code execution, decorator execution, package installation, deployment, merge, or automated external write is implemented. GitHub Actions runs unit tests only. All JSONL outputs preserve prior observations and skip duplicate source snapshots.
