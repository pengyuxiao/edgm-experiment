"""Fixed C11 P0 evidence for rule changes derived from the archived corpus."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgm_second.mr_v3.integration import discover_positions, prepare
from edgm_second.mr_v3.quality import prepare_quality

RUNTIME = Path(__file__).resolve().parents[2] / "src/csmithedge/csmith/runtime"


class CorpusEngineeringTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory(prefix="edgm-corpus-engineering-")
        self.addCleanup(scratch.cleanup)
        self.p0 = Path(scratch.name) / "control.c"
        self.p1 = self.p0.with_name("hypothetical.c")

    def proved(self, rule, source):
        self.p0.write_text(source)
        inspected = discover_positions(rule, self.p0, RUNTIME)
        self.assertEqual(len(inspected["offsets"]), 1, inspected)
        plan, variant = prepare(rule, self.p0, RUNTIME, inspected["offsets"][0], self.p1)
        self.assertEqual(plan["local"]["control"][0], "ALLOWED")
        self.assertEqual(plan["local"]["variant"][0], "DISALLOWED")
        self.assertFalse(self.p1.exists())
        self.assertEqual(self.p0.read_text(), source)
        return plan, variant

    def rejected(self, rule, source, reason):
        self.p0.write_text(source)
        inspected = discover_positions(rule, self.p0, RUNTIME)
        self.assertTrue(inspected["offsets"], inspected)
        for offset in inspected["offsets"]:
            plan, variant = prepare(rule, self.p0, RUNTIME, offset, self.p1)
            self.assertIsNone(variant)
            self.assertEqual(plan.get("reason"), reason)

    def test_arity_accepts_bound_integer_reads_and_retains_lexical_evidence(self):
        prefix = "int pick(int n) { return n; } "
        for declaration, header in (("", "int f(int value)"),
                                    ("int value = 4; ", "int f(void)"),
                                    ("static const int value = 4; ", "int f(void)")):
            with self.subTest(declaration=declaration, header=header):
                source = prefix + f"{header} {{ {declaration}return pick((value)); }}"
                plan, variant = self.proved("V2-09", source)
                self.assertEqual(variant, source.replace("pick((value))", "pick()").encode())
                self.assertEqual(plan["bindings"]["removed_argument"]["offset"], source.index("value"))
                quality = prepare_quality(plan, source.encode(), variant)
                self.assertEqual({p["offset"] for p in quality["positions"]["diagnostic_expectation"]["points"]},
                                 {variant.rindex(b"pick"), variant.rindex(b")")})

    def test_arity_refuses_volatile_atomic_unproved_and_computed_arguments(self):
        for argument, body in (("value", "volatile int value = 3;"),
                               ("value", "_Atomic(int) value = 3;"),
                               ("value", "int value; value = 3;"),
                               ("++value", "int value = 3;"),
                               ("*value", "int x = 3; int *value = &x;")):
            with self.subTest(argument=argument, body=body):
                self.rejected("V2-09",
                              f"int pick(int n) {{return n;}} int f(void) {{{body} return pick({argument});}}",
                              "SOLE_SIMPLE_ARGUMENT_REQUIRED")

    def test_nested_goto_changes_only_the_bound_prefix_in_the_same_function(self):
        source = ("int other(void) { ready: return 0; } "
                  "int f(int n) { if (n) goto ready; { ready: /* keep */ n = 2; } return n; }")
        plan, variant = self.proved("V3-01", source)
        self.assertEqual(variant, source.replace("ready: /* keep */", " /* keep */").encode())
        self.assertEqual(plan["bindings"]["label"]["offset"], source.rindex("ready:"))

    def test_nested_label_still_needs_single_binding_and_clean_compound_context(self):
        self.rejected("V3-01", "int f(int n) { if(n) goto a; goto a; { a: return 0; } }",
                      "SOLE_BOUND_GOTO_REQUIRED")
        self.rejected("V3-01", "int f(int n) { goto a; if(n) a: return 1; return 0; }",
                      "DIRECT_LABELED_STATEMENT_REQUIRED")

    def test_vla_element_typedef_is_not_a_second_bound(self):
        source = ("typedef int Element; int f(int n) { if(n < 1) return 0; "
                  "Element a[n]; goto out; out: a[0] = n; return a[0]; }")
        plan, variant = self.proved("V2-13", source)
        self.assertEqual(variant, source.replace("Element a[n]; goto out;", "goto out; Element a[n];").encode())
        self.assertEqual(plan["before"], {"source_outside": False, "target_inside": True})
        self.rejected("V2-13", source.replace("Element a[n];", "Element a[n][2];").replace("a[0]", "a[0][0]"),
                      "UNINITIALIZED_VLA_REQUIRED")


if __name__ == "__main__":
    unittest.main()
