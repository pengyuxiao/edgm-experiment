"""Exercise physical source admission and all 27 rules through the current entry."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from clang.cindex import TranslationUnitLoadError

from edgm_second.mr_v3.integration import discover_positions, positions, prepare, verify
from edgm_second.mr_v3.quality import judge, prepare_quality
from edgm_second.source_edit import digest
from mr_v2.fixture_archive import ARCHIVE
from mr_v2.test_mr_v3 import RUNTIME, one_plan
from mr_v2.test_mr_v3_strict_review import BASE, historical_plans


class EngineeringAcceptanceTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory(prefix="mr-v3-engineering-")
        self.addCleanup(folder.cleanup)
        self.p0 = Path(folder.name) / "p0.c"
        self.p1 = self.p0.with_name("p1.c")
        self.header_hash = digest((RUNTIME / "csmith.h").read_bytes())

    def discover(self, rule, **kwargs):
        return discover_positions(rule, self.p0, RUNTIME, **kwargs)

    def plan(self, rule, offset, **kwargs):
        return prepare(rule, self.p0, RUNTIME, offset, self.p1, **kwargs)

    def test_runtime_binding_and_physical_coordinates(self):
        source = (b'# include"csmith.h" /* direct include */\r\n'
                  b'/* #line 500 */\r\n'
                  b"int f(void) { goto /* binding */ end; end: return '#'; }\r\n")
        self.p0.write_bytes(source)
        self.assertEqual(self.discover("V3-01")["status"], "UNKNOWN")
        wrong = self.discover("V3-01", runtime_header_sha256="0" * 64)
        self.assertEqual(wrong["reason"], "RUNTIME_HEADER_IDENTITY_MISMATCH")
        binding = {"runtime_header_sha256": self.header_hash}
        expected = source.index(b"goto")
        self.assertEqual(self.discover("V3-01", **binding)["offsets"], [expected])
        plan, variant = self.plan("V3-01", expected, **binding)
        self.assertEqual(variant, source.replace(b"end: ", b" ", 1), plan)
        self.assertEqual(plan["preprocessing"]["runtime_header_sha256"], self.header_hash)
        self.assertIn(str((RUNTIME / "csmith.h").resolve()), plan["preprocessing"]["dependencies"])
        quality = prepare_quality(plan, source, variant)
        self.assertEqual({(point["line"], point["column"]) for point in
                          quality["positions"]["diagnostic_expectation"]["points"]}, {(3, 15), (3, 34)})
        self.assertTrue(verify(plan, RUNTIME, variant))
        self.assertFalse(verify(plan, RUNTIME, variant + b" "))
        self.assertEqual(self.p0.read_bytes(), source)
        self.assertFalse(self.p1.exists())
        self.p0.with_name("csmith.h").write_bytes(b"/* shadow */\n")
        result = self.discover("V3-01", **binding)
        self.assertEqual(result["reason"], "RUNTIME_INCLUDE_RESOLUTION_MISMATCH")

    def test_preprocessing_and_ast_failures_remain_distinct(self):
        for rule, source, reason in (
            ("V3-01", b"#line 80\nint x;\n", "PREPROCESSING_OR_COORDINATE_SCOPE_UNPROVED"),
            ("V3-01", b"%:define X 1\nint x = X;\n", "PREPROCESSING_OR_COORDINATE_SCOPE_UNPROVED"),
            ("V3-01", b"int f( {\n", "LEGAL_AST_REQUIRED"),
            ("V3-01", b"int x;\rint y;\r", "PREPROCESSING_OR_COORDINATE_SCOPE_UNPROVED"),
        ):
            with self.subTest(source=source):
                self.p0.write_bytes(source)
                self.assertEqual(self.discover(rule)["reason"], reason)
                self.assertEqual(self.discover(rule)["status"], "UNKNOWN")
        self.p0.write_bytes(b"/* #line 80 */\nint x = '#';\n")
        self.assertEqual(self.discover("V3-01")["status"], "NOT_APPLICABLE")
        self.p0.write_bytes(b'#include "csmith.h"\nint f(int x) { return x; }\n'
                            b'int g(void) { return f(INT32_C(1)); }\n')
        result = self.discover("V2-09", runtime_header_sha256=self.header_hash)
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["rejections"], {"MAIN_FILE_PHYSICAL_RANGE_REQUIRED": 1})

    def test_parser_unavailable_is_not_a_rule_rejection(self):
        self.p0.write_bytes(b"int x;\n")
        with patch("edgm_second.mr_v3.integration.PhysicalSnapshot",
                   side_effect=TranslationUnitLoadError("fixed parser failure")):
            for result in (self.discover("V3-01"), self.plan("V3-01", 0)[0]):
                self.assertEqual((result["status"], result["reason"]), ("UNKNOWN", "AST_UNAVAILABLE"))

    def test_call_binding_prototype_and_lexical_boundaries(self):
        source = (b"int take(int a, int b) { return a+b; }\n"
                  b"int g(void) { return (take)(3 /* between */, (4)); }\n")
        self.p0.write_bytes(source)
        offset, = positions("V2-09", self.p0, RUNTIME)
        plan, variant = self.plan("V2-09", offset)
        self.assertEqual(variant, source.replace(b"3 /* between */, (4)", b"3"), plan)
        self.assertEqual(plan["bindings"]["callee"]["offset"], source.index(b"take"))
        self.assertEqual((plan["before"]["parameters"], plan["after"]["arguments"]), (2, 1))
        quality = prepare_quality(plan, source, variant)
        self.assertEqual({p["offset"] for p in quality["positions"]["diagnostic_expectation"]["points"]},
                         {variant.rindex(b"take"), variant.rindex(b")")})
        for refusal, reason in (
            ("int f(void) { return 0; } int g(void) { return f(); }", "NO_ARGUMENT_TO_REMOVE"),
            ("int f(); int g(void) { return f(2); } int f(int x) { return x; }",
             "FIXED_MAIN_FILE_PROTOTYPE_REQUIRED"),
            ("int f(int x) { return x; } int g(void) { int (*f)(int)=0; return f(2); }",
             "DIRECT_FUNCTION_DECLARATION_REQUIRED"),
        ):
            with self.subTest(refusal=refusal):
                self.p0.write_text(refusal)
                offset, = positions("V2-09", self.p0, RUNTIME)
                rejected, data = self.plan("V2-09", offset)
                self.assertIsNone(data)
                self.assertEqual(rejected, {"status": "NOT_APPLICABLE", "reason": reason})

    def test_typedef_specifier_order_uses_standard_type_identity(self):
        source = "int f(void) { typedef int signed T; typedef signed T; return 0; }\n"
        plan, variant = one_plan("V3-03", self.p0, self.p1, source)
        quality = prepare_quality(plan, source.encode(), variant)
        point, = quality["positions"]["diagnostic_expectation"]["points"]
        for spelling, expected in (("long signed int", "CORRECT"), ("int signed", "INCORRECT")):
            proc = {"status": "nonzero", "returncode": 1, "stderr":
                    f"{self.p1}:1:{point['column']}: error: conflicting types for 'T'; have '{spelling}'"}
            review = judge(plan, quality, variant, proc, "gcc", "15.1.0")
            self.assertEqual(review["modeled_field_results"][0]["current_typedef_type"], expected)

    def test_all_rules_from_archived_legal_controls(self):
        original = json.loads((BASE / "mr_v3_validation/results.json").read_text())
        cases = list(historical_plans())
        cases.extend((row["plan"], row["P0"].encode(), row["P1"].encode())
                     for row in original["fixed_pairs"]["frozen"]["cases"].values())
        target_document = json.loads((ARCHIVE / "target_profile.json").read_text())
        target = {"profile": target_document["profile"], "current_identity": target_document["identity"],
                  "bound_identity": target_document["identity"]}
        self.assertEqual({row[0]["action"]["rule_id"] for row in cases},
                         {f"V2-{i:02}" for i in range(1, 25)} | {f"V3-{i:02}" for i in range(1, 4)})
        for old, source, expected in cases:
            rule, offset = (old["action"][key] for key in ("rule_id", "offset"))
            with self.subTest(rule=rule):
                self.p0.write_bytes(source)
                kwargs = {"target": target} if rule == "V2-05" else {}
                self.assertIn(offset, self.discover(rule)["offsets"])
                plan, variant = self.plan(rule, offset, **kwargs)
                self.assertEqual(variant, expected, plan)
                self.assertEqual(plan["action"]["source_sha256"], digest(source))
                self.assertTrue(plan["bindings"])
                self.assertTrue(verify(plan, RUNTIME, variant, **kwargs))
                quality = prepare_quality(plan, source, variant)
                attribution = quality["positions"]["diagnostic_expectation"]
                if rule == "V2-10":
                    self.assertEqual(plan["standard"]["diagnostic_obligation"], "UNKNOWN")
                    self.assertEqual(attribution["kind"], "UNKNOWN")
                    self.assertFalse(quality["content"]["facts"])
                else:
                    self.assertTrue(quality["positions"]["mandatory_diagnostic_proved"])
                    self.assertTrue(attribution["points"])
                    self.assertTrue(quality["content"]["facts"])
                    for point in attribution["points"]:
                        preceding = variant[:point["offset"]]
                        self.assertEqual((point["file"], point["line"], point["column"]),
                                         (str(self.p1), preceding.count(b"\n") + 1,
                                          len(preceding.rsplit(b"\n", 1)[-1]) + 1))
                self.assertIsNone(self.plan(rule, len(source) + 1, **kwargs)[1])
                self.assertEqual(self.p0.read_bytes(), source)
                self.assertFalse(self.p1.exists())
