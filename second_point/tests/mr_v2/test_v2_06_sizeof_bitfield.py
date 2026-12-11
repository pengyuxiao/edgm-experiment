import unittest

from edgm_second.mr_v2.v2_06_sizeof_bitfield import RULE
from mr_v2.fixture_archive import builtin, verify_pair


class RuleTests(unittest.TestCase):
    def test_frozen_c11_pair(self):
        result = verify_pair(RULE)
        self.assertEqual([row["strict_status"] for row in result["observations"] if row["role"] == "variant"],
                         ["REVIEW_REQUIRED", "REVIEW_REQUIRED"])
        self.assertFalse(result["execution_eligible"])

    def test_unknown_field_designation_cannot_be_assumed_ordinary(self):
        self.assertEqual(RULE.decide({"type": builtin("INT"), "complete": True}).status, "UNKNOWN")
        self.assertEqual(RULE.decide({"type": builtin("INT"), "complete": True,
                                      "bitfield": True}).reason, "DESIGNATES_BITFIELD")
