"""Append-only static declaration catalog for NEBULA; no discovered code is executed."""
from __future__ import annotations
import argparse, hashlib, json
from datetime import datetime, timezone
from pathlib import Path

def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists(): raise FileNotFoundError(str(path))
    records=[]
    with path.open("r",encoding="utf-8") as stream:
        for line_number,line in enumerate(stream,1):
            if not line.strip(): continue
            try:
                item=json.loads(line)
                if not isinstance(item,dict): raise ValueError("record must be an object")
                records.append(item)
            except (json.JSONDecodeError,ValueError) as exc:
                raise ValueError(f"Invalid JSONL at line {line_number}") from exc
    return records

def build_capability_catalog(records: list[dict]) -> dict:
    entries=[]
    for record in records:
        path=record.get("path"); digest=record.get("sha256")
        if record.get("language")!="python" or not isinstance(path,str) or not isinstance(digest,str): continue
        declarations=record.get("declarations",[])
        if not isinstance(declarations,list): continue
        for declaration in declarations:
            if not isinstance(declaration,dict): continue
            kind=declaration.get("kind"); qualified=declaration.get("qualified_name"); line=declaration.get("line")
            if kind not in {"FUNCTION_DECLARATION","CLASS_DECLARATION"} or not isinstance(qualified,str) or not isinstance(line,int): continue
            identity=f"{path}\0{digest}\0{qualified}\0{line}".encode("utf-8")
            entries.append({"declaration_id":hashlib.sha256(identity).hexdigest(),"source_path":path,"source_sha256":digest,"kind":kind,"name":declaration.get("name"),"qualified_name":qualified,"line":line,"end_line":declaration.get("end_line"),"is_async":declaration.get("is_async",False),"decorators":declaration.get("decorators",[]),"status":"UNVALIDATED_STATIC_DECLARATION","evidence_status":"STATIC_ANALYSIS_ONLY","callable_verified":False})
    entries.sort(key=lambda x:(x["source_path"],x["line"],x["qualified_name"]))
    return {"schema":"nebula.capability_catalog/1","declaration_count":len(entries),"function_count":sum(x["kind"]=="FUNCTION_DECLARATION" for x in entries),"class_count":sum(x["kind"]=="CLASS_DECLARATION" for x in entries),"entries":entries,"limitations":["A declaration is syntax evidence, not proof of an exported or callable capability.","No function, class, decorator, plugin, or discovered code is executed.","Dynamic declarations and non-Python languages are not interpreted.","The catalog does not infer API contracts, permissions, safety, or runtime behavior."]}

def map_registry(registry: Path, output: Path) -> dict:
    registry=registry.resolve(strict=True); output=output.resolve()
    if output==registry: raise ValueError("Catalog output must differ from source registry")
    raw=registry.read_bytes(); source_digest=hashlib.sha256(raw).hexdigest()
    report=build_capability_catalog(_read_jsonl(registry)); seen=set()
    if output.exists():
        for item in _read_jsonl(output):
            digest=item.get("source_registry_sha256")
            if isinstance(digest,str): seen.add(digest)
    output.parent.mkdir(parents=True,exist_ok=True)
    if source_digest in seen:
        return {"records_appended":0,"duplicate_snapshot_skipped":True,"source_registry_sha256":source_digest,"declaration_count":report["declaration_count"]}
    entry={"observed_at":datetime.now(timezone.utc).isoformat(),"source_registry_sha256":source_digest,"evidence_status":"STATIC_ANALYSIS_ONLY",**report}
    with output.open("a",encoding="utf-8",newline="\n") as stream:
        stream.write(json.dumps(entry,ensure_ascii=False,sort_keys=True)+"\n"); stream.flush()
    return {"records_appended":1,"duplicate_snapshot_skipped":False,"source_registry_sha256":source_digest,"declaration_count":report["declaration_count"],"function_count":report["function_count"],"class_count":report["class_count"]}

def main() -> int:
    parser=argparse.ArgumentParser(description="NEBULA static declaration catalog")
    parser.add_argument("registry",type=Path); parser.add_argument("--output",type=Path,default=Path("registry/capability_catalog.jsonl"))
    args=parser.parse_args(); print(json.dumps(map_registry(args.registry,args.output),ensure_ascii=False,indent=2)); return 0
if __name__=="__main__": raise SystemExit(main())
