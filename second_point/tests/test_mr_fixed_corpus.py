"""Independent legal controls for staged source identity and record isolation."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgm_second.mr_v3.integration import discover_positions, prepare
from second_point.scripts.prepare_legal_corpus import stage_relation_control


PROJECT = Path(__file__).resolve().parents[1]
RUNTIME = PROJECT.parent / "src/csmithedge/csmith/runtime"
CONSUMERS = {
    "V2-04": (
        "struct Field { int x; }; struct Box { struct Field f; };\n"
        "int f(void) { struct Box a = {{1}}, b = {{2}}; a = b; return a.f.x; }\n",
        "struct Box other;\n",
        "PRIVATE_RECORD_SCOPE_UNPROVED",
    ),
    "V2-05": (
        "struct Bits { unsigned int width : 1; };\n",
        "struct Bits other;\n",
        "ISOLATED_UNSIGNED_BITFIELD_REQUIRED",
    ),
    "V2-06": (
        "struct Record { unsigned int field; };\n"
        "int size(void) { struct Record r = {0}; return sizeof(r.field); }\n",
        "struct Record other;\n",
        "PRIVATE_RECORD_SCOPE_UNPROVED",
    ),
}


class FixedCorpusTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory(prefix="edgm-fixed-corpus-test-")
        self.addCleanup(work.cleanup)
        self.base, self.p0, self.p1 = (Path(work.name) / name for name in ("base.c", "P0.c", "P1.c"))
        self.data = b"int seed(int x) { return x + 1; }\n"
        self.base.write_bytes(self.data)

    def test_append_preserves_bound_prefix_and_exclusive_destination(self):
        fragment = b"enum { width = 3 }; int values[width];\n"
        result = stage_relation_control(self.base, self.p0, fragment, RUNTIME)
        self.assertGreater(result["prefix_facts_checked"], 0)
        self.assertEqual(self.p0.read_bytes()[result["fragment_start"]:], fragment)
        self.assertEqual(self.p0.read_bytes()[:len(self.data)], self.data)
        self.assertEqual(self.base.read_bytes(), self.data)
        with self.assertRaises(FileExistsError):
            stage_relation_control(self.base, self.p0, fragment, RUNTIME)

    def test_append_rejects_cross_origin_references_and_directives(self):
        for fragment, reason in (
            (b"int f(void) { return seed(0); }\n", "RELATION_CONTROL_BINDS_TO_SEED_PREFIX"),
            (b"int seed(int);\n", "RELATION_CONTROL_BINDS_TO_SEED_PREFIX"),
            (b"#line 500\nint f(void) { return 0; }\n", "RELATION_CONTROL_MUST_BE_DIRECTIVE_FREE"),
        ):
            with self.subTest(reason=reason, fragment=fragment), self.assertRaisesRegex(ValueError, reason):
                stage_relation_control(self.base, self.p0, fragment, RUNTIME)
            self.assertFalse(self.p0.exists())
        self.assertEqual(self.base.read_bytes(), self.data)

    def test_record_control_accepts_unrelated_seed_nodes_but_rejects_new_consumers(self):
        fixture = json.loads((PROJECT / "evidence/stage9c/target_profile.json").read_bytes())
        width = {"profile": fixture["profile"], "bound_identity": fixture["identity"],
                 "current_identity": fixture["identity"]}
        for rule, (control, other, reason) in CONSUMERS.items():
            with self.subTest(rule=rule):
                self.p0.write_bytes(self.data + control.encode())
                sites = discover_positions(rule, self.p0, RUNTIME)["offsets"]
                kwargs = {"target": width} if rule == "V2-05" else {}
                accepted = [offset for offset in sites
                            if prepare(rule, self.p0, RUNTIME, offset, self.p1, **kwargs)[1] is not None]
                self.assertEqual(len(accepted), 1)
                self.p0.write_bytes(self.data + (control + other).encode())
                plan, refused = prepare(rule, self.p0, RUNTIME, accepted[0], self.p1, **kwargs)
                self.assertIsNone(refused)
                self.assertEqual(plan["reason"], reason)
                self.assertFalse(self.p1.exists())


if __name__ == "__main__":
    unittest.main()
