"""Independent source and diagnostic controls for the opt-in MR V3 rules."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgm_second.mr_v3.integration import RULES, positions, prepare
from edgm_second.mr_v3.quality import judge, prepare_quality

RUNTIME = Path(__file__).resolve().parents[3] / "src/csmithedge/csmith/runtime"
FIXTURES = {
    "V3-01": ("int flow(void) { goto finish; finish: return 7; }\n", "finish:", "",
              "int flow(void) { goto f; goto f; f: return 7; }\n"),
    "V3-02": ("int aligned(void) { _Alignas(int) int obj = 5; return obj; }\n",
              "int obj", "register int obj",
              "int aligned(void) { _Alignas(int) int obj = 5; return *(&obj); }\n"),
    "V3-03": ("int aliases(void) { typedef int Word; typedef int Word; return 0; }\n",
              "typedef int Word; return", "typedef long Word; return",
              "int aliases(void) { typedef int Word; typedef int Word; Word x = 0; return x; }\n"),
}


def one_plan(rule, path, output, source):
    path.write_text(source)
    successes = []
    for offset in positions(rule, path, RUNTIME):
        plan, variant = prepare(rule, path, RUNTIME, offset, output)
        if variant is not None:
            successes.append((plan, variant))
    plan, variant = successes[0] if len(successes) == 1 else (None, None)
    if plan is None:
        raise ValueError(f"EXPECTED_ONE_ACTION:{rule}:{len(successes)}")
    return plan, variant


class MRV3Tests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory(prefix="mr-v3-unit-")
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "p0.c"
        self.output = self.path.with_name("p1.c")

    def make(self, rule, source=None):
        return one_plan(rule, self.path, self.output, source or FIXTURES[rule][0])

    def test_applicability_edit_and_rejection(self):
        for rule, (source, old, new, refusal) in FIXTURES.items():
            with self.subTest(rule=rule):
                plan, variant = self.make(rule)
                self.assertEqual(variant, source.replace(old, new, 1).encode())
                self.assertEqual(plan["local"]["control"][0], "ALLOWED")
                self.assertEqual(plan["local"]["variant"][0], "DISALLOWED")
                self.path.write_text(refusal)
                offsets = positions(rule, self.path, RUNTIME)
                self.assertTrue(offsets)
                for offset in offsets:
                    result, refused = prepare(rule, self.path, RUNTIME, offset, self.output)
                    self.assertIsNone(refused)
                    self.assertEqual(result["status"], "NOT_APPLICABLE")
                self.assertEqual(RULES[rule].RULE.decide({}).status, "UNKNOWN")

    def test_label_outside_a_compound_statement_is_refused(self):
        alternate = "int flow(int n) { goto back; if(n) back: return 8; return 0; }\n"
        self.path.write_text(alternate)
        offset, = positions("V3-01", self.path, RUNTIME)
        rejected, variant = prepare("V3-01", self.path, RUNTIME, offset, self.output)
        self.assertEqual(rejected["reason"], "DIRECT_LABELED_STATEMENT_REQUIRED")
        self.assertIsNone(variant)

    def test_exact_positions_and_content_are_separate(self):
        source = "int shift(void) { goto later; later: return 8; }\n"
        plan, variant = self.make("V3-01", source)
        quality = prepare_quality(plan, source.encode(), variant)
        self.assertEqual(quality["positions"]["diagnostic_expectation"]["kind"], "MULTIPLE_EXACT")
        self.assertEqual(quality["content"]["facts"]["label_name"]["expected"], "later")

        def assess(column, text, line=1):
            receipt = {"status": "nonzero", "returncode": 1,
                       "stderr": f"{self.output}:{line}:{column}: error: {text}\n"}
            return judge(plan, quality, variant, receipt, "clang", "22.1.0")

        self.assertEqual(assess(19, "use of undeclared label 'later'")["position_outcome"], "MATCH")
        self.assertEqual(assess(24, "use of undeclared label 'later'")["content"], "CORRECT")
        incorrect = assess(24, "use of undeclared label 'other'")
        self.assertEqual(incorrect["semantic_outcome"], "PROVED_SEMANTIC_CONTRADICTION")
        self.assertEqual(incorrect["position_outcome"], "MATCH")
        self.assertEqual(assess(25, "use of undeclared label 'later'")["position_outcome"],
                         "POSITION_CONTRACT_DIFFERENCE")
        self.assertEqual(assess(5, "use of undeclared label 'later'")["position_outcome"], "UNKNOWN")
        self.assertEqual(assess(24, "uninterpreted diagnostic")["content"], "UNKNOWN")

    def test_missing_claim_is_not_incorrect(self):
        plan, variant = self.make("V3-02")
        quality = prepare_quality(plan, self.path.read_bytes(), variant)
        point = quality["positions"]["diagnostic_expectation"]["points"][0]
        receipt = {"status": "nonzero", "returncode": 1, "stderr":
                   f"{self.output}:{point['line']}:{point['column']}: error: 'register' variable cannot be aligned"}
        result = judge(plan, quality, variant, receipt, "clang", "22.1.0")
        self.assertEqual(result["modeled_field_results"],
                         [{"object_name": "NOT_EXPRESSED", "register_alignment_conflict": "CORRECT"}])
        self.assertNotEqual(result["semantic_outcome"], "CHECKED_FACTS_CONSISTENT")

    def test_typedef_context_and_canonical_integer_wording(self):
        plan, variant = self.make("V3-03", "int pairs(void) { typedef int T; typedef int T; return 0; }\n")
        quality = prepare_quality(plan, self.path.read_bytes(), variant)
        point, = quality["positions"]["diagnostic_expectation"]["points"]
        self.assertEqual(point["source_text"], "typedef long T")
        for spelling, verdict in (("signed long int", "CORRECT"), ("signed int", "INCORRECT")):
            receipt = {"status": "nonzero", "returncode": 1, "stderr":
                       f"{self.output}:1:{point['column']}: error: conflicting types for 'T'; have '{spelling}'"}
            result = judge(plan, quality, variant, receipt, "gcc", "15.1.0")
            self.assertEqual(result["category"], "MATCH")
            self.assertEqual(result["position_outcome"], "MATCH")
            self.assertEqual(result["modeled_field_results"][0]["current_typedef_type"], verdict)
