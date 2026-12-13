"""Check the confirmed source rejection errors using only legal original inputs."""
import runpy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgm_second.source_edit import digest
from edgm_second.mr_v3.integration import adapter
from edgm_second.mr_v3.source_analysis import PhysicalSnapshot
from edgm_second.mr_v2.v2_14_case_collision import LEGAL_SOURCE

SECOND = Path(__file__).resolve().parents[1]
RUNTIME = SECOND.parent / "src/csmithedge/csmith/runtime"


class ApplicabilityClosureTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory(prefix="edgm-legal-closure-")
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "source.c"
        self.audit = runpy.run_path(str(SECOND / "scripts/audit_mr_v3_native_applicability.py"))

    def scan(self, rule, source, *, width=None):
        self.path.write_text(source)
        data = self.path.read_bytes()
        row = self.audit["scan"](
            {"id": rule, "source": str(self.path), "sha256": digest(data)},
            runtime_hash=digest((RUNTIME / "csmith.h").read_bytes()),
            width=width, rule_ids=(rule,))
        self.assertEqual(row["parse"], "OK")
        self.assertEqual(self.path.read_bytes(), data)
        return row["rules"][rule]

    def test_static_enum_initializer_is_not_an_enum_array_bound(self):
        source = "enum { WIDTH = 4 }; static int a[WIDTH]; static int b;\n"
        self.assertEqual(self.scan("V2-17", source)["relationships"], 0)
        self.assertEqual(self.scan("V2-18", source)["relationships"], 1)
        initialized = source + "static int c = (WIDTH);\n"
        self.assertEqual(self.scan("V2-17", initialized)["relationships"], 1)
        self.assertEqual(self.scan("V2-18", initialized)["relationships"], 1)

    def test_vla_initializer_rule_distinguishes_typedef_reference_and_bound(self):
        start = ("typedef int word; int f(int n) { if (n <= 0) return 0; "
                 "int model[n]; ")
        good = self.scan("V2-21", start + "word a[1] = {2}; return a[0]; }")
        self.assertEqual(len(good["qualified_offsets"]), 1)
        no_model = self.scan("V2-21", "typedef int word; int f(void) { word a[1] = {2}; return a[0]; }")
        self.assertEqual(no_model["refusals"], {"UNIQUE_EXISTING_VLA_BOUND_REQUIRED": 1})
        multidimensional = self.scan("V2-21", start + "word a[1][1] = {{2}}; return a[0][0]; }")
        self.assertEqual(multidimensional["refusals"], {"FIXED_INT_ARRAY_REQUIRED": 1})

    def test_missing_or_unmapped_anchor_does_not_change_static_proof(self):
        self.path.write_text(LEGAL_SOURCE)
        snapshot = self.audit["ProfileSnapshot"](self.path)
        _, _, relations = self.audit["structure"](snapshot)
        site, = relations["V2-14"]
        rule, (_, _, propose) = adapter("V2-14")
        local = propose(snapshot, site)
        self.audit["check_location"](local)
        for anchors in ((), (("outside", 0),)):
            with self.subTest(anchors=anchors):
                unlocated = replace(local, anchors=anchors)
                self.assertEqual(self.audit["local_proof"](snapshot, rule, unlocated).status, "PROVED_LOCAL")
                with self.assertRaisesRegex(ValueError, "EMPTY_OR_OUTSIDE_ANCHOR"):
                    self.audit["check_location"](unlocated)

    def test_unsigned_typedef_and_whitespace_resolve_to_the_existing_field(self):
        for spelling in ("word", "unsigned", "int unsigned"):
            with self.subTest(spelling=spelling):
                source = f"typedef unsigned int word; struct A {{ {spelling} member  ; }};\n"
                source += "unsigned int *get(struct A *a) { return &a->member; }"
                result = self.scan("V2-12", source)
                self.assertEqual(result["qualified_offsets"], [source.index("&")])
                self.assertFalse(result["refusals"])
                snapshot = PhysicalSnapshot(self.path, RUNTIME)
                _, (kind, _, propose) = adapter("V2-12")
                site, = (i for i, n in enumerate(snapshot.ast.nodes) if n.kind == kind)
                change, = propose(snapshot, site).edits
                self.assertEqual(change["before"], "member")
                self.assertEqual(change["start"], source.index("member"))

    def test_qualified_alias_multiple_uses_and_shared_declarator_still_refused(self):
        inputs = {
            "typedef const unsigned int word; struct A {word field;};"
            "const unsigned int *f(struct A *a){return &a->field;}":
                "UNIQUE_UNSIGNED_ORDINARY_FIELD_REQUIRED",
            "typedef unsigned int word; struct A {word field;};"
            "unsigned int *f(struct A *a){(void)a->field;return &a->field;}":
                "UNIQUE_UNSIGNED_ORDINARY_FIELD_REQUIRED",
            "struct A {unsigned int field, other;};"
            "unsigned int *f(struct A *a){return &a->field;}":
                "ISOLATED_DECLARATION_REQUIRED",
        }
        for source, reason in inputs.items():
            with self.subTest(reason=reason):
                result = self.scan("V2-12", source)
                self.assertEqual(result["qualified_offsets"], [])
                self.assertEqual(result["refusals"], {reason: 1})

    def test_runtime_directive_is_not_an_extra_declaration_for_bitfield_width(self):
        model = self.audit["load"](SECOND / "evidence/stage9c/target_profile.json")
        width = {"profile": model["profile"], "bound_identity": model["identity"],
                 "current_identity": model["identity"]}
        source = '#include "csmith.h"\nstruct Record { unsigned int width : 2; };\n'
        positive = self.scan("V2-05", source, width=width)
        self.assertEqual(positive["qualified_offsets"], [source.index("width")])
        negative = self.scan("V2-05", source + "struct Record exposed;\n", width=width)
        self.assertEqual(negative["refusals"], {"ISOLATED_UNSIGNED_BITFIELD_REQUIRED": 1})
        unknown = self.scan("V2-05", source)
        self.assertEqual(unknown["refusals"], {"BOUND_TARGET_MODEL_REQUIRED": 1})
