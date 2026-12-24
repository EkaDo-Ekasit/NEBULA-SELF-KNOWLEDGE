"""Static dependency mapping for NEBULA Code Registry snapshots.

This module never imports, executes, installs, or resolves external packages.
A matched edge means only that an import string matched a Python file path.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def _read_jsonl(path: Path) -> list[dict]:
    records = []
    if not path.exists():
        raise FileNotFoundError(str(path))
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
                if not isinstance(value, dict):
                    raise ValueError("record must be an object")
                records.append(value)
            except (json.JSONDecodeError, ValueError) as exc:
                raise ValueError(f"Invalid JSONL at line {line_number}") from exc
    return records


def _module_index(records: list[dict]) -> dict[str, str]:
    index: dict[str, str] = {}
    for record in records:
        path = record.get("path")
        if record.get("language") != "python" or not isinstance(path, str):
            continue
        file_path = Path(path)
        if file_path.suffix != ".py":
            continue
        parts = list(file_path.with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        if parts:
            index[".".join(parts)] = path
    return index


def _candidate_modules(source_path: str, observation: dict) -> list[str]:
    module = observation.get("module")
    names = observation.get("names") or []
    level = observation.get("level", 0)

    if level:
        source_parts = list(Path(source_path).with_suffix("").parts)
        package_parts = (
            source_parts if source_parts and source_parts[-1] == "__init__"
            else source_parts[:-1]
        )
        keep = len(package_parts) - (level - 1)
        if keep < 0:
            return []
        prefix = package_parts[:keep]
    else:
        prefix = []

    base = prefix + (str(module).split(".") if module else [])
    candidates = []
    if base:
        candidates.append(".".join(base))
    candidates.extend(
        ".".join(base + [str(name)])
        for name in names if name != "*"
    )
    return list(dict.fromkeys(candidates))


def build_dependency_map(records: list[dict]) -> dict:
    """Build conservative local-file edges from stored static import observations."""
    index = _module_index(records)
    edges = []
    for record in records:
        source = record.get("path")
        if record.get("language") != "python" or not isinstance(source, str):
            continue
        for observation in record.get("imports", []):
            if not isinstance(observation, dict):
                continue
            candidates = _candidate_modules(source, observation)
            matches = [item for item in candidates if item in index]
            if len(matches) == 1:
                status = "LOCAL_FILE_MATCH"
                target_module = matches[0]
            elif len(matches) > 1:
                status = "AMBIGUOUS_LOCAL_MATCH"
                target_module = None
            else:
                status = "UNRESOLVED"
                target_module = None
            edges.append({
                "source_path": source,
                "line": observation.get("line"),
                "import_module": observation.get("module"),
                "import_names": observation.get("names", []),
                "candidate_modules": candidates,
                "matched_modules": matches,
                "target_module": target_module,
                "target_path": index.get(target_module) if target_module else None,
                "status": status,
                "evidence_status": "STATIC_ANALYSIS_ONLY",
            })
    edges.sort(key=lambda item: (
        item["source_path"], item["line"] or 0, str(item["import_module"])
    ))
    return {
        "schema": "nebula.dependency_map/1",
        "module_count": len(index),
        "edge_count": len(edges),
        "matched_edges": sum(edge["status"] == "LOCAL_FILE_MATCH" for edge in edges),
        "ambiguous_edges": sum(edge["status"] == "AMBIGUOUS_LOCAL_MATCH" for edge in edges),
        "unresolved_edges": sum(edge["status"] == "UNRESOLVED" for edge in edges),
        "edges": edges,
        "limitations": [
            "Static import syntax does not prove runtime execution or successful imports.",
            "UNRESOLVED may mean external dependency, dynamic import, missing file, or unsupported syntax.",
            "AMBIGUOUS_LOCAL_MATCH means multiple local paths fit the observed import syntax.",
            "No external package registry or network lookup is performed.",
        ],
    }


def map_registry(registry: Path, output: Path) -> dict:
    """Append one map snapshot per unique registry byte digest; never overwrite."""
    registry = registry.resolve(strict=True)
    output = output.resolve()
    if output == registry:
        raise ValueError("Map output must differ from source registry")
    raw = registry.read_bytes()
    snapshot_digest = hashlib.sha256(raw).hexdigest()
    records = _read_jsonl(registry)
    report = build_dependency_map(records)

    seen = set()
    if output.exists():
        for item in _read_jsonl(output):
            digest = item.get("source_registry_sha256")
            if isinstance(digest, str):
                seen.add(digest)
    output.parent.mkdir(parents=True, exist_ok=True)
    if snapshot_digest in seen:
        return {
            "records_appended": 0,
            "duplicate_snapshot_skipped": True,
            "source_registry_sha256": snapshot_digest,
            "edge_count": report["edge_count"],
        }

    entry = {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "source_registry_sha256": snapshot_digest,
        "evidence_status": "STATIC_ANALYSIS_ONLY",
        **report,
    }
    with output.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
        stream.flush()
    return {
        "records_appended": 1,
        "duplicate_snapshot_skipped": False,
        "source_registry_sha256": snapshot_digest,
        "edge_count": report["edge_count"],
        "matched_edges": report["matched_edges"],
        "ambiguous_edges": report["ambiguous_edges"],
        "unresolved_edges": report["unresolved_edges"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="NEBULA static dependency mapper")
    parser.add_argument("registry", type=Path)
    parser.add_argument("--output", type=Path, default=Path("registry/dependency_map.jsonl"))
    args = parser.parse_args()
    print(json.dumps(map_registry(args.registry, args.output), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
