import json
import tempfile
import unittest
from pathlib import Path

from src.capability_mapper import build_capability_catalog, map_registry as map_capabilities
from src.dependency_mapper import build_dependency_map, map_registry
from src.nebula_self_knowledge import python_declaration_observations, scan, sha256_bytes


class SelfKnowledgeTests(unittest.TestCase):
    def test_sha256_uses_exact_bytes(self):
        self.assertEqual(sha256_bytes(b"NEBULA"),"a9b9b650de49edd0ef8e6d979a50c745d6b926204f639a5bed2eaecbdbbe0816")

    def test_scan_appends_once_and_skips_duplicate_pair(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp); root=base/"repo"; root.mkdir()
            (root/"main.py").write_text("import json\ndef run():\n    return 1\n",encoding="utf-8")
            registry=base/"registry"/"code_registry.jsonl"
            first=scan(root,registry); original=registry.read_text(encoding="utf-8"); second=scan(root,registry)
            self.assertEqual(first["records_appended"],1); self.assertEqual(second["records_appended"],0)
            self.assertEqual(registry.read_text(encoding="utf-8"),original)
            record=json.loads(original.splitlines()[0])
            self.assertEqual(record["path"],"main.py"); self.assertEqual(record["evidence_status"],"SOURCE_VERIFIED")
            self.assertEqual(record["imports"][0]["module"],"json")
            self.assertEqual(record["declarations"][0]["qualified_name"],"run")

    def test_changed_content_adds_new_record_without_erasing_old(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp); root=base/"repo"; root.mkdir(); file_path=root/"note.md"
            file_path.write_text("first",encoding="utf-8"); registry=base/"registry.jsonl"
            scan(root,registry); file_path.write_text("second",encoding="utf-8"); result=scan(root,registry)
            self.assertEqual(result["records_appended"],1)
            self.assertEqual(len(registry.read_text(encoding="utf-8").splitlines()),2)

    def test_declaration_scanner_records_nested_and_async_definitions(self):
        source=b"class Engine:\n    async def start(self):\n        def helper():\n            pass\n"
        result=python_declaration_observations(source,"engine.py")
        self.assertEqual([x["qualified_name"] for x in result],["Engine","Engine.start","Engine.start.helper"])
        self.assertTrue(result[1]["is_async"])

    def test_declaration_scanner_fails_closed_on_invalid_python(self):
        self.assertEqual(python_declaration_observations(b"def broken(:","broken.py"),[])

    def test_capability_catalog_marks_declarations_unvalidated(self):
        records=[{"path":"src/engine.py","language":"python","sha256":"abc","declarations":[
            {"kind":"FUNCTION_DECLARATION","name":"run","qualified_name":"Engine.run","line":4,"end_line":5,"is_async":False,"decorators":[]},
            {"kind":"CLASS_DECLARATION","name":"Engine","qualified_name":"Engine","line":1,"end_line":5,"is_async":False,"decorators":[]},
        ]}]
        result=build_capability_catalog(records)
        self.assertEqual(result["declaration_count"],2); self.assertEqual(result["function_count"],1)
        self.assertTrue(all(x["callable_verified"] is False for x in result["entries"]))
        self.assertTrue(all(x["status"]=="UNVALIDATED_STATIC_DECLARATION" for x in result["entries"]))

    def test_capability_snapshot_is_append_only_and_deduplicated(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp); registry=base/"code_registry.jsonl"; output=base/"capability_catalog.jsonl"
            registry.write_text(json.dumps({"path":"src/a.py","language":"python","sha256":"fixture","declarations":[{"kind":"FUNCTION_DECLARATION","name":"run","qualified_name":"run","line":1}]})+"\n",encoding="utf-8")
            first=map_capabilities(registry,output); before=output.read_text(encoding="utf-8"); second=map_capabilities(registry,output)
            self.assertEqual(first["records_appended"],1); self.assertEqual(second["records_appended"],0)
            self.assertEqual(output.read_text(encoding="utf-8"),before)

    def test_dependency_map_resolves_local_absolute_and_relative_imports(self):
        records=[{"path":"src/app.py","language":"python","imports":[{"module":"src.core","names":[],"level":0,"line":1},{"module":"core","names":[],"level":1,"line":2}]},{"path":"src/core.py","language":"python","imports":[]}]
        result=build_dependency_map(records)
        self.assertEqual(result["module_count"],2); self.assertEqual(result["matched_edges"],2)
        self.assertTrue(all(x["target_path"]=="src/core.py" for x in result["edges"]))

    def test_from_relative_import_maps_named_local_submodule(self):
        records=[{"path":"src/app.py","language":"python","imports":[{"module":None,"names":["helper"],"level":1,"line":1}]},{"path":"src/helper.py","language":"python","imports":[]}]
        result=build_dependency_map(records)
        self.assertEqual(result["matched_edges"],1); self.assertEqual(result["edges"][0]["target_path"],"src/helper.py")

    def test_ambiguous_import_is_not_reported_as_verified_edge(self):
        records=[{"path":"src/app.py","language":"python","imports":[{"module":"src.core","names":["helper"],"level":0,"line":1}]},{"path":"src/core.py","language":"python","imports":[]},{"path":"src/core/helper.py","language":"python","imports":[]}]
        result=build_dependency_map(records)
        self.assertEqual(result["ambiguous_edges"],1); self.assertIsNone(result["edges"][0]["target_path"])

    def test_dependency_map_marks_unresolved_without_guessing(self):
        records=[{"path":"src/app.py","language":"python","imports":[{"module":"third_party_package","names":[],"level":0,"line":1}]}]
        result=build_dependency_map(records)
        self.assertEqual(result["unresolved_edges"],1); self.assertIsNone(result["edges"][0]["target_path"])

    def test_map_snapshot_is_append_only_and_deduplicated(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp); registry=base/"code_registry.jsonl"; output=base/"dependency_map.jsonl"
            registry.write_text(json.dumps({"path":"src/a.py","language":"python","sha256":"fixture","imports":[]})+"\n",encoding="utf-8")
            first=map_registry(registry,output); before=output.read_text(encoding="utf-8"); second=map_registry(registry,output)
            self.assertEqual(first["records_appended"],1); self.assertEqual(second["records_appended"],0)
            self.assertEqual(output.read_text(encoding="utf-8"),before)


if __name__=="__main__": unittest.main()
