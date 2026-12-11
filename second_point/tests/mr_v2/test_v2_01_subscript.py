import unittest

from edgm_second.mr_v2.v2_01_subscript import RULE
from edgm_second.native_array_analysis import ArrayQueries, K
from mr_v2.fixture_archive import ARCHIVE, ROOT, builtin, verify_pair


class RuleTests(unittest.TestCase):
    def test_frozen_c11_pair(self):
        result = verify_pair(RULE)
        self.assertEqual([row["strict_status"] for row in result["observations"] if row["role"] == "variant"],
                         ["NORMAL", "NORMAL"])
        self.assertFalse(result["execution_eligible"])

    def test_subscript_supports_reverse_operands(self):
        from edgm_second.mr_v2.base import compare_facts
        pair = compare_facts(RULE, {"operands": [builtin("INT"), builtin("POINTER", "INT")]},
                             {"operands": [builtin("INT"), builtin("INT")]})
        self.assertEqual(pair.status, "PROVED_LOCAL")
        self.assertFalse(pair.execution_eligible)

    def test_missing_operand_is_unknown(self):
        self.assertEqual(RULE.decide({"operands": [builtin("INT")]}).status, "UNKNOWN")

    def test_legal_control_facts_bind_through_public_ast(self):
        runtime = ROOT / "src/csmithedge/csmith/runtime"
        queries = ArrayQueries(ARCHIVE / "MR05/control.c", runtime)
        operands = [queries.subscript_operands(i) for i, node in enumerate(queries.analysis.nodes)
                    if node.kind == K.ARRAY_SUBSCRIPT_EXPR]
        self.assertEqual(len(operands), 2)
        self.assertTrue(all(RULE.decide({"operands": item}).status == "ALLOWED" for item in operands))
