"""Independent legal-source and abstract-value controls; never render a variant."""
from pathlib import Path
import runpy
import unittest

from edgm_second.mr_v2.base import compare_facts
from edgm_second.mr_v2.native import Unavailable
from edgm_second.mr_v2.v2_14_case_collision import RULE as HISTORICAL_RULE
from edgm_second.mr_v3.integration import adapter

SECOND = Path(__file__).resolve().parents[1]


class LegalRelationMatchingTests(unittest.TestCase):
    def test_unsigned_case_conversion_and_closest_switch_binding(self):
        audit = runpy.run_path(str(SECOND / "scripts/audit_mr_v3_native_applicability.py"))
        path = SECOND / "legal_relation_controls/unsigned_switch.c"
        snapshot = audit["ProfileSnapshot"](path)
        rule, (case_kind, _, propose) = adapter("V2-14")
        observed = []
        for i, node in enumerate(snapshot.ast.nodes):
            if node.kind != case_kind:
                continue
            try:
                local = propose(snapshot, i)
            except Unavailable as exc:
                self.assertEqual(str(exc), "EARLIER_CASE_REQUIRED")
                continue
            proof = compare_facts(rule, local.before, local.after)
            self.assertEqual(proof.status, "PROVED_LOCAL")
            self.assertEqual(local.before["control_kind"], "UINT")
            self.assertEqual(local.after["converted_values"], [0, 0])
            observed.append((local.before["converted_values"], local.bindings["switch_range"]))
        self.assertEqual([values for values, _ in observed], [[0, 3], [0, 2]])
        inner, outer = [span for _, span in observed]
        self.assertLess(outer[0], inner[0])
        self.assertLess(inner[1], outer[1])

    def test_missing_or_out_of_scope_facts_abstain(self):
        rule, _ = adapter("V2-14")
        for facts in ({}, {"control_kind": "ULONG", "converted_values": [1, 1]},
                      {"control_kind": "UINT", "converted_values": [-1, -1]}):
            with self.subTest(facts=facts):
                self.assertEqual(rule.decide(facts).status, "UNKNOWN")
        known = {"control_kind": "UINT", "converted_values": [1, 1]}
        self.assertEqual(rule.decide(known).status, "DISALLOWED")
        self.assertEqual(HISTORICAL_RULE.decide(known).status, "UNKNOWN")
