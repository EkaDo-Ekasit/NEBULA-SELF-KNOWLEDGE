"""Evidence-first, read-only repository inventory for NEBULA.

The scanner never executes discovered files and never accesses the network.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

EXCLUDED_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "__pycache__",
    "node_modules", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    "dist", "build",
}
LANGUAGES = {
    ".py": "python", ".js": "javascript", ".jsx": "javascript",
    ".ts": "typescript", ".tsx": "typescript", ".json": "json",
    ".md": "markdown", ".yml": "yaml", ".yaml": "yaml",
    ".toml": "toml", ".sql": "sql", ".sh": "shell",
    ".html": "html", ".css": "css",
}


def sha256_bytes(data: bytes) -> str:
    """Return SHA-256 of the exact bytes supplied."""
    return hashlib.sha256(data).hexdigest()


def iter_files(root: Path) -> Iterator[Path]:
    """Yield regular files under root, excluding common generated/vendor dirs."""
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(str(root))
    for current, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(
            d for d in dirs
            if d not in EXCLUDED_DIRS
            and not (Path(current) / d).is_symlink()
        )
        for name in sorted(names):
            candidate = Path(current) / name
            if candidate.is_symlink() or not candidate.is_file():
                continue
            yield candidate


def python_import_observations(data: bytes, relative_path: str) -> list[dict]:
    """Extract imports without importing or executing target modules."""
    if not relative_path.endswith(".py"):
        return []
    try:
        source = data.decode("utf-8")
        tree = ast.parse(source, filename=relative_path)
    except (UnicodeDecodeError, SyntaxError):
        return []
    observations = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                observations.append({
                    "kind": "STATIC_IMPORT_OBSERVED",
                    "module": alias.name,
                    "names": [],
                    "level": 0,
                    "line": node.lineno,
                })
        elif isinstance(node, ast.ImportFrom):
            observations.append({
                "kind": "STATIC_IMPORT_OBSERVED",
                "module": node.module,
                "names": [alias.name for alias in node.names],
                "level": node.level,
                "line": node.lineno,
            })
    return sorted(observations, key=lambda item: (item["line"], str(item["module"])))


def load_seen_pairs(registry: Path) -> set[tuple[str, str]]:
    """Read prior registry entries; malformed lines fail closed."""
    seen: set[tuple[str, str]] = set()
    if not registry.exists():
        return seen
    with registry.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
                path = item["path"]
                digest = item["sha256"]
                if not isinstance(path, str) or not isinstance(digest, str):
                    raise ValueError("path and sha256 must be strings")
                seen.add((path, digest))
            except (json.JSONDecodeError, KeyError, ValueError) as exc:
                raise ValueError(
                    f"Invalid registry record at line {line_number}; refusing append"
                ) from exc
    return seen


def scan(root: Path, registry: Path) -> dict:
    """Inventory files and append only previously unseen (path, SHA-256) pairs."""
    root = root.resolve(strict=True)
    registry = registry.resolve()
    if registry == root or root in registry.parents:
        raise ValueError("Registry must be outside the scanned root")
    registry.parent.mkdir(parents=True, exist_ok=True)
    seen = load_seen_pairs(registry)
    appended = 0
    observed = 0

    with registry.open("a", encoding="utf-8", newline="\n") as output:
        for file_path in iter_files(root):
            relative = file_path.relative_to(root).as_posix()
            data = file_path.read_bytes()
            digest = sha256_bytes(data)
            observed += 1
            if (relative, digest) in seen:
                continue
            record = {
                "schema": "nebula.code_registry.record/1",
                "observed_at": datetime.now(timezone.utc).isoformat(),
                "path": relative,
                "size_bytes": len(data),
                "sha256": digest,
                "language": LANGUAGES.get(file_path.suffix.lower(), "unknown"),
                "evidence_status": "SOURCE_VERIFIED",
                "verification_scope": "LOCAL_FILE_BYTES_ONLY",
                "imports": python_import_observations(data, relative),
            }
            output.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
            output.flush()
            os.fsync(output.fileno())
            seen.add((relative, digest))
            appended += 1

    return {
        "root": str(root),
        "registry": str(registry),
        "files_observed": observed,
        "records_appended": appended,
        "duplicate_pairs_skipped": observed - appended,
        "evidence_status": "SOURCE_VERIFIED",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="NEBULA read-only repository inventory")
    subparsers = parser.add_subparsers(dest="command", required=True)
    scan_parser = subparsers.add_parser("scan", help="inventory an explicit local directory")
    scan_parser.add_argument("root", type=Path)
    scan_parser.add_argument("--registry", type=Path, default=Path("registry/code_registry.jsonl"))
    args = parser.parse_args()
    if args.command == "scan":
        print(json.dumps(scan(args.root, args.registry), ensure_ascii=False, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
