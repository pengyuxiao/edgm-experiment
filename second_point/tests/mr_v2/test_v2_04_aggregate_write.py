import unittest

from edgm_second.mr_v2.v2_04_aggregate_write import RULE
from mr_v2.fixture_archive import builtin, verify_pair


class RuleTests(unittest.TestCase):
    def test_frozen_c11_pair(self):
        result = verify_pair(RULE)
        self.assertEqual([row["strict_status"] for row in result["observations"] if row["role"] == "variant"],
                         ["NORMAL", "NORMAL"])
        self.assertFalse(result["execution_eligible"])

    def test_unknown_record_fields_do_not_supply_a_verdict(self):
        result = RULE.decide({"type": builtin("RECORD"), "complete": True, "lvalue": True})
        self.assertEqual(result.reason, "RECORD_FIELDS_UNPROVED")
        self.assertEqual(result.status, "UNKNOWN")
