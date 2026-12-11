import unittest

from edgm_second.mr_v2.v2_03_prototype_argument import RULE
from mr_v2.fixture_archive import builtin, verify_pair


class RuleTests(unittest.TestCase):
    def test_frozen_c11_pair(self):
        result = verify_pair(RULE)
        self.assertEqual([row["strict_status"] for row in result["observations"] if row["role"] == "variant"],
                         ["NORMAL", "NORMAL"])
        self.assertFalse(result["execution_eligible"])

    def test_only_resolved_record_arguments_enter_this_rule(self):
        self.assertEqual(RULE.decide({"direct_prototype": False}).reason, "DIRECT_PROTOTYPE_UNPROVED")
        result = RULE.decide({"direct_prototype": True, "actual": builtin("INT"), "formal": builtin("LONG")})
        self.assertEqual(result.reason, "RECORD_ARGUMENT_SUBSET_ONLY")
        self.assertEqual(result.status, "UNKNOWN")
