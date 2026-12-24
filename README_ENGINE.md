# NEBULA Self-Knowledge Engine — Repository Discovery Foundation

NEBULA inventories explicitly supplied local source files, derives conservative static dependency edges, catalogs syntactic Python declarations, and builds a repository relationship inventory from an explicit local allowlist. It does not execute inspected code or contact external services.

## Quick start

Requires Python 3.10+ and no third-party dependencies.

```bash
python -m unittest discover -s tests -v
python -m src.nebula_self_knowledge scan /absolute/path/to/repository --registry /absolute/path/outside/repository/code_registry.jsonl
python -m src.dependency_mapper /absolute/path/to/code_registry.jsonl --output /absolute/path/to/dependency_map.jsonl
python -m src.capability_mapper /absolute/path/to/code_registry.jsonl --output /absolute/path/to/capability_catalog.jsonl
python -m src.repository_intelligence /absolute/path/to/repository_allowlist.jsonl --output /absolute/path/to/repository_inventory.jsonl
```

## Repository intelligence

The repository intelligence circuit reads only an operator-supplied JSONL allowlist. Every repository record must explicitly set `allowlisted=true` and `access=READ_ONLY`. Relationship targets must also be allowlisted, and every edge must include a relationship type, status, and evidence IDs.

Supported statuses are `VERIFIED`, `COMPANY_REPORTED`, `HISTORICAL_LINK`, and `UNVERIFIED_CLAIM`. These labels are preserved as supplied; the engine does not independently validate their underlying evidence. Similar repository names never create relationships.

Example manifest (synthetic fixture only):

```json
{"full_name":"org/core","access":"READ_ONLY","allowlisted":true,"repository_role":"core","relationships":[{"target":"org/docs","relationship_type":"DOCUMENTS","status":"UNVERIFIED_CLAIM","evidence_ids":["evidence-ref-001"]}]}
{"full_name":"org/docs","access":"READ_ONLY","allowlisted":true,"repository_role":"documentation","relationships":[]}
```

## What the capability catalog means

- FUNCTION_DECLARATION / CLASS_DECLARATION: Python syntax observed by AST.
- UNVALIDATED_STATIC_DECLARATION: declaration observed, but not verified as exported, callable, safe, or operational.
- callable_verified=false: the engine makes no runtime-callability claim.
- STATIC_ANALYSIS_ONLY: catalog evidence comes from source syntax recorded in the code registry.

The dependency map's LOCAL_FILE_MATCH means a static import string matched a Python file path in the registry. UNRESOLVED is not proof of a missing dependency.

## Safety boundary

No network access, credential access, code execution, decorator execution, package installation, remote repository enumeration, deployment, merge, or automated external write is implemented. GitHub Actions runs unit tests only. All JSONL outputs preserve prior observations and skip duplicate source snapshots.
