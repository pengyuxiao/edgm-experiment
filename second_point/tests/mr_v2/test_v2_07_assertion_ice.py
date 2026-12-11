import unittest

from edgm_second.mr_v2.v2_07_assertion_ice import RULE
from mr_v2.fixture_archive import verify_pair


class RuleTests(unittest.TestCase):
    def test_frozen_c11_pair(self):
        result = verify_pair(RULE)
        self.assertEqual([row["strict_status"] for row in result["observations"] if row["role"] == "variant"],
                         ["NORMAL", "NORMAL"])
        self.assertFalse(result["execution_eligible"])

    def test_false_ice_is_outside_loss_of_constancy(self):
        zero = {"expression": {"form": "literal", "value": 0}}
        self.assertEqual(RULE.decide(zero).reason, "FALSE_ASSERTION_OUTSIDE_ICE_LOSS_SUBSET")
        self.assertEqual(RULE.decide(zero).status, "UNKNOWN")
