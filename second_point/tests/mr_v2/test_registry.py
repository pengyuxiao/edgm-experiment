import unittest

from edgm_second.mr_v2.base import compare_facts
from edgm_second.mr_v2.registry import LOCAL_RULES
from mr_v2.fixture_archive import builtin


class RegistryTests(unittest.TestCase):
    def test_registry_contains_only_local_implementations(self):
        self.assertEqual(len(LOCAL_RULES), 8)
        self.assertEqual(len({rule.legacy_id for rule in LOCAL_RULES.values()}), 8)
        self.assertTrue(all(key == rule.rule_id for key, rule in LOCAL_RULES.items()))

    def test_unknown_and_legal_pair_do_not_predict_a_diagnostic(self):
        rule = LOCAL_RULES["V2-02"]
        pointer = {"operand": builtin("POINTER", "INT")}
        for variant, status in (({}, "UNKNOWN"), (pointer, "NO_CONSTRAINT_TRANSITION")):
            pair = compare_facts(rule, pointer, variant)
            self.assertEqual((pair.status, pair.expected_category, pair.execution_eligible), (status, None, False))
