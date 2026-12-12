"""One functional test per newly implemented source path."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgm_second.active_enrichment import apply_edits
from edgm_second.mr_v2.integration import verify
from edgm_second.mr_v2.registry import ALL_RULES
from edgm_second.mr_v2.rule_cli import RUNTIME
from .foundation_fixtures import CASES, fixture_plans, source_for


class FoundationTests(unittest.TestCase):
    def check_case(self, number):
        case = CASES[number]
        key = f"V2-{number:02}"
        before = source_for(number)
        self.assertEqual(before.count(case.original), 1)
        with TemporaryDirectory() as directory:
            control = Path(directory) / "P0.c"
            target = control.with_name("P1.c")
            control.write_text(before, encoding="ascii")
            prepared = fixture_plans(number, control, target)
            plan, variant = next((p, data) for p, data in prepared if data is not None)
            self.assertEqual(sum(data is not None for _, data in prepared), 1)
            self.assertEqual(variant.decode(), before.replace(case.original, case.replacement, 1))
            self.assertEqual(control.read_text(), before)
            self.assertEqual((variant, plan["mapping"]), apply_edits(control.read_bytes(), plan["edits"]))
            self.assertTrue(plan["bindings"])
            self.assertTrue(verify(plan, RUNTIME, variant))
            self.assertFalse(verify(plan, RUNTIME, variant + b" "))
            self.assertEqual(plan["action"]["rule_id"], key)
            self.assertEqual(plan["local"]["control"].status, "ALLOWED")
            self.assertEqual(ALL_RULES[key].decide({}).status, "UNKNOWN")
            if case.category is not None:
                self.assertEqual(plan["local"]["variant"].status, "DISALLOWED")
                self.assertEqual(plan["view"]["category"], case.category)
                self.assertTrue(plan["view"]["targets"][0]["anchors"])
            else:
                self.assertEqual(plan["status"], "SEMANTIC_TRANSITION_DIAGNOSTIC_UNKNOWN")
                self.assertEqual(plan["local"]["variant"].status, "UNKNOWN")
                self.assertEqual(plan["standard"]["diagnostic_obligation"], "UNKNOWN")
                self.assertEqual(plan["view"]["targets"], [])
            self.assertFalse(plan["formal_execution_eligible"])
            control.write_text(case.rejected, encoding="ascii")
            rejected = fixture_plans(number, control, target)
            self.assertTrue(rejected)
            for refusal, data in rejected:
                self.assertIsNone(data)
                self.assertEqual(refusal["status"], "UNKNOWN")
                self.assertTrue(refusal["reason"])

    def test_v2_09(self): self.check_case(9)
    def test_v2_10(self): self.check_case(10)
    def test_v2_11(self): self.check_case(11)
    def test_v2_12(self): self.check_case(12)
    def test_v2_13(self): self.check_case(13)
    def test_v2_14(self): self.check_case(14)
    def test_v2_15(self): self.check_case(15)
    def test_v2_16(self): self.check_case(16)
    def test_v2_17(self): self.check_case(17)
    def test_v2_18(self): self.check_case(18)
    def test_v2_19(self): self.check_case(19)
    def test_v2_20(self): self.check_case(20)
    def test_v2_21(self): self.check_case(21)
    def test_v2_22(self): self.check_case(22)
    def test_v2_23(self): self.check_case(23)
    def test_v2_24(self): self.check_case(24)
