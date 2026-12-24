"""Evidence-first, read-only repository inventory for NEBULA."""
from __future__ import annotations
import argparse, ast, hashlib, json, os
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

EXCLUDED_DIRS = {".git", ".hg", ".svn", ".venv", "venv", "__pycache__", "node_modules", ".mypy_cache", ".pytest_cache", ".ruff_cache", "dist", "build"}
LANGUAGES = {".py":"python",".js":"javascript",".jsx":"javascript",".ts":"typescript",".tsx":"typescript",".json":"json",".md":"markdown",".yml":"yaml",".yaml":"yaml",".toml":"toml",".sql":"sql",".sh":"shell",".html":"html",".css":"css"}

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def iter_files(root: Path) -> Iterator[Path]:
    root = root.resolve(strict=True)
    if not root.is_dir(): raise NotADirectoryError(str(root))
    for current, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED_DIRS and not (Path(current)/d).is_symlink())
        for name in sorted(names):
            candidate = Path(current)/name
            if not candidate.is_symlink() and candidate.is_file(): yield candidate

def _parse_python(data: bytes, relative_path: str):
    if not relative_path.endswith(".py"): return None
    try: return ast.parse(data.decode("utf-8"), filename=relative_path)
    except (UnicodeDecodeError, SyntaxError): return None

def python_import_observations(data: bytes, relative_path: str) -> list[dict]:
    tree = _parse_python(data, relative_path)
    if tree is None: return []
    observations = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                observations.append({"kind":"STATIC_IMPORT_OBSERVED","module":alias.name,"names":[],"level":0,"line":node.lineno})
        elif isinstance(node, ast.ImportFrom):
            observations.append({"kind":"STATIC_IMPORT_OBSERVED","module":node.module,"names":[a.name for a in node.names],"level":node.level,"line":node.lineno})
    return sorted(observations, key=lambda x:(x["line"],str(x["module"])))

def _decorator_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name): return node.id
    if isinstance(node, ast.Attribute):
        parent = _decorator_name(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    if isinstance(node, ast.Call): return _decorator_name(node.func)
    return "<dynamic-expression>"

def python_declaration_observations(data: bytes, relative_path: str) -> list[dict]:
    """Record syntactic function/class declarations; never infer runtime capability."""
    tree = _parse_python(data, relative_path)
    if tree is None: return []
    declarations = []
    def visit(body, scope=()):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                is_class = isinstance(node, ast.ClassDef)
                qualified = ".".join(scope + (node.name,))
                declarations.append({
                    "kind":"CLASS_DECLARATION" if is_class else "FUNCTION_DECLARATION",
                    "name":node.name,"qualified_name":qualified,"line":node.lineno,
                    "end_line":getattr(node,"end_lineno",node.lineno),
                    "is_async":isinstance(node,ast.AsyncFunctionDef),
                    "decorators":sorted(_decorator_name(d) for d in node.decorator_list),
                })
                visit(node.body, scope + (node.name,))
            elif isinstance(node,(ast.If,ast.For,ast.AsyncFor,ast.While,ast.With,ast.AsyncWith,ast.Try)):
                for field in ("body","orelse","finalbody"):
                    child=getattr(node,field,None)
                    if isinstance(child,list): visit(child,scope)
                for handler in getattr(node,"handlers",[]): visit(handler.body,scope)
    visit(tree.body)
    return sorted(declarations,key=lambda x:(x["line"],x["kind"],x["qualified_name"]))

def load_seen_pairs(registry: Path) -> set[tuple[str,str]]:
    seen=set()
    if not registry.exists(): return seen
    with registry.open("r",encoding="utf-8") as stream:
        for line_number,line in enumerate(stream,1):
            if not line.strip(): continue
            try:
                item=json.loads(line); path=item["path"]; digest=item["sha256"]
                if not isinstance(path,str) or not isinstance(digest,str): raise ValueError("path and sha256 must be strings")
                seen.add((path,digest))
            except (json.JSONDecodeError,KeyError,ValueError) as exc:
                raise ValueError(f"Invalid registry record at line {line_number}; refusing append") from exc
    return seen

def scan(root: Path, registry: Path) -> dict:
    root=root.resolve(strict=True); registry=registry.resolve()
    if registry==root or root in registry.parents: raise ValueError("Registry must be outside the scanned root")
    registry.parent.mkdir(parents=True,exist_ok=True); seen=load_seen_pairs(registry)
    appended=observed=0
    with registry.open("a",encoding="utf-8",newline="\n") as output:
        for file_path in iter_files(root):
            relative=file_path.relative_to(root).as_posix(); data=file_path.read_bytes(); digest=sha256_bytes(data); observed+=1
            if (relative,digest) in seen: continue
            record={"schema":"nebula.code_registry.record/1","observed_at":datetime.now(timezone.utc).isoformat(),"path":relative,"size_bytes":len(data),"sha256":digest,"language":LANGUAGES.get(file_path.suffix.lower(),"unknown"),"evidence_status":"SOURCE_VERIFIED","verification_scope":"LOCAL_FILE_BYTES_ONLY","imports":python_import_observations(data,relative),"declarations":python_declaration_observations(data,relative)}
            output.write(json.dumps(record,ensure_ascii=False,sort_keys=True)+"\n"); output.flush(); os.fsync(output.fileno())
            seen.add((relative,digest)); appended+=1
    return {"root":str(root),"registry":str(registry),"files_observed":observed,"records_appended":appended,"duplicate_pairs_skipped":observed-appended,"evidence_status":"SOURCE_VERIFIED"}

def main() -> int:
    parser=argparse.ArgumentParser(description="NEBULA read-only repository inventory")
    subs=parser.add_subparsers(dest="command",required=True)
    scan_parser=subs.add_parser("scan",help="inventory an explicit local directory")
    scan_parser.add_argument("root",type=Path); scan_parser.add_argument("--registry",type=Path,default=Path("registry/code_registry.jsonl"))
    args=parser.parse_args()
    if args.command=="scan":
        print(json.dumps(scan(args.root,args.registry),ensure_ascii=False,indent=2)); return 0
    return 2
if __name__=="__main__": raise SystemExit(main())
