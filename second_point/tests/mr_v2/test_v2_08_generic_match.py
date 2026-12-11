import unittest

from edgm_second.mr_v2.v2_08_generic_match import RULE
from mr_v2.fixture_archive import builtin, verify_pair


class RuleTests(unittest.TestCase):
    def test_frozen_c11_pair(self):
        result = verify_pair(RULE)
        self.assertEqual([row["strict_status"] for row in result["observations"] if row["role"] == "variant"],
                         ["NORMAL", "NORMAL"])
        self.assertFalse(result["execution_eligible"])

    def test_default_and_missing_context_are_outside_proof(self):
        facts = {"control": builtin("INT"), "associations": [{"default": True}], "context_proven": True}
        self.assertEqual(RULE.decide(facts).status, "UNKNOWN")
        self.assertEqual(RULE.decide({}).status, "UNKNOWN")
